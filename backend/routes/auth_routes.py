import re

from flask import Blueprint, request, current_app
from email_validator import validate_email, EmailNotValidError
from botocore.exceptions import ClientError, BotoCoreError

from services.auth_service import create_user, valid_password
from utils.responses import success_response, error_response

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/register", methods=["POST"])
def register():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return error_response("Valid JSON data is required", 400)

    required_fields = ["name", "email", "phone", "password", "confirm_password"]

    if set(data) - set(required_fields):
        return error_response("Unsupported registration fields", 400)
    for field in required_fields:

        value = data.get(field)

        if not isinstance(value, str) or not value.strip():
            return error_response(f"{field} is required", 400)

    name = data["name"].strip()
    email = data["email"].strip()
    phone = data["phone"].strip()
    password = data["password"]
    confirm_password = data["confirm_password"]

    # Validate customer name
    if not 2 <= len(name) <= 100:
        return error_response("Name must contain 2 to 100 characters", 400)

    if not name.isprintable():
        return error_response("Invalid name", 400)

    # Validate email
    try:
        email = validate_email(email, check_deliverability=False).normalized.lower()

    except EmailNotValidError:
        return error_response("Invalid email address", 400)

    # Validate Indian mobile number
    if not re.fullmatch(r"[6-9][0-9]{9}", phone):
        return error_response("Enter a valid 10-digit Indian mobile number", 400)

    # Validate password
    if not valid_password(password):
        return error_response("Password must contain 8 to 128 characters", 400)

    if password != confirm_password:
        return error_response("Passwords do not match", 400)

    try:
        user = create_user(name, email, phone, password)

        return success_response("Registration successful", data=user, status_code=201)

    except ClientError as error:

        if error.response["Error"]["Code"] == ("ConditionalCheckFailedException"):
            return error_response("Email already registered", 409)

        current_app.logger.error("Registration database error")

        return error_response("Database unavailable", 503)

    except BotoCoreError:

        current_app.logger.error("Database connection failed")

        return error_response("Database unavailable", 503)
