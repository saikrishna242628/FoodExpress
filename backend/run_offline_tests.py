"""Run the application and Edge suites in a temporary tree with isolated DynamoDB Local."""

import sys, os, shutil, tempfile, subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.environ.update(
    DYNAMODB_HOME=os.getenv("DYNAMODB_HOME", str(root.parent / "DynamoDBLocal")),
    AWS_EC2_METADATA_DISABLED="true",
    AWS_SHARED_CREDENTIALS_FILE=os.devnull,
    AWS_CONFIG_FILE=os.devnull,
    AWS_DEFAULT_REGION="ap-south-2",
    AWS_REGION="ap-south-2",
    PYTHONDONTWRITEBYTECODE="1",
    SMS_ENABLED="false",
    SNS_ENABLED="false",
    PYTHON_DOTENV_DISABLED="1",
    NO_PROXY="127.0.0.1,localhost",
)
for key in (
    "AWS_PROFILE",
    "AWS_DEFAULT_PROFILE",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
):
    os.environ.pop(key, None)
with tempfile.TemporaryDirectory(prefix="fxoffline-") as d:
    tmp = Path(d)
    for name in ("frontend", "backend", "deployment"):
        shutil.copytree(
            root / name,
            tmp / name,
            ignore=shutil.ignore_patterns(
                ".venv",
                ".env*",
                ".pytest_cache",
                "*.db",
                "*.log",
                "__pycache__",
                "instance",
                "node_modules",
                "previews",
                "*.sqlite*",
            ),
        )
    os.chdir(tmp / "backend")
    sys.path[:0] = [str(tmp / "backend"), str(tmp / "backend" / "tests")]
    from botocore.httpsession import URLLib3Session
    from urllib.parse import urlsplit

    send = URLLib3Session.send

    def local(self, req):
        if urlsplit(req.url).hostname != "127.0.0.1":
            raise RuntimeError("External AWS traffic blocked")
        return send(self, req)

    URLLib3Session.send = local
    from playwright.sync_api import Browser

    orig = Browser.new_page

    def offline(self, *args, **kw):
        p = orig(self, *args, **kw)
        p.route(
            "**/*",
            lambda r: (
                r.continue_()
                if urlsplit(r.request.url).hostname == "127.0.0.1"
                else r.abort()
            ),
        )
        return p

    Browser.new_page = offline
    import pytest

    try:
        result = pytest.main(
            [
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "tests",
                "tests/browser_check.py",
                "tests/browser_portal.py",
                "--show-capture=no",
            ]
        )
    finally:
        os.chdir(root)
    sys.exit(result)
