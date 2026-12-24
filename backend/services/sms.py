"""Transactional customer SMS. Independent of administrator topic notifications."""

import logging
import os
import re
from decimal import Decimal
from string import Formatter

from botocore.config import Config
from botocore.exceptions import ClientError

from services import dynamodb_service as db, sms_store

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)
if not log.hasHandlers():
    log.addHandler(logging.StreamHandler())

EVENTS = {
    "Pending": (
        "PLACED",
        "FoodExpress: Order #{order_id} placed. Total Rs.{total}. Payment: {payment}.",
    ),
    "Confirmed": ("CONFIRMED", "FoodExpress: Order #{order_id} confirmed."),
    "Out for Delivery": (
        "DISPATCHED",
        "FoodExpress: Order #{order_id} is out for delivery.",
    ),
    "Delivered": (
        "DELIVERED",
        "FoodExpress: Order #{order_id} delivered. Enjoy your meal!",
    ),
    "Cancelled": ("CANCELLED", "FoodExpress: Order #{order_id} cancelled."),
}
SDK_CONFIG = Config(
    ignore_configured_endpoint_urls=True,
    connect_timeout=2,
    read_timeout=3,
    retries={"mode": "standard", "total_max_attempts": 1},
)


def normalize(value):
    if isinstance(value, str):
        match = re.fullmatch(r"(?:\+91)?([6-9][0-9]{9})", value.strip(" "))
        if match:
            return "+91" + match[1]
    return None


def cloud():
    return (db.cloud or db.production) and db.local == "false"


def enabled():
    return (
        cloud()
        and os.getenv("SMS_ENABLED", "false").lower() == "true"
        and os.getenv("SMS_TYPE", "Transactional") == "Transactional"
        and os.getenv("SMS_REGION", "ap-south-2") == "ap-south-2"
    )


def recipient(customer):
    if not customer or customer.get("role") != "customer":
        return None
    number = normalize(customer.get("phone"))
    sandbox = os.getenv("SMS_SANDBOX_MODE", "true").lower()
    if sandbox == "true":
        if number and number == normalize(os.getenv("SMS_TEST_PHONE")):
            return number
    elif (
        sandbox == "false"
        and os.getenv("SMS_PRODUCTION_APPROVED", "").lower() == "true"
    ):
        return number
    return None


def failure(exc):
    # Never log SDK messages, tracebacks, request parameters or response bodies.
    code = type(exc).__name__
    if isinstance(exc, ClientError):
        aws_code = exc.response.get("Error", {}).get("Code")
        code = (
            aws_code
            if aws_code
            in (
                "AuthorizationError",
                "AuthorizationErrorException",
                "AccessDenied",
                "AccessDeniedException",
                "InvalidParameter",
                "InvalidParameterException",
                "Throttled",
                "ThrottlingException",
                "InternalError",
                "KMSAccessDenied",
            )
            else "ClientError"
        )
    log.warning("sms_failed error=%s", code)


def available(customer):
    try:
        number = enabled() and recipient(customer)
        return bool(number and sms_store.eligible(customer["user_id"], number))
    except Exception as exc:
        failure(exc)
        return False


def subscribed(order):
    try:
        return cloud() and sms_store.active(order["order_id"], order["user_id"])
    except Exception as exc:
        failure(exc)
        return False


def unsubscribe(order):
    # Withdrawal must work while outbound SMS is paused.
    try:
        if cloud():
            sms_store.stop(order["order_id"], order["user_id"])
            return True
    except Exception as exc:
        failure(exc)
    return False


def enroll(order, customer, consent):
    """Called only by checkout after the conditional order insert succeeds."""
    try:
        if (
            consent is not True
            or not enabled()
            or order["user_id"] != customer["user_id"]
        ):
            return False
        number = recipient(customer)
        if number and sms_store.eligible(customer["user_id"], number):
            return sms_store.enroll(order["order_id"], customer["user_id"], number)
    except Exception as exc:
        failure(exc)
    return False


