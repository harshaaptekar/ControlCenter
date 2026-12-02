"""Google Gemini over its REST API (v1beta generateContent / streamGenerateContent).

We call the REST API with our own shared httpx client instead of Google's SDK:
one connection pool for every provider, full control of timeouts, and easy faking in tests.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from control_center.gateway.domain.models import (
    FinishReason,
    InternalChunk,
    InternalRequest,
    InternalResponse,
    Role,
    Usage,
)
from control_center.gateway.providers.base import Provider
from control_center.gateway.providers.http_errors import (
    raise_for_provider_status,
    translate_transport_errors,
)

JsonDict = dict[str, Any]

_FINISH_REASONS = {
    "STOP": FinishReason.STOP,
    "MAX_TOKENS": FinishReason.LENGTH,
    "SAFETY": FinishReason.CONTENT_FILTER,
    "RECITATION": FinishReason.CONTENT_FILTER,
    "BLOCKLIST": FinishReason.CONTENT_FILTER,
    "PROHIBITED_CONTENT": FinishReason.CONTENT_FILTER,
    "SPII": FinishReason.CONTENT_FILTER,
}


class GeminiProvider(Provider):
    name = "gemini"
    DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self, http: httpx.AsyncClient, api_key: str, base_url: str = DEFAULT_BASE_URL
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._base_url = base_url

    def handles(self, model: str) -> bool:
        return model.startswith("gemini-")

    async def complete(self, request: InternalRequest) -> InternalResponse:
        async with translate_transport_errors(self.name):
            response = await self._http.post(
                self._url(request.model, "generateContent"),
                json=self._build_body(request),
                headers=self._headers(),
            )
        raise_for_provider_status(self.name, response.status_code, response.text)
        data: JsonDict = response.json()
        return InternalResponse(
            model=request.model,
            content=self._text(data),
            finish_reason=self._finish_reason(data) or FinishReason.STOP,
            usage=self._usage(data),
        )

    async def stream(self, request: InternalRequest) -> AsyncIterator[InternalChunk]:
        async with (
            translate_transport_errors(self.name),
            self._http.stream(
                "POST",
                self._url(request.model, "streamGenerateContent"),
                params={"alt": "sse"},
                json=self._build_body(request),
                headers=self._headers(),
            ) as response,
        ):
            if response.is_error:
                await response.aread()
                raise_for_provider_status(self.name, response.status_code, response.text)
            async for line in response.aiter_lines():
                if line.startswith("data:"):
                    data: JsonDict = json.loads(line.removeprefix("data:"))
                    yield InternalChunk(
                        delta=self._text(data),
                        finish_reason=self._finish_reason(data),
                        usage=self._usage(data) if "usageMetadata" in data else None,
                    )

    # ---- request building ----

    def _url(self, model: str, method: str) -> str:
        return f"{self._base_url}/models/{model}:{method}"

    def _headers(self) -> dict[str, str]:
        # Header, not ?key= query param, so the key never lands in URL logs.
        return {"x-goog-api-key": self._api_key}

    @staticmethod
    def _build_body(request: InternalRequest) -> JsonDict:
        system = [m.content for m in request.messages if m.role is Role.SYSTEM]
        contents = [
            {
                "role": "model" if m.role is Role.ASSISTANT else "user",
                "parts": [{"text": m.content}],
            }
            for m in request.messages
            if m.role is not Role.SYSTEM
        ]
        params = request.params
        config = {
            "temperature": params.temperature,
            "topP": params.top_p,
            "maxOutputTokens": params.max_tokens,
            "stopSequences": list(params.stop) or None,
        }
        body: JsonDict = {"contents": contents}
        if system:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system)}]}
        if generation_config := {k: v for k, v in config.items() if v is not None}:
            body["generationConfig"] = generation_config
        return body

    # ---- response parsing ----

    @staticmethod
    def _first_candidate(data: JsonDict) -> JsonDict:
        candidates: list[JsonDict] = data.get("candidates") or [{}]
        return candidates[0]

    def _text(self, data: JsonDict) -> str:
        parts: list[JsonDict] = self._first_candidate(data).get("content", {}).get("parts", [])
        # Skip "thought" parts: reasoning summaries are not part of the answer.
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    def _finish_reason(self, data: JsonDict) -> FinishReason | None:
        if data.get("promptFeedback", {}).get("blockReason"):
            return FinishReason.CONTENT_FILTER
        raw = self._first_candidate(data).get("finishReason")
        return _FINISH_REASONS.get(raw, FinishReason.STOP) if raw else None

    @staticmethod
    def _usage(data: JsonDict) -> Usage:
        meta: JsonDict = data.get("usageMetadata", {})
        reasoning = meta.get("thoughtsTokenCount", 0)
        return Usage(
            input_tokens=meta.get("promptTokenCount", 0),
            output_tokens=meta.get("candidatesTokenCount", 0) + reasoning,
            cached_tokens=meta.get("cachedContentTokenCount", 0),
            reasoning_tokens=reasoning,
        )
