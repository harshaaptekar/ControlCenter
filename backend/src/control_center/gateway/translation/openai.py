"""OpenAI wire format <-> internal format."""

import json
import time
import uuid
from collections.abc import AsyncIterator

from control_center.gateway.domain.models import (
    GenerationParams,
    InternalChunk,
    InternalRequest,
    InternalResponse,
    Message,
    Role,
    Usage,
)
from control_center.gateway.translation.openai_schemas import (
    ChatCompletion,
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatMessage,
    Choice,
    ChunkChoice,
    CompletionTokensDetails,
    CompletionUsage,
    Delta,
    PromptTokensDetails,
    ResponseMessage,
)
from control_center.shared.errors import AppError


class OpenAITranslator:
    """Stateless conversions for one request/response pair."""

    def to_internal(self, body: ChatCompletionRequest) -> InternalRequest:
        stop = (body.stop,) if isinstance(body.stop, str) else tuple(body.stop or ())
        return InternalRequest(
            model=body.model,
            messages=tuple(self._message(m) for m in body.messages),
            params=GenerationParams(
                temperature=body.temperature,
                top_p=body.top_p,
                max_tokens=body.max_completion_tokens or body.max_tokens,
                stop=stop,
            ),
        )

    def to_completion(self, response: InternalResponse) -> ChatCompletion:
        return ChatCompletion(
            id=new_completion_id(),
            created=int(time.time()),
            model=response.model,
            choices=[
                Choice(
                    message=ResponseMessage(content=response.content),
                    finish_reason=response.finish_reason,
                )
            ],
            usage=to_openai_usage(response.usage),
        )

    @staticmethod
    def _message(message: ChatMessage) -> Message:
        # OpenAI's newer "developer" role means the same as "system".
        role = Role.SYSTEM if message.role == "developer" else Role(message.role)
        content = (
            message.content
            if isinstance(message.content, str)
            else "".join(part.text for part in message.content)
        )
        return Message(role=role, content=content)


class OpenAIStreamEncoder:
    """Turns internal chunks into OpenAI-style Server-Sent Events.

    Order matches OpenAI: role chunk -> content chunks -> finish chunk ->
    optional usage chunk (empty choices) -> `data: [DONE]`.
    """

    def __init__(self, model: str, include_usage: bool) -> None:
        self._id = new_completion_id()
        self._created = int(time.time())
        self._model = model
        self._include_usage = include_usage

    async def encode(self, chunks: AsyncIterator[InternalChunk]) -> AsyncIterator[str]:
        usage = Usage()
        yield self._event([ChunkChoice(delta=Delta(role="assistant", content=""))])
        try:
            async for chunk in chunks:
                if chunk.usage:
                    usage = chunk.usage  # providers report running totals; keep the latest
                if chunk.delta or chunk.finish_reason:
                    delta = Delta(content=chunk.delta or None)
                    yield self._event([ChunkChoice(delta=delta, finish_reason=chunk.finish_reason)])
        except AppError as exc:
            # Headers (200) are already sent, so report the failure in-band, like OpenAI does.
            yield _sse({"error": {"code": exc.code, "message": exc.message}})
            return
        if self._include_usage:
            yield self._event([], usage=to_openai_usage(usage))
        yield "data: [DONE]\n\n"

    def _event(self, choices: list[ChunkChoice], usage: CompletionUsage | None = None) -> str:
        chunk = ChatCompletionChunk(
            id=self._id, created=self._created, model=self._model, choices=choices, usage=usage
        )
        return f"data: {chunk.model_dump_json(exclude_none=True)}\n\n"


def to_openai_usage(usage: Usage) -> CompletionUsage:
    return CompletionUsage(
        prompt_tokens=usage.input_tokens,
        completion_tokens=usage.output_tokens,
        total_tokens=usage.total_tokens,
        prompt_tokens_details=PromptTokensDetails(cached_tokens=usage.cached_tokens),
        completion_tokens_details=CompletionTokensDetails(reasoning_tokens=usage.reasoning_tokens),
    )


def new_completion_id() -> str:
    return f"chatcmpl-{uuid.uuid4().hex}"


def _sse(payload: object) -> str:
    return f"data: {json.dumps(payload)}\n\n"
