from uuid import uuid4
import pytest
from services.auth_service import create_user
from services import events
from botocore.exceptions import EndpointConnectionError

address = dict(
    house_number="12",
    street="Park Road",
    city="Tirupati",
    state="Andhra Pradesh",
    pincode="517501",
)


def account():
    p = uuid4().hex
    return dict(
        email=p + "@example.com",
        password=p,
        confirm_password=p,
        name="Test Person",
        phone="9000000000",
    )


def csrf(c):
    return {"X-CSRF-Token": c.get("/api/auth/csrf").json["data"]["csrf_token"]}


def sign(c, admin=False):
    data = account()
    if admin:
        create_user(
            data["name"], data["email"], data["phone"], data["password"], role="admin"
        )
    else:
        assert (
            c.post("/api/auth/register", json=data, headers=csrf(c)).status_code == 201
        )
    assert c.post("/api/auth/login", json=data, headers=csrf(c)).status_code == 200
    return csrf(c)


@pytest.mark.parametrize(
    "field,value",
    [("email", "a"), ("phone", "123"), ("confirm_password", "bad"), ("role", "admin")],
)
def test_validation(client, field, value):
    assert (
        client.post(
            "/api/auth/register", json={**account(), field: value}, headers=csrf(client)
        ).status_code
        == 400
    )


def test_security(client, app):
    d = account()
    assert client.post("/api/auth/register", json=d).status_code == 403
    h = csrf(client)
    assert client.post("/api/auth/register", json=d, headers=h).status_code == 201
    assert client.post("/api/auth/register", json=d, headers=h).status_code == 409
    assert (
        client.post(
            "/api/auth/login", json=dict(d, password="wrong"), headers=h
        ).status_code
        == 401
    )
    other = app.test_client()
    for c in (client, other):
        assert c.post("/api/auth/login", json=d, headers=csrf(c)).status_code == 200
    assert client.get("/api/users/profile").status_code == 401
    assert (
        other.put(
            "/api/users/profile", json=dict(address={}), headers=csrf(other)
        ).status_code
        == 400
    )
    assert (
        other.put(
            "/api/users/password",
            json=dict(d, current_password=d["password"]),
            headers=csrf(other),
        ).status_code
        == 200
    )
    assert other.get("/api/users/profile").status_code == 401


def test_menu(client):
    assert client.get("/api/foods/no").status_code == 404
    assert client.get("/api/foods/FOOD001").status_code == 200
    rows = client.get("/api/foods?q=biryani&is_vegetarian=false&sort=price_desc").json[
        "data"
    ]
    assert rows and all(not f["is_vegetarian"] for f in rows)
    assert rows == sorted(rows, key=lambda f: float(f["price"]), reverse=True)
    h = sign(client, True)
    dish = dict(
        name="Test dish",
        price=-1,
        category="Test",
        description="Test recipe",
        is_vegetarian=True,
    )
    assert client.post("/api/foods", json=dish, headers=h).status_code == 400
    dish["price"] = "20.50"
    path = (
        "/api/foods/"
        + client.post("/api/foods", json=dish, headers=h).json["data"]["food_id"]
    )
    assert client.put(path, json={"price": 30}, headers=h).status_code == 200
    assert not client.delete(path, headers=h).json["data"]["availability"]
    assert (
        client.post(
            "/api/cart/items", headers=h, json={"food_id": path.split("/")[-1]}
        ).status_code
        == 409
    )


