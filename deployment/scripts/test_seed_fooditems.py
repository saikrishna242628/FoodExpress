"""Offline safety checks. No application imports, credentials or database access."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from botocore.exceptions import ClientError

import seed_fooditems as seed


class FoodSeedTests(unittest.TestCase):
    def setUp(self):
        self.items = json.loads(seed.SNAPSHOT.read_text(encoding="utf-8"))
        session = patch.object(seed.boto3, "Session")
        self.session = session.start()
        self.addCleanup(session.stop)
        self.client = self.session.return_value.client.return_value
        self.table = {
            "TableName": "FoodItems",
            "TableStatus": "ACTIVE",
            "KeySchema": [{"AttributeName": "food_id", "KeyType": "HASH"}],
            "AttributeDefinitions": [
                {"AttributeName": "food_id", "AttributeType": "S"}
            ],
        }
        self.client.describe_table.return_value = {"Table": self.table}
        self.output = io.StringIO()

    def invoke(self, *args):
        with redirect_stdout(self.output), redirect_stderr(self.output):
            return seed.main(args)

    def test_dry_run_never_connects(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.invoke("--dry-run"), 0)
        self.session.assert_not_called()

    def test_rejects_incomplete_corrupt_or_edited_snapshot_before_session(self):
        for change in (
            "missing",
            "duplicate",
            "negative",
            "type",
            "path",
            "timestamp",
            "changed",
        ):
            with self.subTest(change=change):
                items = json.loads(seed.SNAPSHOT.read_text(encoding="utf-8"))
                last = items[-1]
                if change == "missing":
                    items.pop()
                elif change == "duplicate":
                    last["food_id"] = items[0]["food_id"]
                elif change == "negative":
                    last["price"] = {"N": "-1"}
                elif change == "type":
                    last["availability"] = {"BOOL": 1}
                elif change == "path":
                    last["image_url"] = {"S": "../anything.jpg"}
                elif change == "timestamp":
                    last["created_at"] = {"S": "invalid"}
                else:
                    last["price"] = {"N": "52"}
                with patch.object(seed, "SNAPSHOT") as snapshot:
                    snapshot.read_text.return_value = json.dumps(items)
                    self.assertEqual(self.invoke("--upload"), 2)
                self.session.assert_not_called()

    def test_wrong_table_schema_stops_before_writes(self):
        self.table["KeySchema"].append(
            {"AttributeName": "created_at", "KeyType": "RANGE"}
        )
        self.assertEqual(self.invoke("--upload"), 2)
        self.client.put_item.assert_not_called()

    def test_individual_conditional_inserts_skip_duplicates(self):
        duplicate = ClientError(
            {"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem"
        )
        self.client.put_item.side_effect = [duplicate] + [{}] * 59
        self.assertEqual(self.invoke("--upload"), 0)
        self.session.assert_called_once_with(
            profile_name="foodexpress-dev", region_name="ap-south-2"
        )
        self.client.describe_table.assert_called_once_with(TableName="FoodItems")
        self.assertEqual(
            [c[0] for c in self.client.method_calls],
            ["describe_table"] + ["put_item"] * 60,
        )
        for call, item in zip(self.client.put_item.call_args_list, self.items):
            self.assertEqual(
                call.kwargs,
                dict(
                    TableName="FoodItems",
                    Item=item,
                    ConditionExpression="attribute_not_exists(food_id)",
                ),
            )
        self.assertIn("Inserted 59, skipped existing 1", self.output.getvalue())

    def test_other_errors_stop_and_do_not_leak_messages(self):
        self.client.put_item.side_effect = ClientError(
            {
                "Error": {
                    "Code": "AccessDeniedException",
                    "Message": "private diagnostic",
                }
            },
            "PutItem",
        )
        self.assertEqual(self.invoke("--upload"), 2)
        self.assertEqual(self.client.put_item.call_count, 1)
        self.assertNotIn("private diagnostic", self.output.getvalue())

    def test_verify_reads_all_keys_and_detects_missing_or_different_records(self):
        responses = [{"Item": item} for item in self.items]
        self.client.get_item.side_effect = responses
        self.assertEqual(self.invoke("--verify"), 0)
        for call, item in zip(self.client.get_item.call_args_list, self.items):
            self.assertEqual(
                call.kwargs,
                dict(
                    TableName="FoodItems",
                    Key={"food_id": item["food_id"]},
                    ConsistentRead=True,
                ),
            )
        self.assertEqual(self.client.get_item.call_count, 60)
        responses[0] = {}
        responses[1] = {"Item": dict(self.items[1], price={"N": "1"})}
        self.client.get_item.side_effect = responses
        self.assertEqual(self.invoke("--verify"), 1)
        self.assertIn("Matched 58, missing 1, different 1", self.output.getvalue())
        self.client.put_item.assert_not_called()


if __name__ == "__main__":
    unittest.main()
