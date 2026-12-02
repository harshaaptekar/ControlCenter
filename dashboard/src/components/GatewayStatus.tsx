import { useEffect, useState } from 'react'
import { api, type Health } from '../api/client'

type State =
  | { kind: 'loading' }
  | { kind: 'up'; health: Health }
  | { kind: 'down'; message: string }

export function GatewayStatus() {
  const [state, setState] = useState<State>({ kind: 'loading' })

  useEffect(() => {
    api
      .health()
      .then((health) => setState({ kind: 'up', health }))
      .catch((error: unknown) =>
        setState({ kind: 'down', message: error instanceof Error ? error.message : 'Unknown error' }),
      )
  }, [])

  return (
    <section className="card">
      <h2>Gateway status</h2>
      {state.kind === 'loading' && <p>Checking…</p>}
      {state.kind === 'up' && (
        <p className="ok">
          ● Up — {state.health.service} ({state.health.environment})
        </p>
      )}
      {state.kind === 'down' && <p className="down">● Down — {state.message}</p>}
    </section>
  )
}
