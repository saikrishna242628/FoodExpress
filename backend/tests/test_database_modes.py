"""No Java, credentials, network, table setup or live records required."""

import os
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from run_cloud import configure_cloud, only_reads
from services.schema import validate_table

SERVICE = Path(__file__).resolve().parents[1] / "services" / "dynamodb_service.py"


TOPIC = "arn:aws:sns:ap-south-2:000000000000:NewOrders"


class DatabaseModes(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, clear=True))
        self.enterContext(patch("dotenv.load_dotenv"))
        self.session = self.enterContext(patch("boto3.Session"))
        self.session.return_value.get_credentials.return_value.method = "iam-role"
        self.resource = self.session.return_value.resource
        self.resource.return_value.meta.client.meta.endpoint_url = (
            "https://dynamodb.ap-south-2.amazonaws.com"
        )

    def connect(self):
        service = runpy.run_path(str(SERVICE))
        service["get_dynamodb"]()
        return self.resource.call_args.kwargs

    def test_local_is_the_default(self):
        options = self.connect()
        self.assertEqual(options["endpoint_url"], "http://127.0.0.1:8000")
        self.assertEqual(options["aws_access_key_id"], "local")
        self.assertEqual(options["aws_secret_access_key"], "local")

    def test_cloud_check_ignores_local_settings_and_disables_sns(self):
        os.environ.update(
            SNS_ENABLED="true",
            AWS_PROFILE="other",
            FLASK_DEBUG="true",
            AWS_ENDPOINT_URL_DYNAMODB="http://localhost:8000",
            DYNAMODB_ENDPOINT_URL="http://127.0.0.1:8000",
        )
        configure_cloud(check_only=True)
        self.resource.return_value.meta.client.meta.endpoint_url = (
            "https://dynamodb.ap-south-2.amazonaws.com"
        )
        options = self.connect()
        self.session.assert_called_once_with(profile_name="foodexpress-dev")
        self.assertEqual(set(options), {"region_name", "config"})
        self.assertEqual(options["region_name"], "ap-south-2")
        self.assertTrue(options["config"].ignore_configured_endpoint_urls)
        self.assertEqual(os.environ["SNS_ENABLED"], "false")

    def test_cloud_launch_enables_regional_order_topic(self):
        os.environ.update(SNS_ENABLED="false", SNS_TOPIC_ARN=TOPIC)
        configure_cloud()
        service = runpy.run_path(str(SERVICE))
        self.assertTrue(service["cloud"] and service["sns"])
        self.assertEqual(service["topic"], TOPIC)
        self.assertEqual(service["status_topic"], "")
        service["aws_session"]()
        self.session.assert_called_once_with(profile_name="foodexpress-dev")

    def test_sns_rejects_local_missing_cross_region_and_shared_topics(self):
        with patch.dict(os.environ, SNS_ENABLED="true", SNS_TOPIC_ARN=TOPIC):
            with self.assertRaisesRegex(RuntimeError, "SNS disabled"):
                self.connect()
        configure_cloud()
        for topic in ("", TOPIC.replace("ap-south-2", "us-east-1"), TOPIC + ".fifo"):
            with self.subTest(topic=topic), patch.dict(os.environ, SNS_TOPIC_ARN=topic):
                with self.assertRaisesRegex(RuntimeError, "SNS topic"):
                    self.connect()
        with patch.dict(os.environ, SNS_TOPIC_ARN=TOPIC, SNS_STATUS_TOPIC_ARN=TOPIC):
            with self.assertRaisesRegex(RuntimeError, "separate SNS topic"):
                self.connect()
        self.session.assert_not_called()

    def test_cloud_rejects_unexpected_endpoint(self):
        configure_cloud(check_only=True)
        self.resource.return_value.meta.client.meta.endpoint_url = (
            "http://localhost:8000"
        )
        with self.assertRaisesRegex(RuntimeError, "Unexpected cloud"):
            self.connect()

    def test_production_uses_default_credential_chain(self):
        os.environ.update(
            ENVIRONMENT="production",
            USE_LOCAL_DYNAMODB="false",
            AWS_REGION="ap-south-2",
            DYNAMODB_ENDPOINT_URL="http://localhost:8000",
        )
        options = self.connect()
        self.session.assert_called_once_with()
        self.assertEqual(set(options), {"region_name", "config"})
        self.assertTrue(options["config"].ignore_configured_endpoint_urls)

    def test_production_refuses_profiles_and_non_instance_credentials(self):
        os.environ.update(
            ENVIRONMENT="production",
            USE_LOCAL_DYNAMODB="false",
            AWS_REGION="ap-south-2",
        )
        for name in (
            "AWS_PROFILE",
            "AWS_ACCESS_KEY_ID",
            "AWS_CONTAINER_CREDENTIALS_FULL_URI",
        ):
            with patch.dict(os.environ, {name: "untrusted"}), self.assertRaisesRegex(
                RuntimeError, "overrides"
            ):
                self.connect()
        for source in ("env", "shared-credentials-file", "assume-role", None):
            self.session.return_value.get_credentials.return_value.method = source
            with self.assertRaisesRegex(RuntimeError, "instance-role"):
                self.connect()
        self.resource.assert_not_called()

    def test_unsafe_combinations_fail_before_connecting(self):
        for settings in (
            {"ENVIRONMENT": "production"},
            {"USE_LOCAL_DYNAMODB": "false"},
            {"DYNAMODB_ENDPOINT_URL": "http://example.org:8000"},
            {"ENVIRONMENT": "cloud", "AWS_REGION": "ap-south-2"},
            {
                "ENVIRONMENT": "cloud",
                "USE_LOCAL_DYNAMODB": "false",
                "AWS_REGION": "ap-south-2",
            },
        ):
            with self.subTest(settings=settings), patch.dict(os.environ, settings):
                with self.assertRaises(RuntimeError):
                    self.connect()
        configure_cloud()
        os.environ["SNS_TOPIC_ARN"] = TOPIC
        for field in ("FLASK_DEBUG", "USE_LOCAL_DYNAMODB"):
            with self.subTest(field=field), patch.dict(os.environ, {field: "true"}):
                with self.assertRaises(RuntimeError):
                    self.connect()
        self.session.assert_not_called()

    def test_check_disallows_non_reads(self):
        for operation in ("Query", "DescribeTable", "GetItem", "Scan"):
            only_reads(SimpleNamespace(name=operation))
        for operation in ("PutItem", "CreateTable", "TransactWriteItems", "DeleteItem"):
            with self.assertRaises(RuntimeError):
                only_reads(SimpleNamespace(name=operation))

    def test_orders_requires_all_projection(self):
        index = {
            "IndexName": "UserOrdersIndex",
            "IndexStatus": "ACTIVE",
            "Projection": {"ProjectionType": "ALL"},
            "KeySchema": [
                {"AttributeName": "user_id", "KeyType": "HASH"},
                {"AttributeName": "created_at", "KeyType": "RANGE"},
            ],
        }
        info = {
            "TableStatus": "ACTIVE",
            "KeySchema": [{"AttributeName": "order_id", "KeyType": "HASH"}],
            "AttributeDefinitions": [
                {"AttributeName": key, "AttributeType": "S"}
                for key in ("order_id", "user_id", "created_at")
            ],
            "GlobalSecondaryIndexes": [index],
        }
        validate_table("Orders", info)
        index["Projection"]["ProjectionType"] = "KEYS_ONLY"
        with self.assertRaisesRegex(RuntimeError, "UserOrdersIndex"):
            validate_table("Orders", info)
