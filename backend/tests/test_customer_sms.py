"""Offline Flask/SQLite integration. No real DynamoDB tables or SNS requests."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from botocore.exceptions import ReadTimeoutError

from services import dynamodb_service as db, events, sms, sms_store
from test_checkout_diagnostics import CheckoutFixture

NUMBER = "+919000000001"
OTHER = "+919000000002"


class CustomerSMS(CheckoutFixture):
    def setUp(self):
        super().setUp()
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ))
        for key in list(os.environ):
            if key.startswith("SMS_"):
                del os.environ[key]
        os.environ.update(
            SECRET_KEY=secrets.token_hex(32),
            SMS_ENABLED="true",
            SMS_STORE=str(Path(directory) / "state.sqlite3"),
            SMS_SANDBOX_MODE="true",
            SMS_TEST_PHONE=NUMBER,
        )
        self.enterContext(patch.object(db, "local", "false"))
        self.customer = self.tables["Users"].get_item.return_value["Item"]
        self.customer.update(phone=NUMBER[3:], role="customer")
        sms_store.verify("test", NUMBER)
        self.sns.get_sms_sandbox_account_status.return_value = {"IsInSandbox": True}
        self.sns.check_if_phone_number_is_opted_out.return_value = {"isOptedOut": False}
        self.sns.publish.return_value = {"MessageId": "mock-only"}
        self.headers = {"X-CSRF-Token": self.nonce, "Idempotency-Key": "test-version"}

    def post_order(self, **overrides):
        data = dict(payment_method="COD", sms_consent=True)
        data.update(overrides)
        return self.client.post("/api/orders", headers=self.headers, json=data)

    def place_with_sms(self):
        result = self.post_order()
        self.assertEqual(result.status_code, 201)
        self.order = result.json["data"]
        self.path = "/api/orders/" + self.order["order_id"]
        self.tables["Orders"].get_item.return_value = {"Item": self.order}

    def publishes(self, key):
        return [
            call.kwargs
            for call in self.sns.publish.call_args_list
            if key in call.kwargs
        ]

    def test_direct_sms_after_commit_email_unchanged_no_redirect(self):
        self.assertTrue(self.client.get("/api/cart").json["data"]["sms_available"])
        self.transaction.side_effect = lambda **kw: self.sns.publish.assert_not_called()
        with self.assertLogs(sms.log, level="INFO") as logs:
            result = self.post_order(
                phone=OTHER, PhoneNumber=OTHER, message=self.private
            )
        self.assertEqual(result.status_code, 201)
        order = self.transaction.call_args.kwargs["TransactItems"][0]["Put"]["Item"]
        self.assertNotIn("sms_consent", order)
        self.assertNotIn("phone", order)
        self.assertEqual(
            self.publishes("TopicArn"),
            [
                dict(
                    TopicArn=db.topic,
                    Subject="FoodExpress - New Order Received",
                    Message=events.order_message(order),
                )
            ],
        )
        self.assertEqual(
            self.publishes("PhoneNumber"),
            [
                dict(
                    PhoneNumber=NUMBER,
                    Message=f"FoodExpress: Order #{order['order_id']} placed. Total Rs.130.00. Payment: COD.",
                    MessageAttributes={
                        "AWS.SNS.SMS.SMSType": {
                            "DataType": "String",
                            "StringValue": "Transactional",
                        }
                    },
                )
            ],
        )
        self.assertIn("sms_publish_accepted event=PLACED", str(logs.output))
        self.assertNotIn(NUMBER, str(logs.output))
        self.assertNotIn(self.private, str(self.sns.publish.call_args_list))
        self.assertNotIn(NUMBER.encode(), sms_store.path().read_bytes())
        self.sns.check_if_phone_number_is_opted_out.assert_called_once_with(
            phoneNumber=NUMBER
        )
        self.assertEqual(self.aws.call_args.kwargs, {"profile_name": "foodexpress-dev"})
        config = self.aws.return_value.client.call_args.kwargs
        self.assertEqual(config["region_name"], "ap-south-2")
        self.assertEqual(config["config"].retries["total_max_attempts"], 1)

    def test_phone_validation(self):
        self.assertEqual(sms.normalize(NUMBER), NUMBER)
        self.assertEqual(sms.normalize(NUMBER[3:]), NUMBER)
        for bad in (
            None,
            {},
            9000000001,
            "+910000000000",
            "+1" + NUMBER[3:],
            NUMBER + "\n",
            "0919000000001",
            NUMBER + "0",
            "+91+919000000001",
            "90000 00001",
            "\u096f000000001",
        ):
            self.assertIsNone(sms.normalize(bad))

    def test_no_consent_or_non_boolean(self):
        self.assertEqual(self.place().status_code, 201)
        for value in (False, 1, "true", None, {"on": True}):
            self.assertEqual(self.post_order(sms_consent=value).status_code, 201)
        self.assertEqual(len(self.publishes("TopicArn")), 6)
        self.sns.check_if_phone_number_is_opted_out.assert_not_called()
        self.assertFalse(self.publishes("PhoneNumber"))

    def test_disabled_local_and_bad_settings_are_fail_closed(self):
        del os.environ["SMS_ENABLED"]
        self.assertFalse(sms.available(self.customer))
        self.assertEqual(self.post_order().status_code, 201)
        os.environ["SMS_ENABLED"] = "true"
        for settings in (
            dict(SMS_ENABLED="false"),
            dict(SMS_TYPE="Promotional"),
            dict(SMS_REGION=""),
            dict(SMS_SANDBOX_MODE="invalid"),
            dict(SMS_TEST_PHONE=OTHER),
            dict(SMS_TEST_PHONE=""),
            dict(SMS_SANDBOX_MODE="false"),
        ):
            with self.subTest(settings=list(settings)), patch.dict(
                os.environ, settings
            ):
                self.assertFalse(sms.available(self.customer))
                self.assertEqual(self.post_order().status_code, 201)
        with patch.multiple(db, local="true", cloud=False, production=False, sns=False):
            self.assertEqual(self.post_order().status_code, 201)
        self.assertFalse(self.publishes("PhoneNumber"))
        self.assertEqual(len(self.publishes("TopicArn")), 8)

    def test_invalid_changed_or_another_customers_phone_is_skipped(self):
        for phone in ("invalid", OTHER):
            with patch.dict(self.customer, phone=phone):
                self.assertEqual(self.post_order(phone=NUMBER).status_code, 201)
        sms_store.verify("different-owner", NUMBER)
        self.assertFalse(sms.available(self.customer))
        self.assertEqual(self.post_order().status_code, 201)
        self.assertFalse(self.publishes("PhoneNumber"))

    def test_changed_number_and_expired_or_replaced_grant(self):
        self.place_with_sms()
        with patch.dict(self.customer, phone=OTHER), patch.dict(
            os.environ, SMS_TEST_PHONE=OTHER
        ):
            sms.notify(dict(self.order, order_status="Confirmed"))
        with patch("services.sms_store.time.time", return_value=4102444800):
            self.assertFalse(sms.subscribed(self.order))
        sms_store.revoke("test")
        sms_store.verify("test", NUMBER)
        sms.notify(dict(self.order, order_status="Confirmed"))
        self.assertEqual(len(self.publishes("PhoneNumber")), 1)

    def test_duplicate_replay_and_concurrent_claims(self):
        self.place_with_sms()
        self.assertEqual(self.post_order().status_code, 200)
        sms.notify(self.order)
        self.transaction.assert_called_once()
        self.assertEqual(len(self.publishes("PhoneNumber")), 1)
        self.assertEqual(len(self.publishes("TopicArn")), 1)

        def claim(_):
            return sms_store.claim(self.order["order_id"], "test", NUMBER, "CONFIRMED")

        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(sum(workers.map(claim, range(8))), 1)

    def test_failed_transaction_and_rejected_status_never_send(self):
        self.transaction.side_effect = self.error("TransactionCanceledException", "")
        with self.assertLogs(self.app.logger, level="ERROR"):
            self.assertIn(self.post_order().status_code, (409, 503))
        self.sns.publish.assert_not_called()
        self.transaction.side_effect = None
        self.place_with_sms()
        self.sns.publish.reset_mock()
        self.tables["Orders"].update_item.side_effect = self.error(
            "ConditionalCheckFailedException", "", "UpdateItem"
        )
        self.assertEqual(
            self.client.post(self.path + "/cancel", headers=self.headers).status_code,
            409,
        )
        self.sns.publish.assert_not_called()

    def test_admin_lifecycle_uses_owner_and_skips_preparing(self):
        self.place_with_sms()
        admin = dict(user_id="admin", role="admin", session_id=self.nonce, phone=OTHER)
        with self.client.session_transaction() as session:
            session["user_id"] = "admin"
        self.tables["Users"].get_item.side_effect = lambda Key, **kw: {
            "Item": admin if Key["user_id"] == "admin" else self.customer
        }
        for status in ("Confirmed", "Preparing", "Out for Delivery", "Delivered"):
            new_order = dict(self.order, order_status=status)
            self.tables["Orders"].update_item.return_value = {"Attributes": new_order}
            result = self.client.put(
                self.path + "/status", json={"status": status}, headers=self.headers
            )
            self.assertEqual(result.status_code, 200)
            self.order = new_order
            self.tables["Orders"].get_item.return_value = {"Item": new_order}
        messages = self.publishes("PhoneNumber")
        self.assertEqual(len(messages), 4)
        for item, text in zip(
            messages, ("placed", "confirmed", "out for delivery", "delivered")
        ):
            self.assertEqual(item["PhoneNumber"], NUMBER)
            self.assertIn(text, item["Message"])
            self.assertIn(self.order["order_id"], item["Message"])
        self.assertEqual(len(self.publishes("TopicArn")), 1)
        self.assertEqual(
            self.client.delete(self.path + "/sms", headers=self.headers).status_code,
            404,
        )

    def test_customer_cancellation_once(self):
        self.place_with_sms()
        cancelled = dict(self.order, order_status="Cancelled")
        self.tables["Orders"].update_item.return_value = {"Attributes": cancelled}
        self.assertEqual(
            self.client.post(self.path + "/cancel", headers=self.headers).status_code,
            200,
        )
        sms.notify(cancelled)
        self.assertEqual(len(self.publishes("PhoneNumber")), 2)
        self.assertIn("cancelled", self.publishes("PhoneNumber")[-1]["Message"])
        self.assertEqual(len(self.publishes("TopicArn")), 1)

    def test_withdrawal_works_while_paused_and_cannot_be_undone_by_replay(self):
        self.place_with_sms()
        self.assertTrue(self.client.get(self.path).json["data"]["sms_updates"])
        self.assertEqual(self.client.delete(self.path + "/sms").status_code, 403)
        with patch.dict(os.environ, SMS_ENABLED="false"):
            self.assertEqual(
                self.client.delete(
                    self.path + "/sms", headers=self.headers
                ).status_code,
                200,
            )
        self.assertFalse(sms.enroll(self.order, self.customer, True))
        self.assertFalse(sms.subscribed(self.order))
        sms.notify(dict(self.order, order_status="Confirmed"))
        self.assertEqual(len(self.publishes("PhoneNumber")), 1)

    def test_provider_opt_out_stops_future_events(self):
        self.sns.check_if_phone_number_is_opted_out.return_value = {"isOptedOut": True}
        self.place_with_sms()
        self.assertFalse(sms.subscribed(self.order))
        sms.notify(dict(self.order, order_status="Delivered"))
        self.assertFalse(self.publishes("PhoneNumber"))
        self.assertEqual(len(self.publishes("TopicArn")), 1)

    def test_sms_authorization_failure_does_not_affect_email_or_checkout(self):
        self.sns.check_if_phone_number_is_opted_out.side_effect = self.error(
            "AuthorizationError", NUMBER, "CheckIfPhoneNumberIsOptedOut"
        )
        with self.assertLogs(sms.log, level="WARNING") as logs:
            self.place_with_sms()
        self.assertIn("sms_failed error=AuthorizationError", str(logs.output))
        self.assertNotIn(NUMBER, str(logs.output))
        self.assertNotIn(self.private, str(logs.output))
        self.assertEqual(len(self.publishes("TopicArn")), 1)
        self.assertFalse(self.publishes("PhoneNumber"))

    def test_timeout_after_publish_is_not_retried(self):
        self.sns.publish.side_effect = [
            {"MessageId": "email"},
            ReadTimeoutError(endpoint_url=NUMBER),
        ]
        with self.assertLogs(sms.log, level="WARNING") as logs:
            self.place_with_sms()
            sms.notify(self.order)
        self.assertNotIn(NUMBER, str(logs.output))
        self.assertEqual(len(self.publishes("PhoneNumber")), 1)
        self.assertEqual(len(self.publishes("TopicArn")), 1)

    def test_email_failure_does_not_block_sms(self):
        self.sns.publish.side_effect = [
            self.error("AuthorizationError", self.private, "Publish"),
            {"MessageId": "sms"},
        ]
        with self.assertLogs(events.logger, level="WARNING"), self.assertLogs(
            sms.log, level="INFO"
        ) as logs:
            self.place_with_sms()
        self.assertIn("sms_publish_accepted", str(logs.output))
        self.assertEqual(len(self.publishes("PhoneNumber")), 1)

    def test_both_notifications_fail_checkout_succeeds(self):
        self.sns.publish.side_effect = self.error("InvalidParameter", NUMBER, "Publish")
        with self.assertLogs(events.logger, level="WARNING"), self.assertLogs(
            sms.log, level="WARNING"
        ) as logs:
            self.place_with_sms()
        self.assertEqual(self.sns.publish.call_count, 2)
        self.assertNotIn(NUMBER, str(logs.output))
        self.assertNotIn(self.private, str(logs.output))

    def test_store_failure_keeps_email_and_order(self):
        with patch.object(
            sms_store, "enroll", side_effect=OSError(self.private)
        ), self.assertLogs(sms.log, level="WARNING"):
            self.place_with_sms()
        self.assertEqual(len(self.publishes("TopicArn")), 1)
        self.assertFalse(self.publishes("PhoneNumber"))

    def test_production_requires_aws_approval_and_uses_role(self):
        os.environ.update(
            SMS_SANDBOX_MODE="false", SMS_PRODUCTION_APPROVED="true", SMS_TEST_PHONE=""
        )
        self.sns.get_sms_sandbox_account_status.return_value = {"IsInSandbox": True}
        with patch.multiple(db, production=True, cloud=False):
            self.place_with_sms()
            self.assertFalse(self.publishes("PhoneNumber"))
            self.sns.get_sms_sandbox_account_status.return_value = {
                "IsInSandbox": False
            }
            sms.notify(dict(self.order, order_status="Confirmed"))
            self.assertEqual(len(self.publishes("PhoneNumber")), 1)
            self.assertEqual(self.aws.call_args.kwargs, {})

    def test_recipient_and_global_limits(self):
        for i in range(9):
            oid = str(i)
            self.assertTrue(sms_store.enroll(oid, "test", NUMBER))
            self.assertEqual(sms_store.claim(oid, "test", NUMBER, "PLACED"), i < 8)
        with patch("services.sms_store.time.time", return_value=time.time() + 3601):
            self.assertTrue(sms_store.claim("8", "test", NUMBER, "PLACED"))
        with sms_store.connection() as store:
            store.executemany(
                "INSERT INTO attempts VALUES (?, 'PLACED','a','b',?)",
                [(str(i), int(time.time())) for i in range(10, 70)],
            )
        sms_store.enroll("new", "test", NUMBER)
        self.assertFalse(sms_store.claim("new", "test", NUMBER, "PLACED"))

    def test_approved_templates_and_india_attributes(self):
        os.environ.update(
            SMS_INDIA_ROUTE="dlt",
            SMS_SENDER_ID="FOODEX",
            SMS_ENTITY_ID="1234567890",
            SMS_TEMPLATE_ID_PLACED="12345",
            SMS_TEMPLATE_PLACED="Order {order_ref} Rs.{total} {payment} placed.",
        )
        self.place_with_sms()
        message = self.publishes("PhoneNumber")[0]
        attrs = message["MessageAttributes"]
        self.assertEqual(
            message["Message"],
            f"Order {self.order['order_id'][:8]} Rs.130.00 COD placed.",
        )
        self.assertEqual(attrs["AWS.MM.SMS.EntityId"]["StringValue"], "1234567890")
        self.assertEqual(attrs["AWS.MM.SMS.TemplateId"]["StringValue"], "12345")
        self.assertEqual(attrs["AWS.SNS.SMS.SenderID"]["StringValue"], "FOODEX")
        with self.assertRaises(ValueError):
            sms.content(dict(self.order, order_status="Confirmed"))
        for template in (
            "{phone}",
            "{order_id.__class__}",
            "{order_id} {payment} {total}" + "a" * 160,
        ):
            with patch.dict(
                os.environ, SMS_TEMPLATE_PLACED=template
            ), self.assertRaises(ValueError):
                sms.content(self.order)

    def test_sandbox_refuses_production_account(self):
        self.sns.get_sms_sandbox_account_status.return_value = {"IsInSandbox": False}
        with self.assertLogs(sms.log, level="WARNING") as logs:
            self.place_with_sms()
        self.assertIn("account_mode_mismatch", str(logs.output))
        self.sns.check_if_phone_number_is_opted_out.assert_not_called()
        self.assertFalse(self.publishes("PhoneNumber"))

    def test_unknown_outcome_never_reports_delivery(self):
        self.sns.publish.return_value = {}
        with self.assertLogs(sms.log, level="INFO") as logs:
            self.place_with_sms()
        self.assertIn("sms_publish_unconfirmed", str(logs.output))
        self.assertNotIn("sms_publish_accepted", str(logs.output))
        self.assertNotIn("delivered", str(logs.output))

    def test_sns_api_shapes_with_offline_botocore(self):
        from botocore import UNSIGNED
        from botocore.config import Config
        from botocore.session import Session
        from botocore.stub import Stubber

        self.place_with_sms()
        with patch.dict(
            os.environ,
            AWS_CONFIG_FILE=os.devnull,
            AWS_SHARED_CREDENTIALS_FILE=os.devnull,
            AWS_EC2_METADATA_DISABLED="true",
            clear=True,
        ):
            client = Session().create_client(
                "sns",
                region_name="ap-south-2",
                config=Config(signature_version=UNSIGNED),
            )
        self.addCleanup(client.close)
        expected = {
            "PhoneNumber": NUMBER,
            "Message": f"FoodExpress: Order #{self.order['order_id']} confirmed.",
            "MessageAttributes": {
                "AWS.SNS.SMS.SMSType": {
                    "StringValue": "Transactional",
                    "DataType": "String",
                }
            },
        }
        with Stubber(client) as stub:
            stub.add_response(
                "get_sms_sandbox_account_status", {"IsInSandbox": True}, {}
            )
            stub.add_response(
                "check_if_phone_number_is_opted_out",
                {"isOptedOut": False},
                {"phoneNumber": NUMBER},
            )
            stub.add_response("publish", {"MessageId": "mock-only"}, expected)
            self.aws.return_value.client.return_value = client
            with self.assertLogs(sms.log, level="INFO") as logs:
                sms.notify(dict(self.order, order_status="Confirmed"))
            self.assertIn("sms_publish_accepted event=CONFIRMED", str(logs.output))
            stub.assert_no_pending_responses()

    def test_verification_cli_requires_operator_attestation_and_supports_revocation(
        self,
    ):
        import manage_sms
        from services.auth_service import generate_user_id

        account = "new-owner@example.com"
        owner = generate_user_id(account)
        with patch.object(
            manage_sms,
            "getpass",
            side_effect=[account, NUMBER, account, NUMBER, account],
        ), patch("os.umask"), patch("builtins.print"), patch(
            "sys.argv", ["manage_sms.py", "verify"]
        ):
            with patch("builtins.input", return_value=""), self.assertRaises(
                SystemExit
            ):
                manage_sms.main()
            self.assertFalse(sms_store.eligible(owner, NUMBER))
            with patch("builtins.input", return_value="VERIFIED"):
                manage_sms.main()
            self.assertTrue(sms_store.eligible(owner, NUMBER))
            with patch("sys.argv", ["manage_sms.py", "revoke"]):
                manage_sms.main()
            self.assertFalse(sms_store.eligible(owner, NUMBER))
