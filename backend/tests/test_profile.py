from uuid import uuid4

import pytest

from services.dynamodb_service import get_dynamodb
from services.auth_service import generate_user_id


@pytest.fixture
def customer(client):

    email = f"test-{uuid4().hex}@example.com"

    password = "DemoOnly-FoodExpress-2026!"

    token = client.get(
        "/api/auth/csrf"
    ).get_json()["data"]["csrf_token"]

    headers = {"X-CSRF-Token": token}

    registration = client.post(
        "/api/auth/register",
        json={
            "name": "Test Customer",
            "email": email,
            "phone": "9000000000",
            "password": password,
            "confirm_password": password
        },
        headers=headers
    )

    assert registration.status_code == 201

    try:

        login = client.post(
            "/api/auth/login",
            json={
                "email": email,
                "password": password
            },
            headers=headers
        )

        assert login.status_code == 200

        new_token = login.get_json()["data"]["csrf_token"]

        yield {"X-CSRF-Token": new_token}

    finally:

        table = get_dynamodb().Table("Users")

        table.delete_item(
            Key={
                "user_id": generate_user_id(email)
            }
        )


def test_update_profile(client, customer):

    response = client.put(
        "/api/users/profile",
        json={
            "name": "Updated Customer",
            "phone": "9000000001"
        },
        headers=customer
    )

    assert response.status_code == 200

    assert response.get_json()["data"]["name"] == (
        "Updated Customer"
    )


def test_update_address(client, customer):

    response = client.put(
        "/api/users/profile",
        json={
            "address": {
                "house_number": "101",
                "street": "Demo Street",
                "city": "Tirupati",
                "state": "Andhra Pradesh",
                "pincode": "517501"
            }
        },
        headers=customer
    )

    assert response.status_code == 200

    profile = client.get("/api/users/profile")

    assert profile.get_json()["data"]["address"]["city"] == (
        "Tirupati"
    )


def test_invalid_phone(client, customer):

    response = client.put(
        "/api/users/profile",
        json={"phone": "123"},
        headers=customer
    )

    assert response.status_code == 400


def test_customer_cannot_access_admin(client, customer):

    response = client.get("/api/admin/dashboard")

    assert response.status_code == 403


def test_customer_cannot_change_role(client, customer):

    response = client.put(
        "/api/users/profile",
        json={"role": "admin"},
        headers=customer
    )

    assert response.status_code == 400

    profile = client.get("/api/users/profile")

    assert profile.get_json()["data"]["role"] == "customer"


def test_profile_without_login(client):

    response = client.get("/api/users/profile")

    assert response.status_code == 401


def test_logout(client, customer):

    response = client.post(
        "/api/auth/logout",
        headers=customer
    )

    assert response.status_code == 200

    profile = client.get("/api/users/profile")

    assert profile.status_code == 401