from collections.abc import Iterator

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from control_center.gateway.app import create_app
from control_center.shared.config import Environment, Settings
from control_center.shared.errors import NotFoundError


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(Settings(environment=Environment.TEST, _env_file=None))

    # Test-only routes to exercise the error handlers.
    router = APIRouter()

    @router.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    @router.get("/missing")
    async def missing() -> None:
        raise NotFoundError("App 'x' not found.")

    @router.get("/items/{item_id}")
    async def item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    app.include_router(router)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_healthz_ok(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_request_id_generated_and_returned(client: TestClient) -> None:
    response = client.get("/healthz")
    assert len(response.headers["x-request-id"]) == 32


def test_safe_incoming_request_id_is_kept(client: TestClient) -> None:
    response = client.get("/healthz", headers={"x-request-id": "abc-123"})
    assert response.headers["x-request-id"] == "abc-123"


def test_unsafe_incoming_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/healthz", headers={"x-request-id": "bad id<script>"})
    assert response.headers["x-request-id"] != "bad id<script>"


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/missing", 404, "not_found"),
        ("/no-such-route", 404, "not_found"),
        ("/items/not-a-number", 422, "validation_error"),
        ("/boom", 500, "internal_error"),
    ],
)
def test_errors_share_one_shape(client: TestClient, path: str, status: int, code: str) -> None:
    response = client.get(path)
    error = response.json()["error"]
    assert response.status_code == status
    assert error["code"] == code
    assert error["request_id"] == response.headers["x-request-id"]


def test_500_hides_internal_details(client: TestClient) -> None:
    assert "secret" not in client.get("/boom").text