def test_checkout(app, client):
    h = sign(client)
    a = app.test_client()
    ah = sign(a, True)
    assert client.delete("/api/foods/FOOD001", headers=h).status_code == 403
    cart = "/api/cart/items"
    for q in [0, True, 21, 1.5]:
        assert (
            client.post(
                cart, json=dict(food_id="FOOD001", quantity=q), headers=h
            ).status_code
            == 400
        )
    for _ in range(2):
        assert (
            client.post(
                cart, json=dict(food_id="FOOD001", price=1), headers=h
            ).status_code
            == 200
        )
        assert (
            client.put(cart + "/FOOD001", json=dict(quantity=2), headers=h).json[
                "data"
            ]["total_amount"]
            == "528"
        )
        assert client.delete(cart + "/FOOD001", headers=h).json["data"]["items"] == []
    for cancel in (True, False):
        client.post(cart, json=dict(food_id="FOOD001"), headers=h)
        h["Idempotency-Key"] = uuid4().hex

        def place(addr):
            return client.post(
                "/api/orders", headers=h, json=dict(delivery_address=addr)
            )

        assert place({}).status_code == 400
        assert (
            a.put("/api/foods/FOOD001", json={"price": 250}, headers=ah).status_code
            == 200
        )
        order = place(address)
        assert order.status_code == 201, order.json
        oid = order.json["data"]["order_id"]
        assert order.json["data"]["total_amount"] == "280"
        assert place(address).json["data"]["order_id"] == oid
        a.put("/api/foods/FOOD001", json={"price": 249}, headers=ah)
        path = "/api/orders/" + oid
        stranger = app.test_client()
        sh = sign(stranger)
        assert stranger.get(path).status_code == 404
        assert stranger.post(path + "/cancel", headers=sh).status_code == 404
        assert client.put(path + "/status", headers=h, json={}).status_code == 403
        if cancel:
            assert client.post(path + "/cancel").status_code == 403
            cancellation = client.post(
                path + "/cancel", headers=h, json={"status": "Delivered"}
            )
            assert cancellation.status_code == 200
            assert cancellation.json["data"]["order_status"] == "Cancelled"
            assert cancellation.json["data"]["payment_status"] == "Payment Pending"
            assert client.post(path + "/cancel", headers=h).status_code == 409
        else:
            assert (
                a.put(
                    path + "/status", headers=ah, json=dict(status="Delivered")
                ).status_code
                == 409
            )
            for stage in ["Confirmed", "Preparing", "Out for Delivery", "Delivered"]:
                assert (
                    a.put(
                        path + "/status", headers=ah, json=dict(status=stage)
                    ).status_code
                    == 200
                )
                assert client.post(path + "/cancel", headers=h).status_code == 409
            assert client.get(path).json["data"]["payment_status"] == "Payment Pending"
            url = path + "/payment"
            assert (
                client.post(url, headers=h, json={"received": True}).status_code == 403
            )
            assert a.post(url, headers=ah, json={"received": False}).status_code == 400
            assert a.post(url, headers=ah, json={"received": True}).status_code == 200
            assert a.post(url, headers=ah, json={"received": True}).status_code == 409
            record = a.get(path).json["data"]
            assert record["payment_confirmed_at"] and record["payment_confirmed_by"]
            assert (
                client.get(path).json["data"]["payment_status"] == "Payment Completed"
            )
    assert len(client.get("/api/orders").json["data"]) == 2
    assert float(a.get("/api/admin/dashboard").json["data"]["revenue"]) >= 280


def test_sns(monkeypatch):
    attempts = []

    def fail():
        attempts.append("client")
        raise EndpointConnectionError(endpoint_url="test")

    monkeypatch.setattr(events.db, "aws_session", fail)
    monkeypatch.setattr(
        events.db, "status_topic", "arn:aws:sns:ap-south-2:000000000000:Status"
    )
    order = dict(order_id="test", order_status="Confirmed")
    assert not events.db.sns
    events.notify(order)
    monkeypatch.setattr(events.db, "sns", True)
    events.notify(order)
    assert not attempts
    monkeypatch.setattr(events.db, "cloud", True)
    events.notify(order)
    assert attempts == ["client"]


def test_rate(client):
    h = csrf(client)
    for i in range(10):
        assert client.post("/api/auth/login", json={}, headers=h).status_code == 400
    assert client.post("/api/auth/login", json={}, headers=h).status_code == 429


def test_site(client):
    assert b"shop.js" in client.get("/").data
    assert client.get("/missing").status_code == 404
    assert client.get("/api/foods?page=2&limit=5").json["count"] >= 60
    assert client.get("/api/foods?min_price=999999").json["data"] == []


def test_admin_cli(app, client):
    d = account()
    d["password"] = d["confirm_password"] = uuid4().hex[:8]
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=[
            "create-admin",
            "--name",
            d["name"],
            "--phone",
            d["phone"],
            "--email",
            d["email"],
        ],
        input=(d["password"] + "\n") * 2,
    )
    assert result.exit_code == 0
    assert (
        client.post("/api/auth/login", json=d, headers=csrf(client)).status_code == 200
    )
    assert client.get("/api/admin/dashboard").status_code == 200
    assert "password_hash" not in str(client.get("/api/admin/customers").json)


@pytest.mark.parametrize(
    "query",
    [
        "page=abc",
        "limit=-1",
        "sort=unknown",
        "featured=maybe",
        "min_price=10&max_price=1",
    ],
)
def test_invalid_menu_query(client, query):
    assert client.get("/api/foods?" + query).status_code == 400


