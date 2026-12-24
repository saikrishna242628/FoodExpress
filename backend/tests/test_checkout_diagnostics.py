"""Offline Flask tests. All DynamoDB operations use in-memory mocks."""

from decimal import Decimal
import os
import secrets
import unittest
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError, ParamValidationError

from app import create_app
from services import dynamodb_service as db, events


class CheckoutFixture(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.testing = True
        self.client = self.app.test_client()
        self.nonce = secrets.token_hex(16)
        self.private = "private-" + secrets.token_hex(10)
        with self.client.session_transaction() as session:
            session.update(user_id="test", session_id=self.nonce, csrf_token=self.nonce)
        self.db = MagicMock()
        self.enterContext(
            patch("services.dynamodb_service.get_dynamodb", return_value=self.db)
        )
        self.enterContext(patch("routes.shop.get_dynamodb", return_value=self.db))
        self.enterContext(
            patch("routes.session_routes.get_dynamodb", return_value=self.db)
        )
        self.enterContext(patch.dict(os.environ, AWS_PROFILE="foodexpress-dev"))
        self.enterContext(
            patch.multiple(
                db,
                cloud=True,
                production=False,
                sns=True,
                topic="arn:aws:sns:ap-south-2:000000000000:NewOrders",
                status_topic="",
                region="ap-south-2",
            )
        )
        self.aws = self.enterContext(patch("boto3.Session"))
        self.aws.return_value.get_credentials.return_value.method = "iam-role"
        self.sns = self.aws.return_value.client.return_value
        self.tables = {key: MagicMock() for key in ("Users", "Orders", "FoodItems")}
        self.db.Table.side_effect = self.tables.__getitem__
        self.tables["Users"].get_item.return_value = {
            "Item": {
                "user_id": "test",
                "session_id": self.nonce,
                "cart_version": "test-version",
                "cart": {"dish": 1},
                "address": {
                    "house_number": "10",
                    "street": self.private,
                    "city": "Test",
                    "state": "Test",
                    "pincode": "500001",
                },
            }
        }
        self.tables["Orders"].get_item.return_value = {}
        self.tables["FoodItems"].get_item.return_value = {
            "Item": {
                "food_id": "dish",
                "name": "Test",
                "price": 100,
                "availability": True,
            }
        }
        self.transaction = self.db.meta.client.transact_write_items

    def place(self):
        return self.client.post(
            "/api/orders",
            json={"payment_method": "COD"},
            headers={"X-CSRF-Token": self.nonce, "Idempotency-Key": "test-version"},
        )

    def error(self, code, message, operation="TransactWriteItems", **more):
        return ClientError(
            {
                "Error": {"Code": code, "Message": message + "\n" + self.private},
                "ResponseMetadata": {
                    "RequestId": "TEST-REQUEST-001",
                    "HTTPStatusCode": 400,
                },
                **more,
            },
            operation,
        )


class CheckoutDiagnostics(CheckoutFixture):
    def checkout(self, expected_status=503):
        with self.assertLogs(self.app.logger, level="ERROR") as logs:
            result = self.place()
        self.assertEqual(result.status_code, expected_status)
        self.aws.assert_not_called()
        if expected_status == 503:
            self.assertEqual(result.json["message"], "Database unavailable")
        self.assertEqual(len(logs.output), 1)
        line = logs.output[0]
        for secret in (self.private, self.nonce, "arn:aws:", "000000000000"):
            self.assertNotIn(secret, line + result.text)
        self.assertNotIn("TEST-REQUEST", result.text)
        return line

    def test_denial_reports_action_and_table_but_no_arn(self):
        self.transaction.side_effect = self.error(
            "AccessDeniedException",
            "User: arn:aws:iam::000000000000:user/"
            + self.private
            + " is not authorized to perform: dynamodb:ConditionCheckItem on resource: "
            "arn:aws:dynamodb:ap-south-2:000000000000:table/FoodItems "
            "because no identity-based policy allows the action",
        )
        line = self.checkout()
        for part in (
            "step=TransactWriteItems",
            "aws_code=AccessDeniedException",
            "action=dynamodb:ConditionCheckItem",
            "table=FoodItems",
            "request_id=TEST-REQUEST-001",
            "no identity-based policy allows",
        ):
            self.assertIn(part, line)

    def test_failed_reads_identify_stage_and_do_not_transact(self):
        for name, table in self.tables.items():
            with self.subTest(name=name):
                table.get_item.side_effect = self.error(
                    "AccessDeniedException", "", "GetItem"
                )
                self.assertIn("step=" + name + ".GetItem", self.checkout())
                table.get_item.side_effect = None
        self.transaction.assert_not_called()

    def test_validation_error(self):
        self.transaction.side_effect = self.error(
            "ValidationException", "Invalid ConditionExpression: reserved keyword"
        )
        line = self.checkout()
        self.assertIn("aws_code=ValidationException", line)
        self.assertIn("reserved keyword", line)

    def test_sdk_validation_does_not_leak_parameter_values(self):
        self.transaction.side_effect = ParamValidationError(report=self.private)
        self.assertIn("sdk_error=ParamValidationError", self.checkout())

    def test_condition_cancellation_still_returns_conflict(self):
        self.transaction.side_effect = self.error(
            "TransactionCanceledException",
            "",
            CancellationReasons=[
                {"Code": "None"},
                {"Code": "None"},
                {"Code": "ConditionalCheckFailed", "Item": {"street": self.private}},
            ],
        )
        self.assertIn(
            "FoodItems.ConditionCheck:ConditionalCheckFailed", self.checkout(409)
        )

    def test_success_keeps_all_conditions(self):
        with self.assertNoLogs(self.app.logger, level="ERROR"):
            response = self.place()
        self.assertEqual(response.status_code, 201)
        actions = self.transaction.call_args.kwargs["TransactItems"]
        self.assertEqual(
            [next(iter(a)) for a in actions], ["Put", "Update", "ConditionCheck"]
        )
        self.assertTrue(
            all(next(iter(a.values()))["ConditionExpression"] for a in actions)
        )


class OrderNotifications(CheckoutFixture):
    def test_committed_order_sends_one_private_field_free_email_in_ist(self):
        user = self.tables["Users"].get_item.return_value["Item"]
        user.update(cart={"dish": Decimal("2"), "side": 1}, phone=self.private)
        self.tables["FoodItems"].get_item.side_effect = [
            {
                "Item": dict(
                    food_id="dish",
                    name="Paneer",
                    price=Decimal("105.25"),
                    availability=True,
                )
            },
            {"Item": dict(food_id="side", name="Rice", price=40, availability=True)},
        ]
        self.transaction.side_effect = lambda **kw: self.sns.publish.assert_not_called()
        with patch(
            "routes.shop.now", return_value="2026-12-23T20:15:00+00:00"
        ), self.assertLogs(events.logger, level="INFO") as logs:
            result = self.place()
        self.assertEqual(result.status_code, 201)
        self.assertIn("sns_publish_accepted event=new_order", logs.output[0])
        self.assertNotIn(self.private, str(logs.output))
        self.aws.assert_called_once_with(profile_name="foodexpress-dev")
        client = self.aws.return_value.client
        self.assertEqual(client.call_args.args, ("sns",))
        options = client.call_args.kwargs
        self.assertEqual(options["region_name"], "ap-south-2")
        self.assertTrue(options["config"].ignore_configured_endpoint_urls)
        self.assertEqual(options["config"].retries["total_max_attempts"], 1)
        order = self.transaction.call_args.kwargs["TransactItems"][0]["Put"]["Item"]
        self.sns.publish.assert_called_once_with(
            TopicArn=db.topic,
            Subject="FoodExpress - New Order Received",
            Message=f"Order ID: {order['order_id']}\n"
            "Order time: 24 Dec 2026, 01:45:00 AM IST\n\n"
            "Ordered items\n- Paneer x 2\n- Rice x 1\n\n"
            "Subtotal: INR 250.50\nDelivery charges: INR 30.00\n"
            "Total: INR 280.50\nPayment method: COD\nOrder status: Pending",
        )
        self.tables["Orders"].get_item.return_value = {"Item": order}
        self.assertEqual(self.place().status_code, 200)
        self.transaction.assert_called_once()
        self.sns.publish.assert_called_once()

    def test_publish_denial_is_sanitized_and_replay_does_not_retry(self):
        self.sns.publish.side_effect = self.error(
            "AuthorizationError", "Denied", "Publish"
        )
        with self.assertLogs(events.logger, level="WARNING") as logs:
            result = self.place()
        self.assertEqual(result.status_code, 201)
        self.assertEqual(
            logs.records[0].getMessage(), "sns_publish_failed error=AuthorizationError"
        )
        self.assertNotIn(self.private, str(logs.output))
        self.assertNotIn("AuthorizationError", result.text)
        order = self.transaction.call_args.kwargs["TransactItems"][0]["Put"]["Item"]
        self.tables["Orders"].get_item.return_value = {"Item": order}
        self.assertEqual(self.place().status_code, 200)
        self.sns.publish.assert_called_once()

    def test_client_initialization_error_keeps_success(self):
        self.aws.side_effect = RuntimeError(self.private)
        with self.assertLogs(events.logger, level="WARNING") as logs:
            self.assertEqual(self.place().status_code, 201)
        self.assertEqual(
            logs.records[0].getMessage(), "sns_publish_failed error=RuntimeError"
        )
        self.sns.publish.assert_not_called()

    def test_local_and_disabled_modes_skip_sns(self):
        for cloud, enabled in ((False, False), (False, True), (True, False)):
            with self.subTest(cloud=cloud, sns=enabled), patch.multiple(
                db, cloud=cloud, sns=enabled
            ):
                self.assertEqual(self.place().status_code, 201)
        self.aws.assert_not_called()

    def test_ec2_uses_default_credentials(self):
        with patch.multiple(db, production=True, cloud=False):
            self.assertEqual(self.place().status_code, 201)
        self.aws.assert_called_once_with()
        self.sns.publish.assert_called_once()

    def test_status_updates_and_cancellations_do_not_resend(self):
        for status in (
            "Confirmed",
            "Preparing",
            "Out for Delivery",
            "Delivered",
            "Cancelled",
        ):
            events.notify({"order_id": "example", "order_status": status})
        self.aws.assert_not_called()

    def test_invalid_cart_does_not_publish(self):
        self.tables["Users"].get_item.return_value["Item"]["cart"] = {}
        self.assertEqual(self.place().status_code, 409)
        self.transaction.assert_not_called()
        self.aws.assert_not_called()
