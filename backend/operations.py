from collections import defaultdict, deque
from threading import Lock
from time import monotonic
import re
import click
from flask import request
from email_validator import validate_email, EmailNotValidError
from botocore.exceptions import BotoCoreError, ClientError
from services.auth_service import create_user, valid_password
from utils.responses import error_response
from utils.checkout_diagnostics import log_checkout_failure


def configure(app):
    attempts = defaultdict(deque)
    lock = Lock()

    @app.before_request
    def throttle():
        # Both sign-in routes share a bucket. Switching routes cannot reset it.
        login = (
            request.endpoint in {"sessions.login", "sessions.admin_login"}
            and request.method == "POST"
        )
        changing_password = (
            request.endpoint == "shop.password" and request.method == "PUT"
        )
        if login or changing_password:
            with lock:
                now = monotonic()
                for address in list(attempts):
                    if attempts[address][-1] <= now - 60:
                        del attempts[address]
                bucket = attempts[(request.remote_addr, login)]
                while bucket and bucket[0] <= now - 60:
                    bucket.popleft()
                if len(bucket) >= 10:
                    return error_response("Try again in one minute", 429)
                bucket.append(now)

    @app.errorhandler(ValueError)
    def invalid(exc):
        return error_response(
            str(exc) if type(exc) == ValueError else "Invalid input", 400
        )

    @app.errorhandler(ClientError)
    @app.errorhandler(BotoCoreError)
    def database(exc):
        log_checkout_failure(exc)
        if isinstance(exc, ClientError) and exc.response["Error"]["Code"] in (
            "ConditionalCheckFailedException",
            "TransactionCanceledException",
        ):
            return error_response("Data changed. Refresh and retry", 409)
        return error_response("Database unavailable", 503)

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--phone", prompt=True)
    @click.password_option()
    def provision(name, email, phone, password):
        try:
            email = validate_email(email, check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            raise click.ClickException("Invalid email")
        if not (
            2 <= len(name.strip()) <= 100
            and name.isprintable()
            and re.fullmatch("[6-9][0-9]{9}", phone)
            and valid_password(password)
        ):
            raise click.ClickException(
                "Check name, mobile and 8–128 character password"
            )
        try:
            create_user(name.strip(), email, phone, password, role="admin")
        except (ClientError, BotoCoreError):
            raise click.ClickException("Email already used or database unavailable")
        click.echo("Administrator created")
