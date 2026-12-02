// One place for all HTTP calls from the dashboard. Pages never call fetch() directly.
import { readSse } from './sse'

export interface ApiErrorBody {
  error: { code: string; message: string; request_id?: string | null }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null

  constructor(status: number, body: ApiErrorBody['error']) {
    super(body.message)
    this.status = status
    this.code = body.code
    this.requestId = body.request_id ?? null
  }
}

export interface Health {
  status: string
  service: string
  environment: string
}

export interface Usage {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

export type ChatEvent = { kind: 'delta'; text: string } | { kind: 'usage'; usage: Usage }

interface ChunkPayload {
  choices: { delta: { content?: string } }[]
  usage?: Usage
  error?: ApiErrorBody['error']
}

export class ApiClient {
  private readonly baseUrl: string

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl
  }

  health(): Promise<Health> {
    return this.request<Health>('/healthz')
  }

  /** Streams a chat completion; yields text pieces as they arrive, then usage. */
  async *chatStream(apiKey: string, model: string, prompt: string): AsyncGenerator<ChatEvent> {
    const response = await fetch(`${this.baseUrl}/v1/chat/completions`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Bearer ${apiKey}` },
      body: JSON.stringify({
        model,
        messages: [{ role: 'user', content: prompt }],
        stream: true,
        stream_options: { include_usage: true },
      }),
    })
    if (!response.ok || !response.body) await this.throwFrom(response)

    for await (const data of readSse(response.body!)) {
      if (data === '[DONE]') return
      const chunk = JSON.parse(data) as ChunkPayload
      if (chunk.error) throw new ApiError(502, chunk.error)
      const text = chunk.choices[0]?.delta.content
      if (text) yield { kind: 'delta', text }
      if (chunk.usage) yield { kind: 'usage', usage: chunk.usage }
    }
  }

  private async request<T>(path: string): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`)
    if (!response.ok) await this.throwFrom(response)
    return (await response.json()) as T
  }

  private async throwFrom(response: Response): Promise<never> {
    const body = (await response.json().catch(() => null)) as ApiErrorBody | null
    throw new ApiError(
      response.status,
      body?.error ?? { code: 'http_error', message: `HTTP ${response.status}` },
    )
  }
}

export const api = new ApiClient(import.meta.env.VITE_API_BASE_URL ?? '/api')
