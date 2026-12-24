"""Insert the frozen FoodExpress sample menu. No AWS calls without --upload or --verify."""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

PROFILE = "foodexpress-dev"
REGION = "ap-south-2"
TABLE = "FoodItems"
SNAPSHOT = Path(__file__).resolve().parents[1] / "data" / "food_items.json"
# Digest of all original typed attributes, independent of file formatting.
EXPECTED_SHA256 = "04966e9d0f2ca039d16741b65c2449d97ba5065bfb8ec4b10e83b93bfe83ba41"
SCHEMA = {
    "food_id": "S",
    "name": "S",
    "category": "S",
    "description": "S",
    "image_url": "S",
    "created_at": "S",
    "price": "N",
    "rating": "N",
    "is_vegetarian": "BOOL",
    "availability": "BOOL",
    "featured": "BOOL",
}


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def validate(items):
    """Validate the complete snapshot before constructing any AWS client."""
    if not isinstance(items, list) or len(items) != 60:
        raise ValueError("Expected exactly 60 items")
    for index, item in enumerate(items, start=1):
        fid = f"FOOD{index:03d}"
        if not isinstance(item, dict) or item.keys() != SCHEMA.keys():
            raise ValueError(f"{fid}: unexpected or missing attributes")
        for key, tag in SCHEMA.items():
            attr = item[key]
            if not isinstance(attr, dict) or set(attr) != {tag}:
                raise ValueError(f"{fid}: invalid DynamoDB type for {key}")
            value = attr[tag]
            if tag == "BOOL":
                if type(value) is not bool:
                    raise ValueError(f"{fid}: invalid boolean for {key}")
            elif (
                not isinstance(value, str)
                or not value.strip()
                or not value.isprintable()
            ):
                raise ValueError(f"{fid}: invalid value for {key}")
        if item["food_id"]["S"] != fid:
            raise ValueError(f"Expected unique, ordered ID {fid}")
        for key, maximum in (("price", 999999), ("rating", 5)):
            number = item[key]["N"]
            if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", number) or not (
                0 < Decimal(number) <= maximum
            ):
                raise ValueError(f"{fid}: invalid {key}")
        if not re.fullmatch(
            r"assets/images/[\w-]+\.(?:jpg|svg)", item["image_url"]["S"]
        ):
            raise ValueError(f"{fid}: invalid original image path")
        try:
            timestamp = datetime.fromisoformat(item["created_at"]["S"])
            if timestamp.tzinfo is None:
                raise ValueError
        except ValueError:
            raise ValueError(f"{fid}: invalid creation timestamp") from None

    canonical = json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(canonical).hexdigest() != EXPECTED_SHA256:
        raise ValueError("Snapshot differs from the original 60 FoodItems records")


def cloud_client():
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    client = session.client(
        "dynamodb",
        region_name=REGION,
        config=Config(
            ignore_configured_endpoint_urls=True,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )
    table = client.describe_table(TableName=TABLE)["Table"]
    types = {
        a["AttributeName"]: a["AttributeType"] for a in table["AttributeDefinitions"]
    }
    if (
        table["TableName"] != TABLE
        or table["TableStatus"] != "ACTIVE"
        or table["KeySchema"] != [{"AttributeName": "food_id", "KeyType": "HASH"}]
        or types.get("food_id") != "S"
    ):
        raise ValueError(
            "Expected ACTIVE FoodItems with only a String food_id partition key"
        )
    return client


def upload(client, items):
    inserted = skipped = 0
    for item in items:
        fid = item["food_id"]["S"]
        try:
            client.put_item(
                TableName=TABLE,
                Item=item,
                ConditionExpression="attribute_not_exists(food_id)",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                print(
                    f"Stopped at {fid}. Run --verify before retrying.", file=sys.stderr
                )
                raise
            skipped += 1
            print(f"{fid} already exists, unchanged")
        else:
            inserted += 1
    print(
        f"Inserted {inserted}, skipped existing {skipped}. Run --verify to compare all fields."
    )
    return 0


def verify(client, items):
    """Check only the 60 keys. Extra unrelated items in FoodItems are ignored."""
    missing = different = 0
    for item in items:
        fid = item["food_id"]["S"]
        actual = client.get_item(
            TableName=TABLE,
            Key={"food_id": item["food_id"]},
            ConsistentRead=True,
        ).get("Item")
        if actual is None:
            print(f"{fid} missing")
            missing += 1
        elif actual != item:
            print(f"{fid} differs")
            different += 1
    print(
        f"Matched {len(items)-missing-different}, missing {missing}, different {different}"
    )
    return 1 if missing or different else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--dry-run", action="store_true", help="Validate offline (default)"
    )
    modes.add_argument(
        "--upload", action="store_true", help="Insert only missing food IDs"
    )
    modes.add_argument(
        "--verify", action="store_true", help="Read and compare all 60 items"
    )
    args = parser.parse_args(argv)
    try:
        items = json.loads(
            SNAPSHOT.read_text(encoding="utf-8"), object_pairs_hook=unique_fields
        )
        validate(items)
    except (OSError, ValueError) as exc:
        print(f"Snapshot validation failed: {exc}", file=sys.stderr)
        return 2

    print(f"Profile {PROFILE} | Region {REGION} | Table {TABLE}")
    print("Validated 60 original records, FOOD001 to FOOD060, 11 attributes each.")
    if not (args.upload or args.verify):
        print("Dry run complete. No AWS requests or database writes.")
        return 0

    try:
        client = cloud_client()
        return upload(client, items) if args.upload else verify(client, items)
    except ClientError as exc:
        # Do not print raw SDK exceptions, credentials, endpoint data or records.
        print(f"AWS request failed: {exc.response['Error']['Code']}", file=sys.stderr)
    except (BotoCoreError, OSError, ValueError) as exc:
        print(
            f"Cloud operation stopped ({type(exc).__name__}). Check profile, region and table schema.",
            file=sys.stderr,
        )
    return 2


if __name__ == "__main__":
    sys.exit(main())
