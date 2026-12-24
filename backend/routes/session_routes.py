import secrets

from flask import Blueprint, request, session, current_app

from botocore.exceptions import ClientError, BotoCoreError
from email_validator import validate_email, EmailNotValidError

from services.auth_service import get_user_by_email, verify_password

from services.dynamodb_service import get_dynamodb

from utils.responses import success_response, error_response

session_bp = Blueprint("sessions", __name__)


def get_current_user():

    user_id = session.get("user_id")
    session_id = session.get("session_id")

    if not user_id or not session_id:
        return None

    table = get_dynamodb().Table("Users")

    result = table.get_item(Key={"user_id": user_id}, ConsistentRead=True)

    user = result.get("Item")

    if not user:
        return None

    if user.get("session_id") != session_id:
        return None

    return user


@session_bp.route("/api/auth/csrf", methods=["GET"])
def get_csrf_token():

    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)

    return success_response(
        "CSRF token generated", data={"csrf_token": session["csrf_token"]}
    )


@session_bp.post("/api/auth/admin-login")
def admin_login():
    return login(admin_only=True)


@session_bp.route("/api/auth/login", methods=["POST"])
def login(admin_only=False):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return error_response("Invalid JSON", 400)

    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not isinstance(password, str):
        return error_response("Email and password are required", 400)

    if not password or len(password) > 128:
        return error_response("Invalid credentials", 401)

    try:
        email = validate_email(
            email.strip(), check_deliverability=False
        ).normalized.lower()

    except EmailNotValidError:
        return error_response("Invalid credentials", 401)

    try:
        user = get_user_by_email(email)

        if (
            not user
            or not verify_password(user["password_hash"], password)
            or (admin_only and user.get("role") != "admin")
        ):
            return error_response(
                (
                    "Invalid administrator credentials"
                    if admin_only
                    else "Invalid email or password"
                ),
                401,
            )

        session_id = secrets.token_hex(32)

        table = get_dynamodb().Table("Users")

        table.update_item(
            Key={"user_id": user["user_id"]},
            UpdateExpression="SET session_id = :sid",
            ConditionExpression="password_hash = :hash AND #role = :role",
            ExpressionAttributeNames={"#role": "role"},
            ExpressionAttributeValues={
                ":sid": session_id,
                ":hash": user["password_hash"],
                ":role": user["role"],
            },
        )

        session.clear()

        session.permanent = True
        session["user_id"] = user["user_id"]
        session["session_id"] = session_id
        session["csrf_token"] = secrets.token_hex(32)

        return success_response(
            "Login successful",
            data={
                "name": user["name"],
                "email": user["email"],
                "role": user["role"],
                "csrf_token": session["csrf_token"],
            },
        )

    except (ClientError, BotoCoreError):

        current_app.logger.error("Login failed")

        return error_response("Database unavailable", 503)


@session_bp.route("/api/users/profile", methods=["GET"])
def profile():

    try:
        user = get_current_user()

        if not user:
            return error_response("Please log in first", 401)

        return success_response(
            "Profile retrieved successfully",
            data={
                "user_id": user["user_id"],
                "name": user["name"],
                "email": user["email"],
                "phone": user["phone"],
                "role": user["role"],
                "address": user.get("address", {}),
            },
        )

    except (ClientError, BotoCoreError):

        current_app.logger.error("Profile lookup failed")

        return error_response("Database unavailable", 503)


@session_bp.route("/api/auth/logout", methods=["POST"])
def logout():

    user_id = session.get("user_id")
    session_id = session.get("session_id")

    if user_id and session_id:

        try:
            table = get_dynamodb().Table("Users")

            table.update_item(
                Key={"user_id": user_id},
                UpdateExpression="REMOVE session_id",
                ConditionExpression="session_id = :sid",
                ExpressionAttributeValues={":sid": session_id},
            )

        except ClientError as error:

            if error.response["Error"]["Code"] != ("ConditionalCheckFailedException"):
                return error_response("Logout could not be completed", 503)

        except BotoCoreError:
            return error_response("Database unavailable", 503)

    session.clear()

    return success_response("Logout successful")


@session_bp.get("/api/auth/session")
def session_info():
    user = get_current_user()
    return success_response(
        "Session",
        (
            {
                key: user.get(key)
                for key in ("name", "phone", "email", "address", "role")
            }
            if user
            else False
        ),
    )
