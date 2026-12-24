import re
import json
from pathlib import Path
from uuid import uuid4
from decimal import Decimal
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from middleware.authentication import admin_required
from services.dynamodb_service import table, records
from utils.responses import error_response, success_response

food_bp = Blueprint("foods", __name__, url_prefix="/api/foods")


BACKEND = Path(__file__).resolve().parents[1]
IMAGES = BACKEND.parent / "frontend" / "assets" / "images"
PHOTO_MAP = json.loads((BACKEND / "photos.json").read_text(encoding="utf8"))
PLACEHOLDER = "assets/images/food-placeholder.svg"


def local_asset(url):
    return bool(
        re.fullmatch(r"assets/images/[\w-]+\.(?:jpg|jpeg|webp|png|svg)", url)
        and (IMAGES / Path(url).name).is_file()
    )


def public_dish(item):
    """Resolve legacy seed filenames without changing stored records."""
    result = item.copy()
    url = result.get("image_url", "")
    if not url.startswith("https://") and (url == PLACEHOLDER or not local_asset(url)):
        mapped = "assets/images/" + PHOTO_MAP.get(item["food_id"], "")
        result["image_url"] = (
            mapped
            if not item.get("custom_image") and local_asset(mapped)
            else PLACEHOLDER
        )
    result.pop("custom_image", None)
    return result


def lookup(fid):
    return (
        table("FoodItems")
        .get_item(Key=dict(food_id=fid), ConsistentRead=True)
        .get("Item")
    )


def money(x):
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", str(x)):
        raise ValueError("Invalid price")
    return Decimal(str(x))


@food_bp.get("")
def foods():
    a = request.args
    low, high = money(a.get("min_price", 0)), money(a.get("max_price", "999999.99"))
    if any(not re.fullmatch("[0-9]{1,8}", a[k]) for k in ("page", "limit") if k in a):
        raise ValueError("Invalid range or page")
    if a.get("sort") not in (None, "rating", "price_asc", "price_desc") or any(
        a[k] not in ("true", "false")
        for k in ("availability", "featured", "is_vegetarian")
        if k in a
    ):
        raise ValueError("Invalid filter")
    page, size = int(a.get("page", 1)), int(a.get("limit", 100))
    if not 1 <= size <= 100 or page < 1 or low > high:
        raise ValueError("Invalid range or page")
    rows = [
        f
        for f in records("FoodItems", ConsistentRead=True)
        if not f.get("archived")
        and a.get("q", "").casefold() in f["name"].casefold()
        and a.get("category", f["category"]) == f["category"]
        and low <= f["price"] <= high
        and all(
            k not in a or a[k] == str(f.get(k, False)).lower()
            for k in ("is_vegetarian", "availability", "featured")
        )
    ]
    sort = a.get("sort")
    rows.sort(
        key=lambda f: (
            (
                f.get("rating", 0)
                if sort == "rating"
                else f["price"] if sort in ("price_asc", "price_desc") else f["food_id"]
            ),
            f["food_id"],
        ),
        reverse=sort in ("rating", "price_desc"),
    )
    return jsonify(
        success=True,
        count=len(rows),
        data=[public_dish(f) for f in rows[(page - 1) * size : page * size]],
    )


@food_bp.get("/<fid>")
def detail(fid):
    food = lookup(fid)
    return (
        success_response("Dish", public_dish(food))
        if food and not food.get("archived")
        else error_response("Food item not found", 404)
    )


@food_bp.post("")
@food_bp.put("/<fid>")
@food_bp.delete("/<fid>")
@admin_required
def save(fid=None):
    old = lookup(fid) if fid else {}
    if old is None:
        return error_response("Food item not found", 404)
    now = datetime.now(timezone.utc).isoformat()
    data = (
        {"availability": False}
        if request.method == "DELETE"
        else request.get_json(silent=True)
    )
    if (
        not isinstance(data, dict)
        or not data
        or data.keys()
        - set(
            "name description category price image_url availability is_vegetarian featured archived".split()
        )
    ):
        raise ValueError("Invalid food fields")
    f = dict(
        availability=True,
        featured=False,
        rating=0,
        created_at=now,
        image_url="assets/images/food-placeholder.svg",
        food_id=fid or uuid4().hex,
    )
    f.update(old)
    f.update(data)
    f["updated_at"] = now
    if type(f.get("archived", False)) is not bool:
        raise ValueError("Invalid archive flag")
    if f.get("archived"):
        f.update(availability=False, featured=False)
    for key, length in (("name", 100), ("category", 60), ("description", 500)):
        x = f.get(key)
        if (
            not isinstance(x, str)
            or not 2 <= len(x.strip()) <= length
            or not x.isprintable()
        ):
            raise ValueError("Invalid " + key)
    if any(
        type(f.get(k)) != bool for k in ("availability", "is_vegetarian", "featured")
    ):
        raise ValueError("Invalid dish flags")
    f["price"] = money(f.get("price"))
    if not f["price"]:
        raise ValueError("Invalid price")
    url = f["image_url"]
    if (
        not isinstance(url, str)
        or len(url) > 500
        or not re.fullmatch(
            r"(?:assets/images/[\w-]+\.(?:jpg|jpeg|webp|png|svg)|https://[a-zA-Z0-9.-]+/[\w./%?=&+-]+)",
            url,
        )
    ):
        raise ValueError("Invalid image URL")
    if "image_url" in data:
        if not url.startswith("https://") and not local_asset(url):
            raise ValueError("Invalid image URL")
        f["custom_image"] = True
    guard = {"ConditionExpression": "attribute_not_exists(food_id)"}
    if fid:
        revision = old.get("updated_at")
        if "If-Match" in request.headers and request.headers["If-Match"] != (
            revision or old["created_at"]
        ):
            return error_response("Dish changed. Refresh and try again", 409)
        guard = {
            "ConditionExpression": "attribute_exists(food_id) AND attribute_not_exists(updated_at)"
        }
        if revision:
            guard = {
                "ConditionExpression": "updated_at = :revision",
                "ExpressionAttributeValues": {":revision": revision},
            }
    table("FoodItems").put_item(Item=f, **guard)
    return success_response("Saved", public_dish(f), 200 if fid else 201)
