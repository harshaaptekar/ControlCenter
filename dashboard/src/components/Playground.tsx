import { useState, type FormEvent } from 'react'
import { api, ApiError, type Usage } from '../api/client'

const DEFAULT_MODEL = 'gemini-3.5-flash-lite'
const KEY_STORAGE = 'cc.playground.apiKey'

// Dev convenience only: remembers the key in this browser. The real dashboard will use a
// login session instead of handling raw API keys.
function loadKey(): string {
  try {
    return localStorage.getItem(KEY_STORAGE) ?? ''
  } catch {
    return ''
  }
}

function saveKey(key: string): void {
  try {
    localStorage.setItem(KEY_STORAGE, key)
  } catch {
    // Storage blocked (private mode etc.): the key just won't be remembered.
  }
}

export function Playground() {
  const [apiKey, setApiKey] = useState(loadKey)
  const [model, setModel] = useState(DEFAULT_MODEL)
  const [prompt, setPrompt] = useState('Explain an LLM gateway in two sentences.')
  const [answer, setAnswer] = useState('')
  const [usage, setUsage] = useState<Usage | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function send(event: FormEvent) {
    event.preventDefault()
    setAnswer('')
    setUsage(null)
    setError(null)
    setBusy(true)
    try {
      for await (const chunk of api.chatStream(apiKey.trim(), model, prompt)) {
        if (chunk.kind === 'delta') setAnswer((text) => text + chunk.text)
        else setUsage(chunk.usage)
      }
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>Playground</h2>
      <form className="playground" onSubmit={send}>
        <label>
          API key
          <input
            type="password"
            placeholder="cc_… (create one with: make key APP=demo)"
            value={apiKey}
            onChange={(e) => {
              setApiKey(e.target.value)
              saveKey(e.target.value)
            }}
          />
        </label>
        <label>
          Model
          <input value={model} onChange={(e) => setModel(e.target.value)} />
        </label>
        <label>
          Prompt
          <textarea rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} />
        </label>
        <button type="submit" disabled={busy || !prompt.trim() || !apiKey.trim()}>
          {busy ? 'Streaming…' : 'Send'}
        </button>
      </form>

      {answer && <pre className="answer">{answer}</pre>}
      {usage && (
        <p className="muted">
          Tokens — in: {usage.prompt_tokens}, out: {usage.completion_tokens}, total:{' '}
          {usage.total_tokens}
        </p>
      )}
      {error && <p className="down">{error}</p>}
    </section>
  )
}
