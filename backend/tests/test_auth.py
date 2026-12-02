from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from control_center.gateway.app import create_app
from control_center.shared.config import Settings
from tests.conftest import Seeder
from tests.fakes import FakeGemini

CHAT = {"model": "gemini-test", "messages": [{"role": "user", "content": "Hi"}]}


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings, http_transport=FakeGemini().transport)) as test_client:
        yield test_client


def chat(client: TestClient, **headers: str) -> int:
    return client.post("/v1/chat/completions", json=CHAT, headers=headers).status_code


def test_missing_key_is_401_with_hint(client: TestClient) -> None:
    response = client.post("/v1/chat/completions", json=CHAT)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert "Authorization: Bearer" in response.json()["error"]["message"]


def test_missing_key_wins_over_invalid_body(client: TestClient) -> None:
    # Don't reveal API details (validation errors) to unauthenticated callers.
    assert client.post("/v1/chat/completions", json={}).status_code == 401


def test_unknown_key_is_401(client: TestClient, seed: Seeder) -> None:
    seed.key()
    assert chat(client, authorization="Bearer cc_" + "x" * 43) == 401


def test_valid_key_as_bearer(client: TestClient, seed: Seeder) -> None:
    _, key = seed.key()
    assert chat(client, authorization=f"Bearer {key}") == 200


def test_valid_key_as_x_api_key(client: TestClient, seed: Seeder) -> None:
    _, key = seed.key()
    assert chat(client, **{"x-api-key": key}) == 200


def test_revoked_key_is_401(client: TestClient, seed: Seeder) -> None:
    key_id, key = seed.key()
    seed.revoke(key_id)
    assert chat(client, authorization=f"Bearer {key}") == 401


def test_expired_key_is_401(client: TestClient, seed: Seeder) -> None:
    _, key = seed.key(expires_at=datetime.now(UTC) - timedelta(minutes=1))
    assert chat(client, authorization=f"Bearer {key}") == 401


def test_key_without_chat_scope_is_403(client: TestClient, seed: Seeder) -> None:
    _, key = seed.key(scopes=["embeddings"])
    response = client.post(
        "/v1/chat/completions", json=CHAT, headers={"authorization": f"Bearer {key}"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "insufficient_scope"


def test_healthz_is_public(client: TestClient) -> None:
    assert client.get("/healthz").status_code == 200
