"""Control Center's own request/response format.

Every vendor format (OpenAI, Anthropic, Gemini, ...) is translated to and from these
types. Routing, caching, limits and logging only ever see this one format, so adding
a vendor never touches them.
"""

from dataclasses import dataclass, field
from enum import StrEnum


class Role(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class FinishReason(StrEnum):
    STOP = "stop"
    LENGTH = "length"
    CONTENT_FILTER = "content_filter"


@dataclass(frozen=True, slots=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class GenerationParams:
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    stop: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class InternalRequest:
    model: str
    messages: tuple[Message, ...]
    params: GenerationParams = field(default_factory=GenerationParams)


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0  # includes reasoning tokens (they are billed as output)
    cached_tokens: int = 0  # part of input_tokens served from the provider's prompt cache
    reasoning_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class InternalResponse:
    model: str
    content: str
    finish_reason: FinishReason
    usage: Usage


@dataclass(frozen=True, slots=True)
class InternalChunk:
    """One piece of a streamed answer. Any field may be empty in a given chunk."""

    delta: str = ""
    finish_reason: FinishReason | None = None
    usage: Usage | None = None
