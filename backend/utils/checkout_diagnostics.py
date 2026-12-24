"""Log checkout failures without emitting arbitrary AWS or SDK message text."""

import re

from botocore.exceptions import ClientError
from flask import current_app, g, request


def log_checkout_failure(exc):
    if request.endpoint != "shop.checkout":
        return
    # Raw messages can contain ARNs, keys, expression values or customer data.
    # Only extract known actions, table names and fixed diagnostic phrases.
    step = g.get("checkout_step", "Users.GetItem")
    if not isinstance(exc, ClientError):
        current_app.logger.error(
            "checkout_db_error step=%s sdk_error=%s", step, type(exc).__name__
        )
        return

    error = exc.response.get("Error", {})
    meta = exc.response.get("ResponseMetadata", {})
    message = str(error.get("Message", ""))
    code = str(error.get("Code", ""))
    request_id = str(meta.get("RequestId", ""))
    status = meta.get("HTTPStatusCode")
    action = re.search(
        r"\bdynamodb:(GetItem|PutItem|UpdateItem|ConditionCheckItem|TransactWriteItems)\b",
        message,
        re.IGNORECASE,
    )
    table = re.search(r"\btable/(Users|Orders|FoodItems)\b", message)
    details = []
    for phrase in (
        "no identity-based policy allows",
        "explicit deny",
        "permissions boundary",
        "service control policy",
        "provided key element does not match the schema",
        "type mismatch for key",
        "invalid conditionexpression",
        "invalid updateexpression",
        "reserved keyword",
        "multiple operations on one item",
        "item size has exceeded",
        "requested resource not found",
    ):
        if phrase in message.lower():
            details.append(phrase)

    # AWS cancellation reasons follow the submitted transaction order.
    for idx, reason in enumerate(exc.response.get("CancellationReasons") or []):
        cause = reason.get("Code")
        if cause in {
            "ConditionalCheckFailed",
            "TransactionConflict",
            "ValidationError",
            "ItemCollectionSizeLimitExceeded",
            "ProvisionedThroughputExceeded",
            "ThrottlingError",
        }:
            target = (
                ("Orders.Put", "Users.Update")[idx]
                if idx < 2
                else "FoodItems.ConditionCheck"
            )
            details.append(f"{target}:{cause}")

    current_app.logger.error(
        "checkout_db_error step=%s aws_code=%s aws_http=%s request_id=%s "
        "action=%s table=%s detail=%s",
        step,
        code if re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,79}", code) else "unknown",
        status if isinstance(status, int) else "-",
        request_id if re.fullmatch(r"[A-Za-z0-9-]{8,100}", request_id) else "-",
        action.group() if action else "-",
        table.group(1) if table else "-",
        ", ".join(dict.fromkeys(details)) or "-",
    )
