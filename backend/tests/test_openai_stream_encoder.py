import json
from collections.abc import AsyncIterator

from control_center.gateway.domain.models import InternalChunk
from control_center.gateway.translation.openai import OpenAIStreamEncoder
from control_center.shared.errors import ProviderTimeoutError


async def test_mid_stream_failure_is_reported_in_band() -> None:
    async def chunks() -> AsyncIterator[InternalChunk]:
        yield InternalChunk(delta="Hel")
        raise ProviderTimeoutError("gemini: request timed out.")

    events = [e async for e in OpenAIStreamEncoder("m", include_usage=True).encode(chunks())]

    last = json.loads(events[-1].removeprefix("data: "))
    assert last == {"error": {"code": "provider_timeout", "message": "gemini: request timed out."}}
    assert "data: [DONE]\n\n" not in events  # no DONE: the client must see the stream failed
