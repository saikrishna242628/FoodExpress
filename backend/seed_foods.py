from services.dynamodb_service import cloud, get_dynamodb
from datetime import datetime, timezone
from decimal import Decimal
from botocore.exceptions import ClientError

if cloud:
    raise RuntimeError("Database setup is disabled in laptop cloud mode")

dynamodb = get_dynamodb()
table = dynamodb.Table("FoodItems")


foods = [
    (
        "FOOD001",
        "Hyderabadi Chicken Biryani",
        249,
        "Biryani",
        False,
        "4.8",
        "chicken-biryani.jpg",
    ),
    ("FOOD002", "Mutton Biryani", 349, "Biryani", False, "4.9", "mutton-biryani.jpg"),
    ("FOOD003", "Paneer Biryani", 199, "Biryani", True, "4.5", "paneer-biryani.jpg"),
    ("FOOD004", "Masala Dosa", 79, "Breakfast", True, "4.7", "masala-dosa.jpg"),
    ("FOOD005", "Idli Sambar", 59, "Breakfast", True, "4.6", "idli.jpg"),
    ("FOOD006", "Poori Masala", 89, "Breakfast", True, "4.4", "poori.jpg"),
    ("FOOD007", "Butter Chicken", 279, "Curries", False, "4.8", "butter-chicken.jpg"),
    (
        "FOOD008",
        "Paneer Butter Masala",
        219,
        "Curries",
        True,
        "4.7",
        "paneer-masala.jpg",
    ),
    ("FOOD009", "Chicken Fried Rice", 179, "Chinese", False, "4.5", "chicken-rice.jpg"),
    ("FOOD010", "Veg Noodles", 149, "Chinese", True, "4.3", "veg-noodles.jpg"),
    ("FOOD011", "Chicken 65", 199, "Starters", False, "4.8", "chicken-65.jpg"),
    ("FOOD012", "Gobi Manchurian", 139, "Starters", True, "4.5", "gobi.jpg"),
    ("FOOD013", "Margherita Pizza", 229, "Pizza", True, "4.6", "pizza.jpg"),
    ("FOOD014", "Chicken Burger", 159, "Burgers", False, "4.7", "burger.jpg"),
    ("FOOD015", "Gulab Jamun", 69, "Desserts", True, "4.8", "gulab-jamun.jpg"),
    ("FOOD016", "Rasmalai", 99, "Desserts", True, "4.9", "rasmalai.jpg"),
    ("FOOD017", "Mango Lassi", 89, "Beverages", True, "4.7", "mango-lassi.jpg"),
    ("FOOD018", "Fresh Lime Soda", 59, "Beverages", True, "4.4", "lime-soda.jpg"),
    ("FOOD019", "Andhra Meals", 149, "Meals", True, "4.8", "andhra-meals.jpg"),
    ("FOOD020", "Chicken Meals", 229, "Meals", False, "4.7", "chicken-meals.jpg"),
]


from pathlib import Path

lines = (
    Path(__file__).with_name("catalogue.txt").read_text(encoding="utf8").splitlines()
)
for i, line in enumerate(lines[20:], 21):
    name, category, price, description = line.split("|")
    foods.append(
        (
            f"FOOD{i:03}",
            name,
            int(price),
            category,
            not any(word in name for word in ("Chicken", "Mutton")),
            str(Decimal(41 + i % 8) / 10),
            "food-placeholder.svg",
        )
    )


def seed_foods():

    inserted = 0
    skipped = 0

    for index, food in enumerate(foods):

        food_id, name, price, category, veg, rating, image = food

        item = {
            "food_id": food_id,
            "name": name,
            "description": lines[index].split("|")[-1],
            "featured": index in (0, 3, 6, 18, 20, 23, 24, 40),
            "price": price,
            "category": category,
            "is_vegetarian": veg,
            "rating": Decimal(rating),
            "image_url": f"assets/images/{image}",
            "availability": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            table.put_item(
                Item=item, ConditionExpression="attribute_not_exists(food_id)"
            )

            print(f"Inserted: {name}")
            inserted += 1

        except ClientError as error:

            if error.response["Error"]["Code"] == ("ConditionalCheckFailedException"):
                print(f"Already exists: {name}")
                skipped += 1
                if index < 20:
                    try:
                        table.update_item(
                            Key={"food_id": food_id},
                            UpdateExpression="SET description=:new, featured=if_not_exists(featured,:flag)",
                            ConditionExpression="description=:old AND #n=:name",
                            ExpressionAttributeNames={"#n": "name"},
                            ExpressionAttributeValues={
                                ":new": item["description"],
                                ":flag": item["featured"],
                                ":old": f"{name} from our {category} menu.",
                                ":name": name,
                            },
                        )
                    except ClientError as exc:
                        if (
                            exc.response["Error"]["Code"]
                            != "ConditionalCheckFailedException"
                        ):
                            raise
            else:
                raise

    print("\nDatabase seeding completed!")
    print(f"Inserted: {inserted}")
    print(f"Skipped: {skipped}")


if __name__ == "__main__":
    seed_foods()