def test_schema_and_images(client):
    import create_tables
    from routes.food_routes import PHOTO_MAP

    create_tables.verify_schema()
    rows = client.get("/api/foods").json["data"]
    paths = {f["food_id"]: f["image_url"] for f in rows}
    assert len(set(PHOTO_MAP.values())) == 60
    for fid, name in PHOTO_MAP.items():
        assert paths[fid] == "assets/images/" + name
    for path in set(paths.values()):
        response = client.get("/static/" + path)
        assert response.status_code == 200 and response.mimetype.startswith("image/")
        response.close()


def test_admin_image(client):
    h = sign(client, True)
    data = dict(
        name="Test picture",
        category="Tests",
        description="Test image",
        price="19.95",
        is_vegetarian=True,
    )
    assert (
        client.post(
            "/api/foods",
            headers=h,
            json=dict(data, image_url="assets/images/absent.jpg"),
        ).status_code
        == 400
    )
    data["image_url"] = "assets/images/dish21.webp"
    result = client.post("/api/foods", headers=h, json=data)
    assert result.status_code == 201
    path = "/api/foods/" + result.json["data"]["food_id"]
    assert client.get(path).json["data"]["image_url"] == data["image_url"]


def test_cart_lifecycle(client):
    h = sign(client)
    fid = "FOOD002"
    path = "/api/favorites/" + fid
    assert client.put(path, headers=h).status_code == 200
    assert client.get("/api/favorites").json["data"] == [fid]
    assert client.delete(path, headers=h).json["data"] == []
    cart = client.post("/api/cart/items", json=dict(food_id=fid), headers=h).json[
        "data"
    ]
    assert client.head("/api/cart").status_code == 200
    assert client.get("/api/cart").json["data"]["version"] == cart["version"]
    h["Idempotency-Key"] = cart["version"]
    for changes in [
        dict(payment_method="card"),
        dict(total_amount=0),
        dict(version="stale"),
    ]:
        response = client.post(
            "/api/orders", headers=h, json=dict(delivery_address=address, **changes)
        )
        assert response.status_code in (400, 409)
    assert client.get("/api/orders").json["data"] == []
    assert client.delete("/api/cart", headers=h).json["data"]["items"] == []


def test_oversize_request(client):
    response = client.post(
        "/api/auth/register", headers=csrf(client), json=dict(name="x" * 1048576)
    )
    assert response.status_code == 413 and not response.json["success"]


def test_sns_payload(monkeypatch):
    sent = []

    class Publisher:
        def client(self, *args, **kwargs):
            return self

        def publish(self, **kw):
            sent.append(kw)

    topic = "arn:aws:sns:ap-south-2:000000000000:Status"
    monkeypatch.setattr(events.db, "aws_session", Publisher)
    monkeypatch.setattr(events.db, "production", True)
    monkeypatch.setattr(events.db, "status_topic", topic)
    monkeypatch.setattr(events.db, "sns", True)
    events.notify(
        dict(order_id="order123", order_status="Out for Delivery", phone="private")
    )
    import json

    assert len(sent) == 1 and sent[0]["TopicArn"] == topic
    assert json.loads(sent[0]["Message"]) == dict(
        event_id="order123-OutforDelivery", status="Out for Delivery"
    )


def test_proxy_config(monkeypatch):
    from config import Config
    from app import create_app
    from flask import request

    for env, trust, expected in [
        ("development", True, "127.0.0.1"),
        ("production", False, "127.0.0.1"),
        ("production", True, "192.0.2.25"),
    ]:
        monkeypatch.setattr(Config, "ENVIRONMENT", env)
        monkeypatch.setattr(Config, "TRUST_NGINX", trust)
        site = create_app()

        @site.get("/proxy-check")
        def proxy_check():
            return request.remote_addr

        assert (
            site.test_client()
            .get("/proxy-check", headers={"X-Forwarded-For": "192.0.2.25"})
            .text
            == expected
        )


@pytest.mark.parametrize("length,expected", [(7, 400), (8, 201), (129, 400)])
def test_password_boundaries(client, length, expected):
    password = (uuid4().hex * 5)[:length]
    data = dict(account(), password=password, confirm_password=password)
    result = client.post("/api/auth/register", json=data, headers=csrf(client))
    assert result.status_code == expected
    if expected == 201:
        assert (
            client.post("/api/auth/login", json=data, headers=csrf(client)).status_code
            == 200
        )
        for size, code in [(7, 400), (8, 200)]:
            new = uuid4().hex[:size]
            change = dict(current_password=password, password=new, confirm_password=new)
            assert (
                client.put(
                    "/api/users/password", json=change, headers=csrf(client)
                ).status_code
                == code
            )
        assert (
            client.post(
                "/api/auth/login",
                json=dict(email=data["email"], password=new),
                headers=csrf(client),
            ).status_code
            == 200
        )
