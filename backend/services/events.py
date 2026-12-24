"""Best-effort order notifications. Send only fields intended for administrators."""

import json
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from botocore.config import Config
from botocore.exceptions import ClientError

from services import dynamodb_service as db

SUBJECT = "FoodExpress - New Order Received"
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
if not logger.hasHandlers():
    logger.addHandler(logging.StreamHandler())


def order_message(order):
    placed = datetime.fromisoformat(order["created_at"]).astimezone(
        ZoneInfo("Asia/Kolkata")
    )
    lines = [
        f"Order ID: {order['order_id']}",
        f"Order time: {placed:%d %b %Y, %I:%M:%S %p} IST",
        "",
        "Ordered items",
    ]
    for item in order["items"]:
        name = " ".join(item["name"].split())
        lines.append(f"- {name} x {int(item['quantity'])}")
    lines.extend(
        [
            "",
            f"Subtotal: INR {order['subtotal']:.2f}",
            f"Delivery charges: INR {order['delivery_fee']:.2f}",
            f"Total: INR {order['total_amount']:.2f}",
            f"Payment method: {order['payment_method']}",
            f"Order status: {order['order_status']}",
        ]
    )
    return "\n".join(lines)


def notify(order):
    if not db.sns or not (db.cloud or db.production):
        return

    # Checkout calls this only after its conditional order creation commits.
    # A standard topic cannot deduplicate retries after an ambiguous timeout.
    try:
        status = order["order_status"]
        if status == "Pending":
            payload = dict(
                TopicArn=db.topic, Subject=SUBJECT, Message=order_message(order)
            )
        elif db.status_topic:
            # Keep legacy status events off the new-order email subscription.
            event = order["order_id"] + "-" + status.replace(" ", "")
            payload = dict(
                TopicArn=db.status_topic,
                Message=json.dumps(dict(event_id=event, status=status)),
            )
        else:
            return

        client = db.aws_session().client(
            "sns",
            region_name=db.region,
            config=Config(
                ignore_configured_endpoint_urls=True,
                connect_timeout=2,
                read_timeout=3,
                retries={"mode": "standard", "total_max_attempts": 1},
            ),
        )
        client.publish(**payload)
    except Exception as exc:
        # Formatting, SDK and transport failures must never reverse checkout.
        reason = type(exc).__name__
        if isinstance(exc, ClientError):
            code = exc.response.get("Error", {}).get("Code")
            if isinstance(code, str) and re.fullmatch(
                r"[A-Za-z][A-Za-z0-9]{0,79}", code
            ):
                reason = code
        logger.warning("sns_publish_failed error=%s", reason)
        return

    logger.info(
        "sns_publish_accepted event=%s",
        "new_order" if status == "Pending" else "status",
    )
