"""Run the laptop against the existing AWS tables, or check them using only reads."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import ssl
import tempfile

from botocore.exceptions import BotoCoreError, ClientError

from services.schema import TABLE_KEYS, validate_table


def configure_cloud(*, check_only=False):
    # Only the Python child process receives these settings. Leave .env alone.
    os.environ.update(
        ENVIRONMENT="cloud",
        AWS_PROFILE="foodexpress-dev",
        AWS_REGION="ap-south-2",
        USE_LOCAL_DYNAMODB="false",
        DYNAMODB_ENDPOINT_URL="",
        AWS_EC2_METADATA_DISABLED="true",
        SNS_ENABLED="false" if check_only else "true",
        FLASK_DEBUG="false",
        TRUST_NGINX="false",
    )


@contextmanager
def windows_trust():
    """Use Windows trusted public CAs with botocore, keeping TLS checks enabled."""
    if os.name != "nt" or os.environ.get("AWS_CA_BUNDLE"):
        yield
        return
    with tempfile.TemporaryDirectory(prefix="foodexpress-") as directory:
        path = Path(directory) / "trusted.pem"
        roots = ssl.create_default_context().get_ca_certs(binary_form=True)
        path.write_text("".join(ssl.DER_cert_to_PEM_cert(c) for c in roots), "ascii")
        os.environ["AWS_CA_BUNDLE"] = str(path)
        try:
            yield
        finally:
            os.environ.pop("AWS_CA_BUNDLE", None)


def error_code(exc):
    if isinstance(exc, ClientError):
        return exc.response["Error"]["Code"]
    return type(exc).__name__


def only_reads(model, **kwargs):
    if model.name not in {"DescribeTable", "GetItem", "Scan", "Query"}:
        raise RuntimeError("Blocked non-read DynamoDB request during check")


def check_cloud(app, db):
    """Use the same Flask context and DynamoDB resource throughout the check."""
    from boto3.dynamodb.conditions import Key

    db.meta.client.meta.events.register("before-call.dynamodb", only_reads)
    failures = []

    def report(label, error=None):
        if error:
            failures.append(label)
            print(f"FAIL {label} ({error})")
        else:
            print(f"PASS {label}")

    # Only this short-lived check process needs the sanitized SDK error codes.
    def diagnostic_error(exc):
        return {"code": error_code(exc)}, 503

    app.register_error_handler(ClientError, diagnostic_error)
    app.register_error_handler(BotoCoreError, diagnostic_error)
    for name in TABLE_KEYS:
        label = f"{name} DescribeTable and schema"
        if name == "Orders":
            label += " including UserOrdersIndex"
        try:
            validate_table(name, db.meta.client.describe_table(TableName=name)["Table"])
            report(label)
        except (ClientError, BotoCoreError, RuntimeError) as exc:
            report(
                label, str(exc) if isinstance(exc, RuntimeError) else error_code(exc)
            )

    client = app.test_client()
    menu = client.get("/api/foods?page=1&limit=100")
    body = menu.get_json(silent=True) or {}
    rows = body.get("data", [])
    ids = {row["food_id"] for row in rows}
    expected = {f"FOOD{i:03d}" for i in range(1, 61)}
    valid = (
        menu.status_code == 200
        and body.get("success")
        and body.get("count") == 60
        and len(rows) == 60
        and ids == expected
    )
    report(
        f"Flask FoodItems Scan HTTP {menu.status_code}, {len(ids)} unique dishes",
        None if valid else body.get("code", "expected FOOD001 through FOOD060"),
    )
    detail = client.get("/api/foods/FOOD001")
    body = detail.get_json(silent=True) or {}
    valid = (
        detail.status_code == 200 and body.get("data", {}).get("food_id") == "FOOD001"
    )
    report(
        "Flask FoodItems GetItem FOOD001",
        None if valid else body.get("code", "missing"),
    )

    # Never fetch customer details. These keys cannot be application-generated IDs.
    probe = "foodexpress-read-only-probe"
    for name in ("Users", "Orders"):
        table = db.Table(name)
        key = TABLE_KEYS[name]
        reads = [
            (
                "GetItem",
                table.get_item,
                dict(
                    Key={key: probe},
                    ConsistentRead=True,
                    ProjectionExpression=key,
                ),
            ),
            ("Scan", table.scan, dict(Select="COUNT", Limit=1)),
        ]
        if name == "Orders":
            reads.append(
                (
                    "UserOrdersIndex Query",
                    table.query,
                    dict(
                        IndexName="UserOrdersIndex",
                        Select="COUNT",
                        Limit=1,
                        KeyConditionExpression=Key("user_id").eq(probe),
                    ),
                )
            )
        for label, read, options in reads:
            try:
                read(**options)
                report(f"{name} {label}")
            except (ClientError, BotoCoreError) as exc:
                report(f"{name} {label}", error_code(exc))
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check reads and exit")
    args = parser.parse_args()
    configure_cloud(check_only=args.check)
    from app import app
    from services import dynamodb_service as db

    if not db.cloud or app.config["ENVIRONMENT"] != "cloud":
        raise RuntimeError("Unexpected database mode")
    if db.sns != (not args.check):
        raise RuntimeError("Unexpected SNS setting for cloud launch")
    state = "on" if db.sns else "off"
    print(f"FoodExpress AWS / {os.environ['AWS_PROFILE']} / {db.region} / SNS {state}")
    with windows_trust():
        try:
            if args.check:
                with app.app_context():
                    return check_cloud(app, db.get_dynamodb())
            # A normal start only needs menu access. Catalogue changes are allowed.
            response = app.test_client().get("/api/foods?limit=1")
            if response.status_code != 200:
                print(
                    "Cloud menu unavailable. Run start_cloud.ps1 -CheckOnly for details."
                )
                return 1
            print(f"Cloud menu accessible ({response.get_json()['count']} foods).")
            app.run(host="127.0.0.1", port=5001, debug=False, use_reloader=False)
        except (ClientError, BotoCoreError) as exc:
            print(f"AWS connection failed ({error_code(exc)})")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
