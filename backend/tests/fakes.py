"""A fake Gemini API for tests. Plugged in via httpx.MockTransport, so no network is used."""

import json
from typing import Any

import httpx

GEMINI_ANSWER = {
    "candidates": [
        {
            "content": {
                "role": "model",
                "parts": [{"text": "thinking...", "thought": True}, {"text": "Hello there!"}],
            },
            "finishReason": "STOP",
        }
    ],
    "usageMetadata": {
        "promptTokenCount": 12,
        "candidatesTokenCount": 3,
        "thoughtsTokenCount": 20,
        "cachedContentTokenCount": 4,
        "totalTokenCount": 35,
    },
}

GEMINI_STREAM = [
    {"candidates": [{"content": {"parts": [{"text": "Hel"}]}}]},
    {
        "candidates": [{"content": {"parts": [{"text": "lo!"}]}}],
        "usageMetadata": {"promptTokenCount": 5},
    },
    {
        "candidates": [{"content": {"parts": [{"text": ""}]}, "finishReason": "MAX_TOKENS"}],
        "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2, "totalTokenCount": 7},
    },
]


class FakeGemini:
    """Records requests; replies with canned answers, or an error if `fail_with` is set."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.fail_with: tuple[int, str] | None = None

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    @property
    def last_body(self) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.requests[-1].content)
        return body

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail_with:
            status, message = self.fail_with
            return httpx.Response(status, json={"error": {"code": status, "message": message}})
        if request.url.path.endswith(":streamGenerateContent"):
            sse = "".join(f"data: {json.dumps(event)}\r\n\r\n" for event in GEMINI_STREAM)
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json=GEMINI_ANSWER)
