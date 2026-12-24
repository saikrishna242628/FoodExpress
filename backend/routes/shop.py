from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from uuid import uuid4
from routes.user_routes import validate_address as clean_address
import re
from flask import Blueprint, g, request, session
from werkzeug.security import generate_password_hash, check_password_hash
from boto3.dynamodb.conditions import Key
from services.dynamodb_service import table, get_dynamodb, records
from services.events import notify
from services import sms
from services.auth_service import valid_password
from middleware.authentication import login_required, admin_required
from routes.food_routes import lookup
from utils.responses import success_response as ok, error_response as error

shop = Blueprint("shop", __name__, url_prefix="/api")
stages = ["Pending", "Confirmed", "Preparing", "Out for Delivery", "Delivered"]


def now():
    return datetime.now(timezone.utc).isoformat()


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Invalid JSON")
    return data


def user_write(expression, values, condition=""):
    u = g.current_user
    table("Users").update_item(
        Key={"user_id": u["user_id"]},
        UpdateExpression=expression,
        ConditionExpression="session_id=:sid" + condition,
        ExpressionAttributeValues={**values, ":sid": u["session_id"]},
    )


@shop.put("/users/password")
@login_required
def password():
    data = body()
    old, new = data.get("current_password"), data.get("password")
    if (
        not isinstance(old, str)
        or len(old) > 128
        or not check_password_hash(g.current_user["password_hash"], old)
    ):
        return error("Invalid credentials", 403)
    if not valid_password(new) or new != data.get("confirm_password"):
        return error("Check password length and confirmation")
    user_write(
        "SET password_hash=:p REMOVE session_id",
        {":p": generate_password_hash(new, method="scrypt:32768:8:3")},
    )
    session.clear()
    return ok("Log in again")


@shop.get("/favorites")
@shop.put("/favorites/<fid>")
@shop.delete("/favorites/<fid>")
@login_required
def favorites(fid=None):
    ids = set(g.current_user.get("favorites", []))
    if fid:
        if request.method == "PUT":
            if not lookup(fid):
                return error("Food item not found", 404)
            ids.add(fid)
            user_write("ADD favorites :f", {":f": {fid}})
        else:
            ids.discard(fid)
            user_write("DELETE favorites :f", {":f": {fid}})
    return ok("Favorites", sorted(ids))


def quote(cart):
    items = []
    for fid, q in cart.items():
        if type(q) not in (int, Decimal) or not 1 <= q <= 20 or q != int(q):
            raise ValueError("Invalid quantity")
        f = lookup(fid)
        if not f:
            f = dict(name="Removed", availability=False, price=0)
        items.append(
            dict(
                food_id=fid,
                name=f["name"],
                price=f["price"],
                quantity=q,
                subtotal=q * f["price"],
                availability=f["availability"],
            )
        )
    subtotal = sum(i["subtotal"] for i in items)
    fee = 30 if items else 0
    return dict(
        items=items, subtotal=subtotal, delivery_fee=fee, total_amount=subtotal + fee
    )


@shop.get("/cart")
@shop.delete("/cart")
@shop.post("/cart/items")
@shop.put("/cart/items/<fid>")
@shop.delete("/cart/items/<fid>")
@login_required
def cart(fid=None):
    u = g.current_user
    entries = u.get("cart", {}).copy()
    if request.method == "DELETE":
        if fid:
            entries.pop(fid, None)
        else:
            entries.clear()
    elif request.method not in ("GET", "HEAD"):
        data = body()
        fid = fid or data.get("food_id")
        q = data.get("quantity", 1)
        if not isinstance(fid, str) or not fid or type(q) != int or not 1 <= q <= 20:
            raise ValueError("Invalid dish or quantity")
        if request.method == "PUT" and fid not in entries:
            return error("Item missing", 404)
        entries[fid] = q + (entries.get(fid, 0) if request.method == "POST" else 0)
        if len(entries) > 40:
            raise ValueError("Maximum 40 different dishes")
        if not (lookup(fid) or {}).get("availability"):
            return error("Dish unavailable", 409)
    result = quote(entries)
    version = u.get("cart_version", "empty")
    if request.method not in ("GET", "HEAD"):
        new = uuid4().hex
        user_write(
            "SET cart=:c, cart_version=:v",
            {":c": entries, ":v": new, ":old": version},
            " AND (attribute_not_exists(cart_version) OR cart_version=:old)",
        )
        version = new
    if request.method == "GET":
        result["sms_available"] = sms.available(u)
    return ok("Cart", dict(result, version=version))


