"""Interactive first-administrator setup. Never accept credentials in arguments."""

import argparse
import os
import time
from botocore.exceptions import EndpointConnectionError
from contextlib import nullcontext

from run_cloud import configure_cloud, windows_trust


def verify_cloud_target(users):
    meta = users.meta.client.meta
    if (
        os.environ.get("AWS_PROFILE") != "foodexpress-dev"
        or os.environ.get("USE_LOCAL_DYNAMODB") != "false"
        or meta.region_name != "ap-south-2"
        or meta.endpoint_url != "https://dynamodb.ap-south-2.amazonaws.com"
    ):
        raise SystemExit("Unexpected AWS target. Stopped before accessing Users.")
    print("AWS profile: foodexpress-dev | Region:", meta.region_name)
    print("DynamoDB endpoint:", meta.endpoint_url)


def scan_admins(users, options, cloud):
    # One more attempt after the SDK's own retries, only for the count read.
    try:
        return users.scan(**options)
    except EndpointConnectionError:
        if not cloud:
            raise
        print("DynamoDB unreachable. Retrying the read-only check once...")
        time.sleep(2)
        return users.scan(**options)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--local", action="store_true")
    mode.add_argument("--cloud", action="store_true")
    parser.add_argument("action", choices=["check", "create"])
    args = parser.parse_args()
    os.environ["SMS_ENABLED"] = "false"
    if args.cloud:
        configure_cloud(check_only=True)
    else:
        os.environ.update(
            ENVIRONMENT="development",
            USE_LOCAL_DYNAMODB="true",
            DYNAMODB_ENDPOINT_URL="http://127.0.0.1:8000",
            FLASK_DEBUG="false",
            SNS_ENABLED="false",
        )
    from app import app
    from services import dynamodb_service as db
    from botocore.exceptions import BotoCoreError, ClientError
    from boto3.dynamodb.conditions import Attr

    try:
        with windows_trust() if args.cloud else nullcontext(), app.app_context():
            users = db.table("Users")
            if args.cloud:
                verify_cloud_target(users)
            else:
                print("Target: DynamoDB Local")
            options = dict(
                Select="COUNT",
                ConsistentRead=True,
                FilterExpression=Attr("role").eq("admin"),
            )
            while True:
                page = scan_admins(users, options, args.cloud)
                if page["Count"]:
                    print("An administrator already exists. No changes made.")
                    return
                if not page.get("LastEvaluatedKey"):
                    break
                options["ExclusiveStartKey"] = page["LastEvaluatedKey"]
            print("No administrator found.")
            if args.action == "create":
                import sys

                if not sys.stdin.isatty():
                    raise SystemExit(
                        "Use an interactive terminal to enter credentials."
                    )
                app.cli.main(args=["create-admin"], prog_name="foodexpress")
    except EndpointConnectionError:
        hint = (
            "Check DNS and outbound HTTPS to dynamodb.ap-south-2.amazonaws.com:443."
            if args.cloud
            else "Check DynamoDB Local on 127.0.0.1:8000."
        )
        raise SystemExit(
            "Administrator check failed: EndpointConnectionError. " + hint
        ) from None
    except (BotoCoreError, ClientError) as exc:
        raise SystemExit("Administrator check failed: " + type(exc).__name__) from None


if __name__ == "__main__":
    main()
