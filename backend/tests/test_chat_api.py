import json
from collections.abc import Iterator
from typing import Any

import openai
import pytest
from fastapi.testclient import TestClient

from control_center.gateway.app import create_app
from control_center.shared.config import Settings
from tests.conftest import Seeder
from tests.fakes import FakeGemini

MODEL = "gemini-test"
HELLO = {"model": MODEL, "messages": [{"role": "user", "content": "Hi"}]}


@pytest.fixture
def fake() -> FakeGemini:
    return FakeGemini()


@pytest.fixture
def api_key(seed: Seeder) -> str:
    return seed.key()[1]


@pytest.fixture
def client(fake: FakeGemini, settings: Settings, api_key: str) -> Iterator[TestClient]:
    app = create_app(settings, http_transport=fake.transport)
    with TestClient(app, headers={"authorization": f"Bearer {api_key}"}) as test_client:
        yield test_client


def sse_events(text: str) -> list[Any]:
    payloads = [
        line.removeprefix("data: ") for line in text.splitlines() if line.startswith("data: ")
    ]
    return [p if p == "[DONE]" else json.loads(p) for p in payloads]


def test_non_streaming_returns_openai_shape(client: TestClient) -> None:
    body = client.post("/v1/chat/completions", json=HELLO).json()

    assert body["object"] == "chat.completion"
    assert body["id"].startswith("chatcmpl-")
    assert body["choices"][0]["message"] == {"role": "assistant", "content": "Hello there!"}
    assert body["usage"]["completion_tokens_details"]["reasoning_tokens"] == 20


def test_streaming_sends_sse_in_openai_order(client: TestClient) -> None:
    payload = {**HELLO, "stream": True, "stream_options": {"include_usage": True}}
    response = client.post("/v1/chat/completions", json=payload)
    events = sse_events(response.text)

    assert response.headers["content-type"].startswith("text/event-stream")
    assert events[0]["choices"][0]["delta"]["role"] == "assistant"
    text = "".join(e["choices"][0]["delta"].get("content", "") for e in events[:-2])
    assert text == "Hello!"
    assert events[-3]["choices"][0]["finish_reason"] == "length"
    assert events[-2]["choices"] == [] and events[-2]["usage"]["total_tokens"] == 7
    assert events[-1] == "[DONE]"


def test_provider_error_before_stream_is_a_real_http_error(
    client: TestClient, fake: FakeGemini
) -> None:
    fake.fail_with = (429, "quota exceeded")
    response = client.post("/v1/chat/completions", json={**HELLO, "stream": True})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"


def test_unknown_model_is_404(client: TestClient) -> None:
    response = client.post("/v1/chat/completions", json={**HELLO, "model": "gpt-unknown"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "model_not_found"


def test_unsupported_features_are_rejected_not_ignored(client: TestClient) -> None:
    response = client.post("/v1/chat/completions", json={**HELLO, "tools": [{"type": "function"}]})
    assert response.status_code == 422
    assert "tools" in response.json()["error"]["message"]


def test_developer_role_and_content_parts_are_translated(
    client: TestClient, fake: FakeGemini
) -> None:
    messages = [
        {"role": "developer", "content": "Be brief."},
        {
            "role": "user",
            "content": [{"type": "text", "text": "Hi "}, {"type": "text", "text": "there"}],
        },
    ]
    client.post("/v1/chat/completions", json={"model": MODEL, "messages": messages})

    assert fake.last_body["systemInstruction"] == {"parts": [{"text": "Be brief."}]}
    assert fake.last_body["contents"][0]["parts"] == [{"text": "Hi there"}]


# ---- Contract tests: the real OpenAI SDK, pointed at Control Center ----


@pytest.fixture
def sdk(client: TestClient, api_key: str) -> openai.OpenAI:
    # TestClient is an httpx.Client, so the SDK talks to our app in-process.
    return openai.OpenAI(base_url="http://testserver/v1", api_key=api_key, http_client=client)


def test_openai_sdk_non_streaming(sdk: openai.OpenAI) -> None:
    completion = sdk.chat.completions.create(
        model=MODEL, messages=[{"role": "user", "content": "Hi"}]
    )
    assert completion.choices[0].message.content == "Hello there!"
    assert completion.usage is not None and completion.usage.prompt_tokens == 12


def test_openai_sdk_streaming(sdk: openai.OpenAI) -> None:
    stream = sdk.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Hi"}],
        stream=True,
        stream_options={"include_usage": True},
    )
    chunks = list(stream)
    text = "".join(c.choices[0].delta.content or "" for c in chunks if c.choices)
    assert text == "Hello!"
    assert chunks[-1].usage is not None and chunks[-1].usage.total_tokens == 7
