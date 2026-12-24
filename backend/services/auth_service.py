import hashlib

from datetime import datetime, timezone
from werkzeug.security import generate_password_hash
from werkzeug.security import check_password_hash

from services.dynamodb_service import get_dynamodb


def valid_password(password):
    return (
        isinstance(password, str)
        and bool(password.strip())
        and 8 <= len(password) <= 128
    )


def generate_user_id(email):

    normalized_email = email.strip().lower()

    return hashlib.sha256(normalized_email.encode("utf-8")).hexdigest()


def get_user_by_email(email):

    table = get_dynamodb().Table("Users")

    response = table.get_item(
        Key={"user_id": generate_user_id(email)}, ConsistentRead=True
    )

    return response.get("Item")


def create_user(name, email, phone, password, *, role="customer"):

    table = get_dynamodb().Table("Users")

    user = {
        "user_id": generate_user_id(email),
        "name": name,
        "email": email,
        "phone": phone,
        "password_hash": generate_password_hash(password, method="scrypt:32768:8:3"),
        "role": role,
        "address": {},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    table.put_item(Item=user, ConditionExpression="attribute_not_exists(user_id)")

    return {
        "user_id": user["user_id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }


def verify_password(password_hash, password):

    return check_password_hash(password_hash, password)