def find(oid):
    return (
        table("Orders").get_item(Key={"order_id": oid}, ConsistentRead=True).get("Item")
    )


@shop.post("/orders")
@login_required
def checkout():
    u = g.current_user
    data = body()
    key = request.headers.get("Idempotency-Key", "")
    if (
        not re.fullmatch("[A-Za-z0-9_-]{8,100}", key)
        or data.get("payment_method", "COD") != "COD"
    ):
        return error("Provide a retry key and select COD")
    oid = sha256((u["user_id"] + ":" + key).encode()).hexdigest()
    g.checkout_step = "Orders.GetItem"
    previous = find(oid)
    if previous:
        return ok("Already placed", previous)
    address = clean_address(data.get("delivery_address", u.get("address")))
    g.checkout_step = "FoodItems.GetItem"
    summary = quote(u.get("cart", {}))
    if not summary["items"] or any(not i["availability"] for i in summary["items"]):
        return error("Check cart availability", 409)
    presented = str(data.get("total_amount", summary["total_amount"]))
    if (
        data.get("version", u["cart_version"]) != u["cart_version"]
        or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", presented)
        or Decimal(presented) != summary["total_amount"]
    ):
        return error("Cart changed. Review totals", 409)
    stamp = now()
    order = dict(
        summary,
        order_id=oid,
        user_id=u["user_id"],
        delivery_address=address,
        order_status="Pending",
        payment_method="COD",
        payment_status="Payment Pending",
        customer_name=u.get("name", "Unknown customer"),
        created_at=stamp,
        updated_at=stamp,
        status_history=[dict(status="Pending", at=stamp)],
    )
    writes = [
        {
            "Put": dict(
                TableName="Orders",
                Item=order,
                ConditionExpression="attribute_not_exists(order_id)",
            )
        },
        {
            "Update": dict(
                TableName="Users",
                Key=dict(user_id=u["user_id"]),
                UpdateExpression="SET cart=:empty, cart_version=:next",
                ConditionExpression="session_id=:s AND cart_version=:v",
                ExpressionAttributeValues={
                    ":s": u["session_id"],
                    ":v": u["cart_version"],
                    ":empty": {},
                    ":next": uuid4().hex,
                },
            )
        },
    ]
    for item in summary["items"]:
        writes.append(
            {
                "ConditionCheck": dict(
                    TableName="FoodItems",
                    Key=dict(food_id=item["food_id"]),
                    ConditionExpression="availability=:a AND price=:p AND #n=:n",
                    ExpressionAttributeNames={"#n": "name"},
                    ExpressionAttributeValues={
                        ":a": True,
                        ":p": item["price"],
                        ":n": item["name"],
                    },
                )
            }
        )
    g.checkout_step = "TransactWriteItems"
    get_dynamodb().meta.client.transact_write_items(TransactItems=writes)
    opted_in = sms.enroll(order, u, data.get("sms_consent"))
    notify(order)
    if opted_in:
        sms.notify(order)
    return ok("Order placed", order, 201)


def payment_status(order):
    # Legacy Collected values were set by delivery, without cash confirmation.
    return (
        "Payment Completed"
        if order.get("payment_status") == "Payment Completed"
        else "Payment Pending"
    )


