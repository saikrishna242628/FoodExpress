"""Install a checked release, switch versions, or enable a validated TLS host."""

import argparse
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bundle

BASE = Path("/opt/foodexpress")
CURRENT = BASE / "current"
PREVIOUS = BASE / "previous"
CONFIG = Path("/etc/foodexpress")
ENV = CONFIG / "production.env"
UNIT = Path("/etc/systemd/system/foodexpress.service")
SITE = Path("/etc/nginx/sites-enabled/foodexpress")
HTTP = SITE.with_name("foodexpress-http")
ACME = Path("/var/www/foodexpress-acme")
LIVE = Path("/etc/letsencrypt/live")
LOCAL = "https://localhost:8443"
run = subprocess.check_call


def write(path, data, mode=0o644):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".fx-", delete=False
    ) as out:
        out.write(data)
        os.fchmod(out.fileno(), mode)
    os.replace(out.name, path)


def link(path, target):
    if path.exists() and not path.is_symlink():
        raise RuntimeError(
            f"Existing {path} is not a managed link. Preserve it before continuing."
        )
    tmp = path.with_name(".fx-" + secrets.token_hex(8))
    tmp.symlink_to(target, target_is_directory=True)
    os.replace(tmp, path)


def domain(name):
    if (
        not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", name
        )
        or len(name) > 253
    ):
        raise ValueError("Supply a lowercase DNS hostname without scheme, port or path")
    return name


def settings(data, template):
    def parse(raw):
        values = {}
        for line in raw.decode().splitlines():
            if not line or line.startswith("#"):
                continue
            k, sep, v = line.partition("=")
            if not sep or k in values or not re.fullmatch("[A-Z0-9_]+", k):
                raise ValueError("Malformed or duplicate production setting")
            values[k] = v
        return values

    values, expected = parse(data), parse(template)
    if set(values) != set(expected):
        raise ValueError(
            "Unexpected or missing environment keys. Compare with production.env.example"
        )
    for key, value in expected.items():
        if key not in ("FOODEXPRESS_ORIGIN", "SECRET_KEY") and values[key] != value:
            raise ValueError(f"Invalid production setting: {key}")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{43,}", values["SECRET_KEY"]):
        raise ValueError(
            "Missing or invalid SECRET_KEY. Restore the original production key."
        )
    origin = values["FOODEXPRESS_ORIGIN"]
    if origin != LOCAL:
        if not origin.startswith("https://"):
            raise ValueError("Expected an HTTPS origin")
        domain(origin[8:])
    return origin


def initialize():
    if ENV.is_symlink():
        raise RuntimeError("Refusing a linked production environment")
    if not ENV.exists():
        if CURRENT.is_symlink() or Path("/etc/foodexpress.env").exists():
            raise RuntimeError(
                "Existing installation detected. Restore or migrate its secret before proceeding."
            )
        template = (HERE / "production.env.example").read_bytes()
        key = secrets.token_urlsafe(48).encode()
        data = template.replace(b"\nSECRET_KEY=\n", b"\nSECRET_KEY=" + key + b"\n")
        settings(data, template)
        write(ENV, data, 0o600)
    key, crt = CONFIG / "localhost.key", CONFIG / "localhost.crt"
    if key.is_symlink() or crt.is_symlink():
        raise RuntimeError("Refusing linked localhost TLS material")
    if not key.exists() and not crt.exists():
        run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:3072",
                "-nodes",
                "-days",
                "365",
                "-subj",
                "/CN=localhost",
                "-addext",
                "subjectAltName=DNS:localhost",
                "-addext",
                "basicConstraints=critical,CA:FALSE",
                "-addext",
                "extendedKeyUsage=serverAuth",
                "-keyout",
                str(key),
                "-out",
                str(crt),
            ],
            stderr=subprocess.DEVNULL,
        )
        key.chmod(0o600)
    if not key.is_file() or not crt.is_file():
        raise RuntimeError("Incomplete localhost TLS files under /etc/foodexpress")


def stage(files):
    release = Path(
        tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=BASE / "releases")
    )
    release.chmod(0o755)
    for name, content in {**files, bundle.MANIFEST: bundle.manifest(files)}.items():
        dest = release / name
        dest.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        write(dest, content, 0o755 if name.endswith(".sh") else 0o644)
    # Never move a venv after creation. Console entry points embed this path.
    venv = release / "backend/.venv"
    run(["/usr/bin/python3", "-m", "venv", str(venv)])
    python = str(venv / "bin/python")
    run(
        [
            python,
            "-m",
            "pip",
            "--isolated",
            "install",
            "--no-cache-dir",
            "--only-binary=:all:",
            "-r",
            str(release / "deployment/ec2/requirements.txt"),
        ]
    )
    run([python, "-m", "pip", "check"])
    write(
        release / "installed.txt",
        subprocess.check_output([python, "-m", "pip", "freeze"]),
    )
    return release


def render(folder, origin):
    host = urlsplit(origin).hostname
    if origin == LOCAL:
        listen = "127.0.0.1:8443"
        cert, key = CONFIG / "localhost.crt", CONFIG / "localhost.key"
    else:
        listen = "443"
        cert, key = LIVE / domain(host) / "fullchain.pem", LIVE / host / "privkey.pem"
    if not cert.is_file() or not key.is_file():
        raise RuntimeError("Missing TLS files. Obtain the certificate first.")
    text = (folder / "nginx.conf").read_text()
    for token, value in {
        "__LISTEN__": listen,
        "__HOST__": host,
        "__CERT__": cert,
        "__KEY__": key,
    }.items():
        text = text.replace(token, str(value))
    return text.encode()


