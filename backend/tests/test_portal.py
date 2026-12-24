"""The autouse fixture points all persistence at disposable in-memory DynamoDB."""

from uuid import uuid4
from unittest.mock import patch
import os

from services import dynamodb_service as db
from services.auth_service import create_user
from test_shop import account, address, csrf, sign

LOGIN = "/api/auth/admin-login"


def manager():
    data = account()
    info = create_user(
        "Store Manager", data["email"], data["phone"], data["password"], role="admin"
    )
    return {"email": data["email"], "password": data["password"]}, info["user_id"]


def place(c):
    h = csrf(c)
    cart = c.post(
        "/api/cart/items", headers=h, json={"food_id": "FOOD001", "quantity": 2}
    ).json["data"]
    h["Idempotency-Key"] = cart["version"]
    response = c.post(
        "/api/orders",
        headers=h,
        json={"payment_method": "COD", "delivery_address": address},
    )
    assert response.status_code == 201
    return response.json["data"]


def test_guests_and_customer_denied(client):
    assert client.get("/admin").location == "/admin/login"
    assert client.get("/admin/login").headers["Cache-Control"] == "no-store"
    urls = [
        "/api/admin/" + part
        for part in (
            "dashboard",
            "me",
            "customers",
            "orders",
            "library",
            "browse/orders",
            "browse/customers",
            "browse/foods",
        )
    ]
    for path in urls:
        assert client.get(path).status_code == 401
    customer = account()
    assert (
        client.post(
            "/api/auth/register", json=customer, headers=csrf(client)
        ).status_code
        == 201
    )
    assert client.post(LOGIN, json=customer, headers=csrf(client)).status_code == 401
    assert client.get("/api/auth/session").json["data"] is False
    assert (
        client.post("/api/auth/login", json=customer, headers=csrf(client)).status_code
        == 200
    )
    h = csrf(client)
    assert client.get("/admin").status_code == 403
    for path in urls:
        assert client.get(path).status_code == 403
    assert (
        client.put("/api/users/profile", headers=h, json={"role": "admin"}).status_code
        == 400
    )
    assert (
        client.put("/api/foods/FOOD001", headers=h, json={"archived": True}).status_code
        == 403
    )
    assert client.post("/api/foods", headers=h, json={}).status_code == 403
    assert client.delete("/api/foods/FOOD001", headers=h).status_code == 403
    own = place(client)
    assert (
        client.put(
            "/api/orders/" + own["order_id"] + "/status",
            headers=h,
            json={"status": "Confirmed"},
        ).status_code
        == 403
    )
    assert client.get("/api/auth/session").json["data"]["role"] == "customer"


def test_signin_csrf_and_recheck_role(client):
    data, uid = manager()
    assert client.post(LOGIN, json=data).status_code == 403
    h = csrf(client)
    assert client.post(LOGIN, json={}, headers=h).status_code == 400
    assert (
        client.post(LOGIN, json=dict(data, password=uuid4().hex), headers=h).status_code
        == 401
    )
    assert client.post(LOGIN, json=data, headers=h).status_code == 200
    assert client.get("/admin").status_code == 200 and csrf(client) != h
    assert client.post("/api/auth/logout", headers=h).status_code == 403
    for path in ("me", "browse/customers", "dashboard"):
        body = client.get("/api/admin/" + path).text
        assert all(
            k not in body
            for k in ("password_hash", "session_id", "csrf_token", "delivery_address")
        )
    db.table("Users").update_item(
        Key={"user_id": uid},
        UpdateExpression="SET #r=:c",
        ExpressionAttributeNames={"#r": "role"},
        ExpressionAttributeValues={":c": "customer"},
    )
    assert client.get("/api/admin/dashboard").status_code == 403


def test_shared_rate_budget(client):
    h = csrf(client)
    for index in range(10):
        assert (
            client.post(
                LOGIN if index % 2 else "/api/auth/login", json={}, headers=h
            ).status_code
            == 400
        )
    assert client.post(LOGIN, json={}, headers=h).status_code == 429


