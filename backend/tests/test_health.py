
def test_home_endpoint(client):

    response = client.get("/api")
    data = response.get_json()

    assert response.status_code == 200
    assert data["status"] == "running"
    assert data["message"] == "Welcome to FoodExpress API"


def test_health_endpoint(client):

    response = client.get("/api/health")
    data = response.get_json()

    assert response.status_code == 200
    assert data["success"] is True
    assert data["application"] == "FoodExpress"


def test_invalid_endpoint(client):

    response = client.get("/api/unknown")
    data = response.get_json()

    assert response.status_code == 404
    assert data["success"] is False
    assert data["message"] == "Resource not found"


def test_invalid_method(client):

    response = client.post("/api/health")
    data = response.get_json()

    assert response.status_code == 405
    assert data["success"] is False
    assert data["message"] == "Method not allowed"
