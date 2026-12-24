"""Production preflight. Uses STS identity and read-only DynamoDB calls only."""

from pathlib import Path
import os
import sys

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / "backend"), str(BASE / "deployment/ec2")]
from botocore.config import Config
from botocore.exceptions import ClientError
from boto3.dynamodb.conditions import Key
from app import app
from services import dynamodb_service as db, sms
from services.schema import TABLE_KEYS, validate_table
import bundle

REGION = "ap-south-2"
ACCOUNT = "444117264787"
ROLE = "FoodExpress-EC2-Role"
TOPIC = f"arn:aws:sns:{REGION}:{ACCOUNT}:FoodOrderNotifications"


def check(ok, description):
    if not ok:
        raise RuntimeError(description)


def role():
    check(
        db.production and not db.cloud and db.local == "false" and db.endpoint is None,
        "Production DynamoDB is required",
    )
    check(
        db.region == REGION and db.sns and db.topic == TOPIC and not db.status_topic,
        "Expected the Hyderabad administrator email topic only",
    )
    check(
        os.getenv("SMS_ENABLED") == "false" and not sms.enabled(), "SMS must remain off"
    )
    check(
        not app.debug
        and app.config["TRUST_NGINX"]
        and app.config["SESSION_COOKIE_SECURE"]
        and app.config["SESSION_COOKIE_HTTPONLY"]
        and app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
        and app.config["TRUSTED_HOSTS"]
        and app.config["FOODEXPRESS_ORIGIN"].startswith("https://"),
        "Expected trusted HTTPS proxy, host and secure cookies",
    )
    session = db.aws_session()
    check(
        session.get_credentials().method == "iam-role",
        "Missing EC2 instance credentials",
    )
    client = session.client(
        "sts",
        region_name=REGION,
        config=Config(
            ignore_configured_endpoint_urls=True,
            connect_timeout=3,
            read_timeout=5,
            retries={"total_max_attempts": 2},
        ),
    )
    ident = client.get_caller_identity()
    check(
        ident.get("Account") == ACCOUNT
        and ident.get("Arn", "").startswith(
            f"arn:aws:sts::{ACCOUNT}:assumed-role/{ROLE}/"
        ),
        "Expected FoodExpress-EC2-Role in the configured account",
    )
    print(
        "PASS production, instance role, Hyderabad, HTTPS cookies, administrator topic settings and SMS off"
    )


def guard(model, **kwargs):
    if model.name not in {"DescribeTable", "GetItem", "Scan", "Query"}:
        raise RuntimeError("Refused a non-read DynamoDB operation")


def tables(resource):
    client = resource.meta.client
    client.meta.events.register("before-call.dynamodb", guard)
    probe = "foodexpress-read-only-probe"
    for name, key in TABLE_KEYS.items():
        try:
            validate_table(name, client.describe_table(TableName=name)["Table"])
            print("PASS", name, "schema")
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in (
                "AccessDenied",
                "AccessDeniedException",
            ):
                raise
            print(
                "WARN",
                name,
                "DescribeTable denied. Full schema unverified. Testing runtime reads.",
            )
        table = resource.Table(name)
        table.get_item(Key={key: probe}, ProjectionExpression=key, ConsistentRead=True)
        table.scan(Select="COUNT", Limit=1)
        print("PASS", name, "GetItem and Scan")
    resource.Table("Orders").query(
        IndexName="UserOrdersIndex",
        Select="COUNT",
        Limit=1,
        KeyConditionExpression=Key("user_id").eq(probe) & Key("created_at").gte("0"),
    )
    print("PASS UserOrdersIndex Query")


def validate():
    role()
    if sys.argv[1:] == ["role"]:
        return
    files = bundle.checked(BASE)
    print("PASS Linux paths, release checksums, frontend references and photo map")
    with app.app_context():
        tables(db.get_dynamodb())
        web = app.test_client()
        origin = app.config["FOODEXPRESS_ORIGIN"]
        response = web.get("/api/foods?limit=100", base_url=origin)
        check(response.status_code == 200, "Flask menu read failed")
        items = response.get_json()["data"]
        expected = {f"FOOD{i:03}" for i in range(1, 61)}
        check(
            expected.issubset({i["food_id"] for i in items}),
            "Expected original FOOD001 through FOOD060 in menu",
        )
        for food in items:
            if food["food_id"] in expected:
                path = food.get("image_url", "")
                check(
                    path.endswith(".webp") and f"frontend/{path}" in files,
                    "Original menu item missing a local WebP",
                )
        print("PASS Flask menu reads and 60 original image paths")
        csrf = web.get("/api/auth/csrf", base_url=origin)
        cookie = csrf.headers.get("Set-Cookie", "")
        check(
            all(
                v in cookie
                for v in (
                    "__Host-foodexpress=",
                    "Secure",
                    "HttpOnly",
                    "SameSite=Lax",
                    "Path=/",
                )
            ),
            "CSRF session cookie flags",
        )
        print("PASS CSRF cookie flags. No write or notification attempted.")


if __name__ == "__main__":
    try:
        validate()
    except ClientError as exc:
        print(
            "FAIL", exc.operation_name, exc.response["Error"]["Code"], file=sys.stderr
        )
        raise SystemExit(1)
    except RuntimeError as exc:
        raise SystemExit(f"FAIL {exc}") from None
    except Exception as exc:
        raise SystemExit(
            f"FAIL {type(exc).__name__}. Check role, network and service configuration."
        ) from None