@shop.post("/orders/<oid>/payment")
@admin_required
def confirm_payment(oid):
    if body() != {"received": True} or body()["received"] is not True:
        return error("Confirm receipt of cash", 400)
    table("Orders").update_item(
        Key={"order_id": oid},
        UpdateExpression="SET payment_status=:paid, payment_confirmed_at=:at, payment_confirmed_by=:admin",
        ConditionExpression="attribute_exists(order_id) AND payment_method=:cod AND order_status<>:cancelled AND (attribute_not_exists(payment_status) OR payment_status IN (:pending,:legacy,:unpaid))",
        ExpressionAttributeValues={
            ":paid": "Payment Completed",
            ":pending": "Payment Pending",
            ":legacy": "Collected",
            ":unpaid": "Unpaid",
            ":at": now(),
            ":admin": g.current_user["user_id"],
            ":cod": "COD",
            ":cancelled": "Cancelled",
        },
    )
    return ok("Payment confirmed", {"payment_status": "Payment Completed"})


@shop.get("/orders")
@login_required
def history():
    return ok(
        "History",
        [
            dict(
                {k: v for k, v in o.items() if k != "payment_confirmed_by"},
                payment_status=payment_status(o),
            )
            for o in records(
                "Orders",
                IndexName="UserOrdersIndex",
                KeyConditionExpression=Key("user_id").eq(g.current_user["user_id"]),
                ScanIndexForward=False,
            )
        ],
    )


@shop.get("/orders/<oid>")
@shop.put("/orders/<oid>/status")
@shop.post("/orders/<oid>/cancel")
@login_required
def track(oid):
    u = g.current_user
    admin = u["role"] == "admin"
    order = find(oid)
    if not order or (not admin and order["user_id"] != u["user_id"]):
        return error("Order not found", 404)
    order["payment_status"] = payment_status(order)
    if not admin:
        order.pop("payment_confirmed_by", None)
    if admin and request.method == "GET" and not order.get("customer_name"):
        user = (
            table("Users")
            .get_item(
                Key={"user_id": order["user_id"]},
                ProjectionExpression="#n",
                ExpressionAttributeNames={"#n": "name"},
            )
            .get("Item", {})
        )
        order["customer_name"] = user.get("name", "Unknown customer")
    if request.method in ("GET", "HEAD"):
        if not admin and sms.subscribed(order):
            return ok("Order", dict(order, sms_updates=True))
        return ok("Order", order)
    if request.method == "PUT" and not admin:
        return error("Administrator access required", 403)
    old = order["order_status"]
    target = "Cancelled" if request.method == "POST" else body().get("status")
    if not (
        (
            target == "Cancelled"
            and old in (["Pending", "Confirmed"] if admin else ["Pending"])
        )
        or (old in stages[:-1] and target == stages[stages.index(old) + 1])
    ):
        return error("Invalid status transition", 409)
    stamp = now()
    result = table("Orders").update_item(
        Key=dict(order_id=oid),
        ConditionExpression="order_status=:old",
        UpdateExpression="SET order_status=:new,updated_at=:t,status_history=list_append(status_history,:h)",
        ExpressionAttributeValues={
            ":old": old,
            ":new": target,
            ":t": stamp,
            ":h": [dict(status=target, at=stamp)],
        },
        ReturnValues="ALL_NEW",
    )
    notify(result["Attributes"])
    sms.notify(result["Attributes"])
    return ok("Updated", result["Attributes"])


@shop.delete("/orders/<oid>/sms")
@login_required
def stop_sms(oid):
    order = find(oid)
    if not order or order["user_id"] != g.current_user["user_id"]:
        return error("Order not found", 404)
    if not sms.unsubscribe(order):
        return error("SMS settings unavailable", 503)
    return ok("SMS updates stopped")


@shop.get("/admin/orders")
@admin_required
def all_orders():
    return ok(
        "Orders",
        sorted(
            records("Orders", ConsistentRead=True),
            key=lambda o: o["created_at"],
            reverse=True,
        ),
    )


@shop.get("/admin/customers")
@admin_required
def customers():
    return ok(
        "Customers",
        [
            dict(user_id=u["user_id"], name=u["name"], email=u["email"])
            for u in records(
                "Users",
                ProjectionExpression="user_id,#n,email,#r",
                ExpressionAttributeNames={"#n": "name", "#r": "role"},
            )
            if u["role"] == "customer"
        ],
    )
