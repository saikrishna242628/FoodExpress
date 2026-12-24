from functools import wraps

from flask import g
from botocore.exceptions import ClientError, BotoCoreError

from routes.session_routes import get_current_user
from utils.responses import error_response
from utils.checkout_diagnostics import log_checkout_failure


def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        try:
            user = get_current_user()

        except (ClientError, BotoCoreError) as exc:
            log_checkout_failure(exc)
            return error_response(
                "Database unavailable", 503
            )

        if not user:
            return error_response(
                "Please log in first", 401
            )

        g.current_user = user

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):

    @wraps(function)
    @login_required
    def wrapper(*args, **kwargs):

        if g.current_user.get("role") != "admin":
            return error_response(
                "Administrator access required", 403
            )

        return function(*args, **kwargs)

    return wrapper