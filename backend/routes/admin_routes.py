"""Protected staff workspace. No checkout, notification or credential writes here."""

from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo
import re

from boto3.dynamodb.conditions import Key
from flask import Blueprint, g, redirect, render_template, request
from middleware.authentication import admin_required
from routes.food_routes import IMAGES, PLACEHOLDER, public_dish, local_asset
from routes.shop import payment_status
from routes.session_routes import get_current_user
from services.dynamodb_service import records
from utils.responses import success_response as ok, error_response as error

portal_bp = Blueprint("portal", __name__)
admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
IST = ZoneInfo("Asia/Kolkata")
BATCH = 100
ORDER_FIELDS = "order_id, user_id, created_at, updated_at, order_status, payment_status, customer_name, payment_confirmed_at, total_amount, #items"
ORDER_OPTIONS = dict(
    ProjectionExpression=ORDER_FIELDS,
    ExpressionAttributeNames={"#items": "items"},
    Limit=BATCH,
)


@portal_bp.get("/admin/login")
def sign_in():
    if (get_current_user() or {}).get("role") == "admin":
        return redirect("/admin")
    return render_template("portal.html", login=True)


@portal_bp.get("/admin", strict_slashes=False)
def workspace():
    user = get_current_user()
    if not user:
        return redirect("/admin/login")
    if user.get("role") != "admin":
        return render_template("portal.html", login=True, denied=True), 403
    return render_template("portal.html", login=False, name=user["name"])


@admin_bp.get("/me")
@admin_required
def me():
    return ok(
        "Administrator",
        {k: g.current_user.get(k) for k in ("name", "email", "role", "created_at")},
    )


def customers():
    rows = records(
        "Users",
        Limit=BATCH,
        ConsistentRead=True,
        ProjectionExpression="user_id,#n,email,#r,created_at",
        ExpressionAttributeNames={"#n": "name", "#r": "role"},
    )
    for u in rows:
        if u.get("role") == "customer":
            yield {
                key: u.get(key) for key in ("user_id", "name", "email", "created_at")
            }


def summary(order):
    result = {
        k: order[k] for k in ("order_id", "created_at", "order_status", "total_amount")
    }
    result.update(
        customer_name=order.get("customer_name", "Unknown customer"),
        payment_status=payment_status(order),
    )
    result["units"] = sum(int(i["quantity"]) for i in order["items"])
    result["description"] = ", ".join(i["name"] for i in order["items"])
    return result


def day(stamp):
    return datetime.fromisoformat(stamp).astimezone(IST).date().isoformat()


def date_arg(key):
    raw = request.args.get(key, "")
    if not raw:
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        raise ValueError("Use a valid calendar date") from None


@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    start, end = date_arg("from"), date_arg("to")
    if start and end and start > end:
        raise ValueError("Start date must be before the end date")

    def within(stamp):
        return (not start or stamp >= start) and (not end or stamp <= end)

    dishes = {f["food_id"]: public_dish(f) for f in records("FoodItems", Limit=BATCH)}
    counts, sales, monthly, categories, units = (Counter() for _ in range(5))
    names = {}
    recent = []
    customers_by_id = {u["user_id"]: u["name"] for u in customers()}
    payments = Counter()
    outstanding = delivered = 0
    for order in records("Orders", ConsistentRead=True, **ORDER_OPTIONS):
        status = order["order_status"]
        if within(day(order["created_at"])):
            order.setdefault(
                "customer_name",
                customers_by_id.get(order.get("user_id"), "Unknown customer"),
            )
            counts[status] += 1
            payments[payment_status(order)] += 1
            if status == "Delivered":
                delivered += order["total_amount"]
            if status != "Cancelled" and payment_status(order) == "Payment Pending":
                outstanding += order["total_amount"]
            recent.append(summary(order))
            recent.sort(key=lambda row: row["created_at"], reverse=True)
            del recent[5:]
            if status != "Cancelled":
                for i in order["items"]:
                    units[i["food_id"]] += int(i["quantity"])
                    names[i["food_id"]] = i["name"]
        if payment_status(order) == "Payment Completed":
            paid = day(order.get("payment_confirmed_at") or order["updated_at"])
            if within(paid):
                sales[paid] += order["total_amount"]
                monthly[paid[:7]] += order["total_amount"]
                for i in order["items"]:
                    dish = dishes.get(i["food_id"], {})
                    categories[
                        i.get("category") or dish.get("category", "Uncategorized")
                    ] += i["subtotal"]

    popular = [
        dict(
            name=names[fid],
            quantity=n,
            image_url=dishes.get(fid, {}).get("image_url", PLACEHOLDER),
        )
        for fid, n in units.most_common(10)
    ]
    return ok(
        "Dashboard",
        dict(
            orders=sum(counts.values()),
            customers=len(customers_by_id),
            payments=payments,
            outstanding=outstanding,
            delivered_revenue=delivered,
            foods=len(dishes),
            statuses=counts,
            revenue=sum(sales.values()),
            sales=sales,
            monthly=monthly,
            categories=Counter(f["category"] for f in dishes.values()),
            category_sales=categories,
            popular=popular,
            recent=recent,
            today=datetime.now(IST).date().isoformat(),
        ),
    )


