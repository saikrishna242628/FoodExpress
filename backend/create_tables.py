from services.dynamodb_service import cloud, get_dynamodb
from services.schema import TABLE_KEYS, validate_table

if cloud:
    raise RuntimeError("Database setup is disabled in laptop cloud mode")

dynamodb = get_dynamodb()


def create_table(table_name, primary_key):

    table = dynamodb.create_table(
        TableName=table_name,
        KeySchema=[{"AttributeName": primary_key, "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": primary_key, "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )

    table.wait_until_exists()

    print(f"{table_name} created successfully!")


def create_orders_table():

    table = dynamodb.create_table(
        TableName="Orders",
        KeySchema=[{"AttributeName": "order_id", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "order_id", "AttributeType": "S"},
            {"AttributeName": "user_id", "AttributeType": "S"},
            {"AttributeName": "created_at", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "UserOrdersIndex",
                "KeySchema": [
                    {"AttributeName": "user_id", "KeyType": "HASH"},
                    {"AttributeName": "created_at", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    table.wait_until_exists()

    print("Orders created successfully!")


def verify_schema():
    for name in TABLE_KEYS:
        info = dynamodb.meta.client.describe_table(TableName=name)["Table"]
        validate_table(name, info)


if __name__ == "__main__":

    existing_tables = {table.name for table in dynamodb.tables.all()}

    print("Connected to DynamoDB")

    for name, key in [("FoodItems", "food_id"), ("Users", "user_id")]:
        if name not in existing_tables:
            create_table(name, key)
        else:
            print(f"{name} already exists.")

    if "Orders" not in existing_tables:
        create_orders_table()
    else:
        print("Orders already exists.")

    verify_schema()
    print("\nVerified table keys and active UserOrdersIndex")
    print("\nAvailable database tables:")

    for table in dynamodb.tables.all():
        print("-", table.name)