def content(order):
    event, default = EVENTS[order["order_status"]]
    oid = order["order_id"]
    if not re.fullmatch("[0-9a-f]{64}", oid):
        raise ValueError("Invalid order ID")
    fields = {"order_id": oid, "order_ref": oid[:8], "status": order["order_status"]}
    if event == "PLACED":
        amount = Decimal(order["total_amount"])
        if not amount.is_finite() or amount < 0 or order["payment_method"] != "COD":
            raise ValueError("Invalid payment")
        fields.update(total=f"{amount:.2f}", payment="COD")

    template = os.getenv(f"SMS_TEMPLATE_{event}", default)
    used = set()
    for _, name, spec, conversion in Formatter().parse(template):
        if name is not None:
            if name not in fields or spec or conversion:
                raise ValueError("Unsupported template field")
            used.add(name)
    if not used.intersection({"order_id", "order_ref"}) or (
        event == "PLACED" and not {"total", "payment"} <= used
    ):
        raise ValueError("Missing template fields")
    text = template.format_map(fields)
    # Conservative single-part limit. GSM extension characters use two septets.
    if text.isascii() and "`" not in text:
        units = len(text) + sum(c in "^{}\\[~]|" for c in text)
        fits = units <= 160
    else:
        fits = len(text.encode("utf-16-be")) <= 140
    if not text.isprintable() or not fits:
        raise ValueError("Invalid or oversized template")

    attrs = {"AWS.SNS.SMS.SMSType": "Transactional"}
    route = os.getenv("SMS_INDIA_ROUTE", "international")
    sender = os.getenv("SMS_SENDER_ID", "")
    entity = os.getenv("SMS_ENTITY_ID", "")
    template_id = os.getenv(f"SMS_TEMPLATE_ID_{event}", "")
    if route == "dlt":
        if not (
            re.fullmatch("[a-zA-Z]{3,6}", sender)
            and re.fullmatch("[0-9]{1,50}", entity)
            and re.fullmatch("[0-9]{1,50}", template_id)
            and os.getenv(f"SMS_TEMPLATE_{event}")
        ):
            raise ValueError("Incomplete DLT configuration")
        attrs.update(
            {
                "AWS.SNS.SMS.SenderID": sender,
                "AWS.MM.SMS.EntityId": entity,
                "AWS.MM.SMS.TemplateId": template_id,
            }
        )
    elif route != "international" or sender or entity or template_id:
        raise ValueError("Invalid route")
    return text, {k: {"DataType": "String", "StringValue": v} for k, v in attrs.items()}


def notify(order):
    """Attempt a committed event once. No request-supplied destination or message."""
    try:
        status = order["order_status"]
        if status not in EVENTS or not enabled() or not subscribed(order):
            return
        oid, owner = order["order_id"], order["user_id"]
        # Even on an administrator action, resolve only the original customer's
        # current profile. The grant must still match the consented number.
        customer = (
            db.table("Users")
            .get_item(
                Key={"user_id": owner},
                ConsistentRead=True,
                ProjectionExpression="user_id, phone, #r",
                ExpressionAttributeNames={"#r": "role"},
            )
            .get("Item")
        )
        number = recipient(customer)
        if not number or customer["user_id"] != owner:
            return
        text, attrs = content(order)
        event = EVENTS[status][0]
        if not sms_store.claim(oid, owner, number, event):
            return
        client = db.aws_session().client(
            "sns", region_name=os.getenv("SMS_REGION", "ap-south-2"), config=SDK_CONFIG
        )
        sandbox = os.getenv("SMS_SANDBOX_MODE", "true").lower() == "true"
        if client.get_sms_sandbox_account_status().get("IsInSandbox") is not sandbox:
            log.warning("sms_skipped reason=account_mode_mismatch")
            return
        if (
            client.check_if_phone_number_is_opted_out(phoneNumber=number).get(
                "isOptedOut"
            )
            is not False
        ):
            sms_store.stop(oid, owner)
            log.info("sms_skipped reason=opt_out")
            return
        if not subscribed(order):
            return
        response = client.publish(
            PhoneNumber=number, Message=text, MessageAttributes=attrs
        )
        if response.get("MessageId"):
            log.info("sms_publish_accepted event=%s", event)
        else:
            log.warning("sms_publish_unconfirmed event=%s", event)
    except Exception as exc:
        failure(exc)