def test_order_workflow_and_history(client, app):
    user = app.test_client()
    sign(user)
    target = place(user)
    data, _ = manager()
    assert client.post(LOGIN, json=data, headers=csrf(client)).status_code == 200
    h = csrf(client)
    url = "/api/orders/" + target["order_id"]
    browse = "/api/admin/browse/orders?customer=" + target["user_id"]
    assert client.get(browse).json["data"]["total"] == 1
    assert client.get(browse + "&status=Delivered").json["data"]["total"] == 0
    assert (
        client.put(url + "/status", json={"status": "Delivered"}, headers=h).status_code
        == 409
    )
    for step in ("Confirmed", "Preparing", "Out for Delivery", "Delivered"):
        assert (
            client.put(url + "/status", json={"status": step}, headers=h).status_code
            == 200
        )
    assert client.post(url + "/cancel", headers=h).status_code == 409
    assert client.get(browse + "&status=Delivered").json["data"]["total"] == 1
    # Simulate an older order that predates payment and customer snapshots.
    with app.app_context():
        db.table("Orders").update_item(Key={"order_id":target["order_id"]}, UpdateExpression="REMOVE payment_status, customer_name")
    assert user.get(url).json["data"]["payment_status"] == "Payment Pending"
    assert client.get(browse + "&payment=Payment Pending").json["data"]["total"] == 1
    detail=client.get(url).json["data"]
    assert detail["customer_name"] == user.get("/api/auth/session").json["data"]["name"]
    assert client.post(url + "/payment",json={"received":True},headers=h).status_code == 200
    assert client.get(browse + "&payment=Payment Pending").json["data"]["total"] == 0
    assert user.get("/api/orders").json["data"][0]["payment_status"] == "Payment Completed"
    cancelled = place(user)
    assert (
        client.post(
            "/api/orders/" + cancelled["order_id"] + "/cancel", headers=h
        ).status_code
        == 200
    )
    assert client.get("/api/admin/browse/orders?customer=bad").status_code == 400


def test_report_calendar_and_totals(client, monkeypatch):
    sign(client, True)
    stamp = "2026-02-28T22:00:00+00:00"

    def order(status):
        return dict(
            order_id="a" * 64,
            order_status=status,
            payment_status=(
                "Payment Completed" if status == "Delivered" else "Collected"
            ),
            total_amount=130,
            created_at=stamp,
            updated_at=stamp,
            items=[dict(name="Dosa", food_id="dish", quantity=2, subtotal=100)],
        )

    def fake(name, **options):
        return iter(
            {
                "Orders": [order("Delivered"), order("Cancelled"), order("Pending")],
                "Users": [
                    {
                        "user_id": "user",
                        "name": "Example",
                        "email": "a@example.com",
                        "role": "customer",
                    }
                ],
                "FoodItems": [dict(food_id="dish", category="Meals")],
            }[name]
        )

    monkeypatch.setattr("routes.admin_routes.records", fake)

    def report(query):
        return client.get("/api/admin/dashboard?" + query)

    d = report("from=2026-03-01&to=2026-03-01").json["data"]
    assert d["orders"] == 3 and d["customers"] == 1 and d["popular"][0]["quantity"] == 4
    assert d["sales"] == {"2026-03-01": 130} and d["monthly"] == {"2026-03": 130}
    assert d["outstanding"] == 130 and d["delivered_revenue"] == 130
    assert d["payments"] == {"Payment Completed": 1, "Payment Pending": 2}
    assert d["category_sales"] == {"Meals": 100}
    assert report("to=2026-02-28").json["data"]["revenue"] == 0
    assert report("from=2026-03-01&to=2026-02-01").status_code == 400
    assert report("to=bad").status_code == 400


