"""Read-only schema checks shared by local setup and the cloud diagnostic."""

TABLE_KEYS = {"Users": "user_id", "FoodItems": "food_id", "Orders": "order_id"}


def validate_table(name, info):
    key = TABLE_KEYS[name]
    types = {
        field["AttributeName"]: field["AttributeType"]
        for field in info["AttributeDefinitions"]
    }
    if (
        info["TableStatus"] != "ACTIVE"
        or info["KeySchema"] != [{"AttributeName": key, "KeyType": "HASH"}]
        or types.get(key) != "S"
    ):
        raise RuntimeError(f"{name} must be ACTIVE with the String partition key {key}")
    if name == "Orders":
        expected = [
            {"AttributeName": "user_id", "KeyType": "HASH"},
            {"AttributeName": "created_at", "KeyType": "RANGE"},
        ]
        if not any(
            index["IndexName"] == "UserOrdersIndex"
            and index["IndexStatus"] == "ACTIVE"
            and index["KeySchema"] == expected
            and index["Projection"]["ProjectionType"] == "ALL"
            and types.get("user_id") == types.get("created_at") == "S"
            for index in info.get("GlobalSecondaryIndexes", [])
        ):
            raise RuntimeError(
                "UserOrdersIndex missing, incompatible or still building"
            )
