import os
import re
import boto3
from dotenv import load_dotenv
from flask import g, has_app_context
from botocore.config import Config

if os.getenv("ENVIRONMENT") != "production":
    load_dotenv()
region = os.getenv("AWS_REGION", "ap-southeast-2")
environment = os.getenv("ENVIRONMENT", "development")
production = environment == "production"
cloud = environment == "cloud"
local = os.getenv("USE_LOCAL_DYNAMODB", "true").lower()
endpoint = (
    None
    if production or cloud
    else os.getenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8000")
)
sns = os.getenv("SNS_ENABLED", "false").lower() == "true"
topic = os.getenv("SNS_TOPIC_ARN", "")
status_topic = os.getenv("SNS_STATUS_TOPIC_ARN", "")
if production:
    if any(
        os.getenv(name)
        for name in (
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_SESSION_TOKEN",
            "AWS_PROFILE",
            "AWS_DEFAULT_PROFILE",
            "AWS_WEB_IDENTITY_TOKEN_FILE",
            "AWS_CONTAINER_CREDENTIALS_FULL_URI",
            "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
            "AWS_EC2_METADATA_SERVICE_ENDPOINT",
        )
    ):
        raise RuntimeError(
            "EC2 requires the instance role without credential overrides"
        )
    # Disable both shared SDK files and the legacy Boto credential file.
    for setting in ("AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE", "BOTO_CONFIG"):
        os.environ[setting] = os.devnull
    os.environ["AWS_EC2_METADATA_V1_DISABLED"] = "true"

if production or cloud:
    if (
        local != "false"
        or not os.getenv("AWS_REGION")
        or os.getenv("FLASK_DEBUG", "false").lower() != "false"
    ):
        raise RuntimeError(
            "AWS requires explicit AWS region, local mode off and debug off"
        )
    if cloud and not os.getenv("AWS_PROFILE"):
        raise RuntimeError("Laptop cloud mode requires a named profile")
    if sns:
        regional_topic = re.compile(
            rf"arn:aws:sns:{re.escape(region)}:[0-9]{{12}}:[A-Za-z0-9_-]{{1,256}}"
        )
        if not regional_topic.fullmatch(topic) or (
            status_topic and not regional_topic.fullmatch(status_topic)
        ):
            raise RuntimeError(
                "Configure a regional standard SNS topic in SNS_TOPIC_ARN"
            )
        if status_topic == topic:
            raise RuntimeError("Use a separate SNS topic for status events")
elif (
    environment not in ("development", "testing")
    or local != "true"
    or sns
    or not re.fullmatch(r"http://(localhost|127\.0\.0\.1):[0-9]{1,5}", endpoint)
):
    raise RuntimeError("Development requires loopback DynamoDB and SNS disabled")


def aws_session():
    # A named profile is only selected for laptop cloud testing. On EC2
    # leave credential discovery to the SDK, including the instance role.
    session = (
        boto3.Session(profile_name=os.environ["AWS_PROFILE"])
        if cloud
        else boto3.Session()
    )
    if production and getattr(session.get_credentials(), "method", None) != "iam-role":
        raise RuntimeError("EC2 instance-role credentials unavailable")
    return session


def get_dynamodb():
    if has_app_context() and "db" in g:
        return g.db
    options = {}
    if local == "true":
        # These placeholders are only valid for a validated loopback endpoint.
        options.update(
            endpoint_url=endpoint.replace("localhost", "127.0.0.1"),
            aws_access_key_id="local",
            aws_secret_access_key="local",
        )
    session = aws_session()
    db = session.resource(
        "dynamodb",
        region_name=region,
        config=Config(
            ignore_configured_endpoint_urls=True,
            account_id_endpoint_mode="disabled",
            connect_timeout=5 if cloud else 2,
            read_timeout=10 if cloud else 5,
            retries={"mode": "standard", "max_attempts": 2},
        ),
        **options,
    )
    if (
        (cloud or production)
        and db.meta.client.meta.endpoint_url
        != f"https://dynamodb.{region}.amazonaws.com"
    ):
        raise RuntimeError("Unexpected cloud DynamoDB endpoint")
    if has_app_context():
        g.db = db
    return db


def table(name):
    return get_dynamodb().Table(name)


def records(name, **kwargs):
    dbtable = table(name)
    read = dbtable.query if "IndexName" in kwargs else dbtable.scan
    while True:
        page = read(**kwargs)
        yield from page["Items"]
        if not page.get("LastEvaluatedKey"):
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