def test_catalogue_paging_and_archive(client, monkeypatch):
    h = sign(client, True)
    monkeypatch.setattr("routes.admin_routes.BATCH", 7)
    first = client.get("/api/admin/browse/foods").json["data"]
    assert first["total"] >= 60 and len(first["rows"]) == 10
    assert (
        first["rows"]
        != client.get("/api/admin/browse/foods?page=2").json["data"]["rows"]
    )
    assert client.get("/api/admin/browse/foods?page=0").status_code == 400
    data = dict(
        name="Portal dish",
        category="New",
        description="Example dish",
        price="245.50",
        is_vegetarian=False,
    )
    for bad in (
        "../private",
        "javascript:alert(1)",
        "assets/images/missing.webp",
        "http://localhost/a",
    ):
        assert (
            client.post(
                "/api/foods", headers=h, json=dict(data, image_url=bad)
            ).status_code
            == 400
        )
    dish = client.post("/api/foods", headers=h, json=data).json["data"]
    path = "/api/foods/" + dish["food_id"]
    assert (
        client.put(
            path, headers={**h, "If-Match": "stale"}, json={"price": "22"}
        ).status_code
        == 409
    )
    assert client.put(path, headers=h, json={"archived": True}).status_code == 200
    assert client.get(path).status_code == 404
    assert client.get("/api/foods?q=Portal+dish").json["count"] == 0
    archive = client.get("/api/admin/browse/foods?status=archived&q=Portal+dish").json[
        "data"
    ]["rows"][0]
    assert archive["availability"] is False and archive["food_id"] == dish["food_id"]
    assert (
        client.put(
            path, headers=h, json={"archived": False, "availability": True}
        ).status_code
        == 200
    )
    assert client.get(path).status_code == 200


def test_first_admin_check_does_not_write(monkeypatch, capsys):
    import first_admin

    with patch.dict(os.environ), patch(
        "sys.argv", ["first_admin.py", "--cloud", "create"]
    ), patch("services.dynamodb_service.table") as table:
        meta = table.return_value.meta.client.meta
        meta.endpoint_url = "https://dynamodb.ap-south-2.amazonaws.com"
        meta.region_name = "ap-south-2"
        table.return_value.scan.side_effect = [
            {"Count": 0, "LastEvaluatedKey": {"user_id": "test"}},
            {"Count": 1},
        ]
        first_admin.main()
        assert table.return_value.scan.call_count == 2
        assert "already exists" in capsys.readouterr().out
        table.return_value.put_item.assert_not_called()


def test_first_admin_interactive_prompts_only():
    import first_admin, pytest, secrets

    secret = secrets.token_hex(16)
    with patch.dict(os.environ), patch(
        "sys.argv", ["first_admin.py", "--local", "create"]
    ), patch("services.dynamodb_service.table") as table, patch(
        "sys.stdin.isatty", return_value=True
    ), patch(
        "click.termui.visible_prompt_func",
        side_effect=["Sample Admin", "staff@example.com", "9000000000"],
    ), patch(
        "click.termui.hidden_prompt_func", side_effect=[secret, secret]
    ) as hidden, patch(
        "operations.create_user"
    ) as create, pytest.raises(
        SystemExit
    ) as result:
        table.return_value.scan.return_value = {"Count": 0}
        first_admin.main()
    assert result.value.code == 0
    assert hidden.call_count == 2
    create.assert_called_once_with(
        "Sample Admin", "staff@example.com", "9000000000", secret, role="admin"
    )


def test_cloud_admin_target_and_retry():
    import first_admin
    import pytest
    from botocore.exceptions import EndpointConnectionError

    with patch.dict(os.environ, USE_LOCAL_DYNAMODB="true"), patch(
        "sys.argv", ["first_admin.py", "--cloud", "check"]
    ), patch("services.dynamodb_service.table") as table, patch(
        "first_admin.time.sleep"
    ) as sleep:
        users = table.return_value
        meta = users.meta.client.meta
        meta.region_name = "ap-south-2"
        meta.endpoint_url = "http://127.0.0.1:8000"
        with pytest.raises(SystemExit, match="Unexpected AWS target"):
            first_admin.main()
        users.scan.assert_not_called()
        meta.endpoint_url = "https://dynamodb.ap-south-2.amazonaws.com"
        failure = EndpointConnectionError(endpoint_url=meta.endpoint_url)
        users.scan.side_effect = [failure, {"Count": 0}]
        first_admin.main()
        assert users.scan.call_count == 2
        sleep.assert_called_once_with(2)
        users.scan.side_effect = failure
        with pytest.raises(SystemExit, match="outbound HTTPS"):
            first_admin.main()
        assert users.scan.call_count == 4
        users.put_item.assert_not_called()
