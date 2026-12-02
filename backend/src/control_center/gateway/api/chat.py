from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from control_center.gateway.auth.authenticator import AuthContext
from control_center.gateway.auth.dependencies import require_scope
from control_center.gateway.domain.models import InternalChunk
from control_center.gateway.providers.registry import ProviderRegistry
from control_center.gateway.translation.openai import OpenAIStreamEncoder, OpenAITranslator
from control_center.gateway.translation.openai_schemas import ChatCompletion, ChatCompletionRequest
from control_center.shared.db.models import Scope

router = APIRouter(prefix="/v1", tags=["openai-compatible"])
translator = OpenAITranslator()

SSE_HEADERS = {
    "cache-control": "no-cache",
    "x-accel-buffering": "no",  # tell proxies (nginx etc.) not to buffer the stream
}


def get_registry(request: Request) -> ProviderRegistry:
    registry: ProviderRegistry = request.app.state.registry
    return registry


@router.post("/chat/completions", response_model=None)
async def chat_completions(
    body: ChatCompletionRequest,
    registry: Annotated[ProviderRegistry, Depends(get_registry)],
    auth: Annotated[AuthContext, Depends(require_scope(Scope.CHAT))],
) -> ChatCompletion | StreamingResponse:
    request = translator.to_internal(body)
    provider = registry.resolve(request.model)

    if not body.stream:
        return translator.to_completion(await provider.complete(request))

    chunks = await _prime(provider.stream(request))
    include_usage = bool(body.stream_options and body.stream_options.include_usage)
    encoder = OpenAIStreamEncoder(model=request.model, include_usage=include_usage)
    return StreamingResponse(
        encoder.encode(chunks), media_type="text/event-stream", headers=SSE_HEADERS
    )


async def _prime(stream: AsyncIterator[InternalChunk]) -> AsyncIterator[InternalChunk]:
    """Wait for the first chunk before sending any bytes.

    Once a streaming response starts, the 200 status is already sent. Pulling the first
    chunk here means early provider failures (bad model, rate limit, auth) still become
    normal HTTP errors with the right status code.
    """
    first = await anext(stream, None)

    async def replay() -> AsyncIterator[InternalChunk]:
        if first is not None:
            yield first
        async for chunk in stream:
            yield chunk

    return replay()
