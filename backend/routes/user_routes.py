import re

from flask import Blueprint, request, g

from botocore.exceptions import ClientError, BotoCoreError

from middleware.authentication import login_required
from services.dynamodb_service import get_dynamodb

from utils.responses import success_response, error_response

user_bp = Blueprint("users", __name__, url_prefix="/api/users")


@user_bp.route("/profile", methods=["PUT"])
@login_required
def update_profile():

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or not data:
        return error_response("Invalid input", 400)

    allowed_fields = {"name", "phone", "address"}

    if set(data) - allowed_fields:
        return error_response("Unsupported profile fields", 400)

    updates = {}

    # Validate name
    if "name" in data:

        name = data["name"]

        if not isinstance(name, str):
            return error_response("Invalid name", 400)

        name = name.strip()

        if not 2 <= len(name) <= 100 or not name.isprintable():
            return error_response("Invalid name", 400)

        updates["name"] = name

    # Validate phone
    if "phone" in data:

        phone = data["phone"]

        if not isinstance(phone, str):
            return error_response("Invalid phone", 400)

        phone = phone.strip()

        if not re.fullmatch(r"[6-9][0-9]{9}", phone):
            return error_response("Invalid Indian mobile number", 400)

        updates["phone"] = phone

    # Validate delivery address
    if "address" in data:

        clean_address = validate_address(data["address"])
        updates["address"] = clean_address

    try:

        table = get_dynamodb().Table("Users")

        names = {}
        values = {}
        expressions = []

        for index, (key, value) in enumerate(updates.items()):

            names[f"#field{index}"] = key
            values[f":value{index}"] = value

            expressions.append(f"#field{index} = :value{index}")

        values[":sid"] = g.current_user["session_id"]

        result = table.update_item(
            Key={"user_id": g.current_user["user_id"]},
            UpdateExpression="SET " + ", ".join(expressions),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ConditionExpression=("attribute_exists(user_id) AND session_id = :sid"),
            ReturnValues="ALL_NEW",
        )

        user = result["Attributes"]

        return success_response(
            "Profile updated successfully",
            data={
                "name": user["name"],
                "email": user["email"],
                "phone": user["phone"],
                "address": user.get("address", {}),
                "role": user["role"],
            },
        )

    except ClientError as error:

        if error.response["Error"]["Code"] == ("ConditionalCheckFailedException"):
            return error_response("Session expired. Please log in again", 401)

        return error_response("Database unavailable", 503)

    except BotoCoreError:
        return error_response("Database unavailable", 503)


def validate_address(address):

    if not isinstance(address, dict):
        raise ValueError("Invalid address")

    required_fields = {"house_number", "street", "city", "state", "pincode"}

    if set(address) != required_fields:
        raise ValueError("Provide all required address fields")

    clean_address = {}

    for field in required_fields:

        value = address[field]

        if not isinstance(value, str):
            raise ValueError(f"Invalid {field}")

        value = value.strip()

        if not value or len(value) > 150 or not value.isprintable():
            raise ValueError(f"Invalid {field}")

        clean_address[field] = value

    if not re.fullmatch(r"[1-9][0-9]{5}", clean_address["pincode"]):
        raise ValueError("Invalid PIN code")

    return clean_address
