import { GatewayStatus } from './components/GatewayStatus'
import { Playground } from './components/Playground'

export default function App() {
  return (
    <main className="page">
      <h1>Control Center</h1>
      <p className="tagline">One front door for every AI call your apps make.</p>
      <GatewayStatus />
      <Playground />
    </main>
  )
}
