import os, socket, subprocess, time, secrets
from pathlib import Path
import pytest


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


port = free_port()
os.environ.update(
    SECRET_KEY=secrets.token_hex(32),
    ENVIRONMENT="testing",
    USE_LOCAL_DYNAMODB="true",
    SNS_ENABLED="false",
    DYNAMODB_ENDPOINT_URL=f"http://127.0.0.1:{port}",
    FLASK_DEBUG="false",
)
from app import create_app
from services import dynamodb_service as db


@pytest.fixture(scope="session", autouse=True)
def isolated():
    home = Path(
        os.getenv(
            "DYNAMODB_HOME", Path(__file__).resolve().parents[3] / "DynamoDBLocal"
        )
    )
    assert db.endpoint == f"http://127.0.0.1:{port}" and not db.production
    process = subprocess.Popen(
        [
            "java",
            "-Djava.library.path=./DynamoDBLocal_lib",
            "-jar",
            "DynamoDBLocal.jar",
            "-inMemory",
            "-sharedDb",
            "-port",
            str(port),
        ],
        cwd=home,
        stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(150):
            assert process.poll() is None
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail("DynamoDB Local startup timed out")
        import create_tables as schema

        schema.create_table("Users", "user_id")
        schema.create_table("FoodItems", "food_id")
        schema.create_orders_table()
        from seed_foods import seed_foods

        seed_foods()
        yield
    finally:
        process.terminate()
        process.wait(timeout=15)


@pytest.fixture
def app():
    app = create_app()
    app.testing = True
    return app


@pytest.fixture
def client(app):
    return app.test_client()
