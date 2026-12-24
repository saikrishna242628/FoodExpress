"""Allowlisted, case-sensitive EC2 packaging and release inspection (stdlib only)."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "backend": "app.py config.py operations.py photos.json",
    "backend/templates": "portal.html",
    "backend/middleware": "__init__.py authentication.py",
    "backend/routes": "__init__.py admin_routes.py auth_routes.py food_routes.py health_routes.py session_routes.py shop.py user_routes.py",
    "backend/services": "__init__.py auth_service.py dynamodb_service.py events.py schema.py sms.py sms_store.py",
    "backend/utils": "__init__.py checkout_diagnostics.py error_handlers.py responses.py",
    "frontend": "index.html credits.html",
    "frontend/css": "portal.css animations.css components.css responsive.css shop.css style.css",
    "frontend/js": "portal.js admin.js api.js customer.js dictionary.js discovery.js effects.js language.js main.js navigation.js photos.js shop.js translations.js ui.js",
    "frontend/assets": "mark.svg",
    "frontend/assets/fonts": "dm-sans-LICENSE.txt dm-sans.woff2 fraunces-LICENSE.txt fraunces.woff2",
    "deployment/ec2": "bundle.py release.py verify.py install.sh update.sh verify.sh foodexpress.service nginx.conf nginx-ip.conf public-ip.sh PUBLIC_IP.md requirements.txt production.env.example README.md",
}
MANIFEST = "deployment/ec2/SHA256SUMS"
IMAGE_DIR = "frontend/assets/images/"
SECRET = re.compile(
    rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|(?:AKIA|ASIA)[A-Z0-9]{16}|"
    rb"(?im:^\s*(?:AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|AWS_SESSION_TOKEN|SECRET_KEY|SMS_TEST_PHONE)\s*=\s*[a-zA-Z0-9/+_-]{8,}\s*$)"
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read(root, name):
    file = root
    for part in name.split("/"):
        # Test actual directory entries even when building on Windows.
        require(part in os.listdir(file), f"Missing or incorrect case: {name}")
        file = file / part
        require(
            not file.is_symlink() and not getattr(file, "is_junction", lambda: False)(),
            f"Unsafe link: {name}",
        )
    require(file.is_file(), f"Not regular: {name}")
    return file.read_bytes()


def collect(root):
    names = {
        f"{folder}/{f}" for folder, entries in FILES.items() for f in entries.split()
    }
    for image in (root / IMAGE_DIR).iterdir():
        if re.fullmatch(
            r"(?:menu-food[0-9]{3}|dish[0-9]{1,2}|feast(?:-small)?)\.webp|food-placeholder\.svg",
            image.name,
        ):
            names.add(IMAGE_DIR + image.name)
    files = {}
    for name in sorted(names):
        data = read(root, name)
        require(not SECRET.search(data), f"Possible sensitive content in {name}")
        if name.endswith(".webp"):
            require(
                data[:4] == b"RIFF"
                and data[8:12] == b"WEBP"
                and len(data) == 8 + int.from_bytes(data[4:8], "little"),
                f"Bad WebP: {name}",
            )
        elif name.endswith(".woff2"):
            require(data[:4] == b"wOF2", f"Bad font: {name}")
        else:
            data.decode("utf-8")
            data = data.replace(b"\r\n", b"\n")
            if name.endswith(".py"):
                compile(data, name, "exec")
            if name.endswith(".sh"):
                require(
                    b"\r" not in data and data.startswith(b"#!/usr/bin/env bash\n"),
                    f"Shell encoding: {name}",
                )
        files[name] = data
    photos = json.loads(files["backend/photos.json"])
    require(
        set(photos) == {f"FOOD{i:03}" for i in range(1, 61)}
        and len(set(photos.values())) == 60,
        "Expected 60 distinct menu images",
    )
    for image in list(photos.values()) + [
        "feast.webp",
        "feast-small.webp",
        "food-placeholder.svg",
    ]:
        require(IMAGE_DIR + image in files, f"Missing exact image: {image}")
    for name, data in files.items():
        if name.endswith((".css", ".html", ".js")):
            text = data.decode()
            require(
                not re.search(
                    r"https?://(?:localhost|127\.0\.0\.1)|https?://[^\s'\"]+/api/", text
                ),
                f"Non-relative API in {name}",
            )
            for link in re.findall(
                r"/static/([\w./-]+\.(?:woff2|css|js|html|webp|svg))\b", text
            ):
                require("frontend/" + link in files, f"Unresolved {link} in {name}")
    require(
        b'fetch("/api" + path' in files["frontend/js/api.js"], "Unexpected API base"
    )
    require(
        b"\nSECRET_KEY=\n" in files["deployment/ec2/production.env.example"],
        "Template must have a blank key",
    )
    return files


def manifest(files):
    return "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n"
        for name, data in sorted(files.items())
    ).encode()


def checked(root):
    files = collect(root)
    require(
        read(root, MANIFEST) == manifest(files),
        "Release checksum mismatch. Extract a fresh archive.",
    )
    return files


def build():
    files = collect(ROOT)
    files[MANIFEST] = manifest(files)
    target = ROOT / "FoodExpress-EC2.zip"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        draft = Path(tmp) / target.name
        with ZipFile(draft, "w") as archive:
            for name, data in sorted(files.items()):
                entry = ZipInfo(name)
                entry.create_system = 3
                mode = 0o755 if name.endswith(".sh") else 0o644
                entry.external_attr = (stat.S_IFREG | mode) << 16
                archive.writestr(
                    entry, data, compress_type=ZIP_DEFLATED, compresslevel=9
                )
        with ZipFile(draft) as archive:
            require(
                archive.testzip() is None
                and sorted(archive.namelist()) == sorted(files),
                "Invalid ZIP",
            )
            require(
                all(archive.read(name) == data for name, data in files.items()),
                "ZIP data mismatch",
            )
            require(
                {p.split("/")[0] for p in files}
                == {"backend", "frontend", "deployment"},
                "Unexpected ZIP roots",
            )
        os.replace(draft, target)
    print(
        f"Verified {len(files)} files, 60 menu photos and {sum(p.endswith('.webp') for p in files)} total WebPs."
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--package"]:
        build()
    else:
        checked(ROOT)
        print("PASS release checksums, case-sensitive assets and API paths")
