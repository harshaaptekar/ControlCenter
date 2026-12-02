# Control Center

> One front door for every AI call your apps make: route to the right model, control cost, survive outages, see everything, and run untrusted code safely.

Apps call **one API**. Control Center picks the model, caches repeat answers, enforces budgets, fails over when a provider is down, records every call so you can search and debug it, runs quality tests on every pull request, and gives agents a safe sandbox to run code.

**Status:** 🚧 Milestone 1 (Gateway MVP) in progress — Step 2 of 5 done: OpenAI-compatible chat endpoint with streaming, Gemini provider.

## Architecture (target)

```mermaid
flowchart LR
    subgraph Clients
        A[DocMate]
        B[TaskMate]
        C[Any OpenAI / Anthropic SDK]
    end
    D[Dashboard<br/>React]

    A & B & C --> G[Gateway<br/>FastAPI]
    D --> CA[Control API<br/>FastAPI]

    G --> V[(Valkey<br/>limits · cache · breaker)]
    G --> P[LLM providers<br/>Gemini · OpenAI · Anthropic · Bedrock]
    G -- usage events --> Q[[Queue]]
    Q --> W[Worker]
    W --> PG[(Postgres<br/>traces · rollups · evals)]
    W --> S3[(Object storage<br/>payloads)]
    CA --> PG
```

Locally everything runs in Docker. On AWS the same image runs on Lambda (see `docs/` as it grows).

## Quickstart

Needs: Docker, [uv](https://docs.astral.sh/uv/), Node 22+.

```bash
git clone https://github.com/<you>/control-center && cd control-center
cp .env.example .env          # add GEMINI_API_KEY
docker compose up --build     # or: make up
```

| URL | What |
|---|---|
| http://localhost:5173 | Dashboard |
| http://localhost:8000/healthz | Gateway health |
| http://localhost:8000/docs | OpenAPI docs |

### Call it like OpenAI

Any OpenAI SDK works by changing only the base URL:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="unused-for-now")
stream = client.chat.completions.create(
    model="gemini-3.5-flash-lite",
    messages=[{"role": "user", "content": "Hello!"}],
    stream=True,
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="")
```

Or with curl:

```bash
curl -N http://localhost:8000/v1/chat/completions -H 'content-type: application/json' \
  -d '{"model":"gemini-3.5-flash-lite","messages":[{"role":"user","content":"Hello!"}],"stream":true}'
```

Supported today: `model` (any `gemini-*`), `messages` (system/developer/user/assistant, text),
`stream`, `stream_options.include_usage`, `temperature`, `top_p`, `max_tokens` /
`max_completion_tokens`, `stop`. Unsupported features (`tools`, `n > 1`) are rejected with a
clear error instead of being silently ignored.

### How a chat request flows

```mermaid
flowchart LR
    C[Client<br/>OpenAI format] --> R[chat route]
    R --> T[OpenAITranslator<br/>to internal format]
    T --> REG[ProviderRegistry<br/>model → provider]
    REG --> P[GeminiProvider<br/>internal → Gemini REST]
    P --> G[(Gemini API)]
    G -- chunks --> P
    P -- InternalChunk --> E[OpenAIStreamEncoder<br/>internal → OpenAI SSE]
    E --> C
```

Every vendor is translated to one internal format (`gateway/domain/models.py`), so adding a
provider means adding one `Provider` subclass.

### Run without Docker for the app code (faster reloads)

```bash
make setup                        # install deps, create .env
docker compose up postgres valkey # only the data stores
make dev-api                      # terminal 1: gateway on :8000
make dev-dashboard                # terminal 2: dashboard on :5173
```

## Repository layout

```
backend/
  src/control_center/
    gateway/            # data plane: the API apps call
      api/              # routes: health, chat (/v1/chat/completions)
      domain/           # internal request/response format (vendor-neutral)
      providers/        # Provider (ABC) → GeminiProvider; ProviderRegistry
      translation/      # OpenAI wire format ⇄ internal format, SSE encoder
      middleware/       # RequestId, ErrorHandler
      app.py            # create_app() factory, shared HTTP client
    shared/             # code used by every service
      config.py         # typed settings from env vars
      errors.py         # one JSON error format
      request_context.py
  tests/
dashboard/              # React + TypeScript + Vite
  src/api/client.ts     # the only place that calls the backend
  src/components/       # GatewayStatus, Playground (live streaming demo)
docker-compose.yml  Makefile  .env.example
```

## Conventions

- **One error format** everywhere: `{"error": {"code", "message", "request_id"}}`.
- Every response carries an `x-request-id` header (callers may send their own).
- Middleware is pure ASGI, so streaming responses are never buffered.
- Streaming waits for the provider's first chunk before sending headers, so early provider
  errors (rate limit, bad model) still return proper HTTP status codes.
- Tests never call real providers: a fake Gemini (`tests/fakes.py`) plugs in via
  `httpx.MockTransport`, and the official OpenAI SDK is used as a contract test.
- Checks: `make check` runs ruff, mypy (strict), oxlint, tsc and pytest.

## Roadmap

| Milestone | Scope |
|---|---|
| **M1 – Gateway MVP** | OpenAI-compatible endpoint, Gemini provider, API keys, streaming, usage events → Postgres, basic dashboard |
| M2 – Control | Rate limits, budgets, aliases, fallback + circuit breaker, exact cache, alerts/webhooks |
| M3 – Smart | Semantic cache, difficulty routing, guardrails, Anthropic-compatible endpoint, search |
| M4 – Monitor & evals | OTLP ingest, trace waterfall, eval datasets/runs, GitHub Action |
| M5 – Sandboxes | Sandbox API, Docker (gVisor) and Lambda backends |
| M6 – Production | Terraform, CI/CD to AWS, browser sandbox, MCP gateway, load tests |
