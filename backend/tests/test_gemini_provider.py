import httpx
import pytest

from control_center.gateway.domain.models import (
    FinishReason,
    GenerationParams,
    InternalRequest,
    Message,
    Role,
    Usage,
)
from control_center.gateway.providers.gemini import GeminiProvider
from control_center.shared.errors import ProviderError, ProviderTimeoutError, RateLimitError
from tests.fakes import FakeGemini

REQUEST = InternalRequest(
    model="gemini-test",
    messages=(
        Message(Role.SYSTEM, "Be brief."),
        Message(Role.USER, "Hi"),
        Message(Role.ASSISTANT, "Hello"),
        Message(Role.USER, "How are you?"),
    ),
    params=GenerationParams(temperature=0.2, max_tokens=50, stop=("END",)),
)


@pytest.fixture
def fake() -> FakeGemini:
    return FakeGemini()


@pytest.fixture
async def provider(fake: FakeGemini) -> GeminiProvider:
    return GeminiProvider(httpx.AsyncClient(transport=fake.transport), api_key="test-key")


async def test_builds_gemini_request(provider: GeminiProvider, fake: FakeGemini) -> None:
    await provider.complete(REQUEST)

    sent = fake.requests[-1]
    assert sent.url.path == "/v1beta/models/gemini-test:generateContent"
    assert sent.headers["x-goog-api-key"] == "test-key"
    assert "key" not in sent.url.params  # never in the URL
    assert fake.last_body == {
        "systemInstruction": {"parts": [{"text": "Be brief."}]},
        "contents": [
            {"role": "user", "parts": [{"text": "Hi"}]},
            {"role": "model", "parts": [{"text": "Hello"}]},
            {"role": "user", "parts": [{"text": "How are you?"}]},
        ],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 50, "stopSequences": ["END"]},
    }


async def test_parses_answer_and_counts_reasoning_as_output(provider: GeminiProvider) -> None:
    response = await provider.complete(REQUEST)

    assert response.content == "Hello there!"  # thought part skipped
    assert response.finish_reason is FinishReason.STOP
    assert response.usage == Usage(
        input_tokens=12, output_tokens=23, cached_tokens=4, reasoning_tokens=20
    )


async def test_streams_chunks_with_final_usage(provider: GeminiProvider) -> None:
    chunks = [chunk async for chunk in provider.stream(REQUEST)]

    assert "".join(c.delta for c in chunks) == "Hello!"
    assert chunks[-1].finish_reason is FinishReason.LENGTH
    assert chunks[-1].usage == Usage(input_tokens=5, output_tokens=2)


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(429, RateLimitError), (500, ProviderError), (403, ProviderError)],
)
async def test_maps_vendor_errors(
    provider: GeminiProvider, fake: FakeGemini, status: int, error_type: type[Exception]
) -> None:
    fake.fail_with = (status, "nope")
    with pytest.raises(error_type):
        await provider.complete(REQUEST)


async def test_auth_failure_does_not_echo_vendor_message(
    provider: GeminiProvider, fake: FakeGemini
) -> None:
    fake.fail_with = (403, "API key AIza-secret is invalid")
    with pytest.raises(ProviderError) as info:
        await provider.complete(REQUEST)
    assert "AIza" not in info.value.message


async def test_timeout_becomes_provider_timeout() -> None:
    def slow(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    provider = GeminiProvider(httpx.AsyncClient(transport=httpx.MockTransport(slow)), "k")
    with pytest.raises(ProviderTimeoutError):
        await provider.complete(REQUEST)