@admin_bp.get("/library")
@admin_required
def library():
    # Only existing packaged assets are offered. No file upload or remote fetch.
    photos = [PLACEHOLDER] + sorted(
        "assets/images/" + p.name
        for p in IMAGES.glob("*.webp")
        if local_asset("assets/images/" + p.name)
    )
    return ok("Image library", photos)


@admin_bp.get("/browse/<kind>")
@admin_required
def browse(kind):
    args = request.args
    if not re.fullmatch("[1-9][0-9]{0,6}", args.get("page", "1")):
        raise ValueError("Invalid page")
    page = int(args.get("page", 1))
    q = args.get("q", "").casefold().strip()
    if len(q) > 150:
        raise ValueError("Search is too long")
    state = args.get("status")
    customer = args.get("customer")
    metadata = {}
    if kind == "orders":
        opts = dict(ORDER_OPTIONS)
        if customer:
            if not re.fullmatch("[a-f0-9]{64}", customer):
                raise ValueError("Invalid customer")
            opts.update(
                IndexName="UserOrdersIndex",
                KeyConditionExpression=Key("user_id").eq(customer),
                ScanIndexForward=False,
            )
        else:
            opts.update(ConsistentRead=True)
        customer_names = {u["user_id"]: u["name"] for u in customers()}
        rows = [
            summary(
                dict(
                    o,
                    customer_name=o.get("customer_name")
                    or customer_names.get(o.get("user_id"), "Unknown customer"),
                )
            )
            for o in records("Orders", **opts)
            if (not state or state == o["order_status"])
            and (not args.get("payment") or args["payment"] == payment_status(o))
        ]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        keys = ("order_id", "description", "customer_name")
    elif kind == "customers":
        rows = sorted(customers(), key=lambda u: u["name"].casefold())
        keys = ("name", "email")
    elif kind == "foods":
        rows = [
            public_dish(f)
            for f in records("FoodItems", Limit=BATCH, ConsistentRead=True)
        ]
        metadata["categories"] = sorted({r["category"] for r in rows})
        rows.sort(key=lambda r: r["name"].casefold())
        cat = args.get("category")
        if cat:
            rows = [r for r in rows if r["category"] == cat]
        if state == "archived":
            rows = [r for r in rows if r.get("archived")]
        elif state:
            rows = [
                r
                for r in rows
                if not r.get("archived")
                and (
                    r["featured"]
                    if state == "featured"
                    else r["availability"] == (state == "available")
                )
            ]
        keys = ("category", "food_id", "name")
    else:
        return error("Page not found", 404)
    if q:
        rows = [r for r in rows if any(q in r[k].casefold() for k in keys)]
    size = 10
    pages = max(1, (len(rows) + size - 1) // size)
    page = min(page, pages)
    return ok(
        "Results",
        dict(
            rows=rows[(page - 1) * size : page * size],
            total=len(rows),
            page=page,
            pages=pages,
            **metadata
        ),
    )