def challenge(name, redirect):
    target = f"301 https://{domain(name)}$request_uri" if redirect else "404"
    return f"""server {{
    listen 80;
    server_name {domain(name)};
    if ($host != {name}) {{ return 421; }}
    access_log off;
    location ^~ /.well-known/acme-challenge/ {{ root {ACME}; }}
    location / {{ return {target}; }}
}}
""".encode()


def wait_for_app(origin):
    for _ in range(35):
        result = subprocess.run(
            [
                "curl",
                "-fs",
                "--noproxy",
                "*",
                "--max-time",
                "2",
                "-H",
                "Host: " + origin[8:],
                "-H",
                "X-Forwarded-Proto: https",
                "http://127.0.0.1:8000/api/health",
            ],
            stdout=subprocess.PIPE,
        )
        if result.returncode == 0 and b"production" in result.stdout:
            return
        time.sleep(1)
    raise RuntimeError(
        "Gunicorn did not reach production health. Check journalctl -u foodexpress"
    )


def activate(release, previous, https=None, acme=None):
    folder = release / "deployment/ec2"
    old = ENV.read_bytes()
    template = (folder / "production.env.example").read_bytes()
    current_origin = settings(old, template)
    origin = "https://" + domain(https) if https else current_origin
    site = render(folder, origin)
    if acme and current_origin != LOCAL:
        raise ValueError("ACME bootstrap is only for the initial private deployment")
    if acme:
        domain(acme)
    backup = {
        path: path.read_bytes() if path.is_file() else None
        for path in (UNIT, SITE, HTTP, ENV)
    }
    try:
        if acme:
            write(HTTP, challenge(acme, False))
        else:
            if origin != current_origin:
                updated = old.replace(
                    b"FOODEXPRESS_ORIGIN=" + current_origin.encode(),
                    b"FOODEXPRESS_ORIGIN=" + origin.encode(),
                )
                if settings(updated, template) != origin:
                    raise RuntimeError("Failed origin validation")
                write(ENV, updated, 0o600)
            write(UNIT, (folder / "foodexpress.service").read_bytes())
            write(SITE, site)
            if origin != LOCAL:
                write(HTTP, challenge(origin[8:], True))
        run(["nginx", "-t"])
        if not acme:
            link(CURRENT, release)
            run(["systemctl", "daemon-reload"])
            run(["systemctl", "enable", "nginx", "foodexpress"])
            run(["systemctl", "restart", "foodexpress"])
            wait_for_app(origin)
        run(["systemctl", "reload-or-restart", "nginx"])
        if previous and previous != release:
            link(PREVIOUS, previous)
    except BaseException:
        for path, data in backup.items():
            if data is None:
                path.unlink(missing_ok=True)
            elif not path.is_file() or path.read_bytes() != data:
                write(path, data, 0o600 if path == ENV else 0o644)
        if previous:
            link(CURRENT, previous)
        elif CURRENT.is_symlink():
            subprocess.run(["systemctl", "disable", "--now", "foodexpress"])
            CURRENT.unlink()
        run(["systemctl", "daemon-reload"])
        if previous and not acme:
            run(["systemctl", "restart", "foodexpress"])
        run(["nginx", "-t"])
        run(["systemctl", "reload-or-restart", "nginx"])
        raise
    print("Active release:", release.name, "Origin:", origin)
    if acme:
        print("HTTP challenge ready. Application remains private.")
    else:
        print("Run sudo bash /opt/foodexpress/deployment/ec2/verify.sh")


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--install", action="store_true")
    modes.add_argument("--rollback", action="store_true")
    modes.add_argument("--acme", metavar="HOST")
    modes.add_argument("--https", metavar="HOST")
    args = parser.parse_args()
    os.umask(0o022)
    if os.geteuid() != 0:
        raise RuntimeError("Run through sudo bash update.sh")
    previous = CURRENT.resolve(strict=True) if CURRENT.is_symlink() else None
    if previous and previous.parent != BASE / "releases":
        raise RuntimeError("Unmanaged release path")
    if not args.install and not previous:
        raise RuntimeError("Run install.sh first")
    if (args.acme or args.https) and Path(
        "/etc/nginx/sites-enabled/foodexpress-ip-http"
    ).exists():
        raise RuntimeError("Disable the IP site before switching to domain mode")
    if args.install:
        bundle.checked(bundle.ROOT)
        initialize()
    if (
        ENV.is_symlink()
        or not ENV.is_file()
        or ENV.stat().st_uid != 0
        or ENV.stat().st_mode & 0o077
    ):
        raise RuntimeError(
            "Expected a root-only /etc/foodexpress/production.env with mode 600"
        )
    settings(ENV.read_bytes(), (HERE / "production.env.example").read_bytes())
    for part in ("backend", "frontend", "deployment"):
        alias = BASE / part
        expected = Path("current") / part
        if alias.is_symlink() and alias.readlink() != expected:
            raise RuntimeError(f"Unexpected link at {alias}")
        if not alias.is_symlink():
            link(alias, expected)
    if args.rollback:
        if not PREVIOUS.is_symlink():
            raise RuntimeError("No previous release to roll back to")
        release = PREVIOUS.resolve(strict=True)
        if release.parent != BASE / "releases":
            raise RuntimeError("Unexpected rollback path")
    elif args.acme or args.https:
        release = previous
    else:
        release = stage(bundle.checked(bundle.ROOT))
    if args.rollback:
        # An older release may have a different runtime allowlist.
        run([sys.executable, "-I", "-B", str(release / "deployment/ec2/bundle.py")])
    else:
        bundle.checked(release)
    activate(release, previous, args.https, args.acme)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Deployment stopped: {exc}") from None
