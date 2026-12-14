import { useState } from 'react'
import { api, type Health } from '../api'

export function OverviewPage({ health }: { health: Health | null }) {
  const [reply, setReply] = useState('')
  const [busy, setBusy] = useState(false)

  async function pingModel() {
    setBusy(true)
    setReply('')
    try {
      const res = await api.testOllama(
        'Reply with one short sentence confirming you are online for Apply Control.',
      )
      setReply(res.ok ? res.reply || '(empty reply)' : res.error || 'Request failed')
    } catch (err) {
      setReply(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <div className="page-hero">
        <div>
          <h2>Command center</h2>
          <p>
            Local Ollama brain, Neon-backed Job module, and Chrome extension DOM control —
            dry-run until you promote to live.
          </p>
        </div>
        <button className="btn primary" onClick={pingModel} disabled={busy}>
          {busy ? 'Pinging model…' : 'Test Ollama'}
        </button>
      </div>

      <div className="grid-3" style={{ marginBottom: '1rem' }}>
        <div className="panel stat-card">
          <div className="label">Platform</div>
          <div className="value">{health?.status || '…'}</div>
          <div className="sub">API health aggregate</div>
        </div>
        <div className="panel stat-card">
          <div className="label">Database</div>
          <div className="value">{health?.database?.ok ? 'connected' : 'down'}</div>
          <div className="sub">{health?.database?.error || 'jam_* tables on Neon'}</div>
        </div>
        <div className="panel stat-card">
          <div className="label">Local model</div>
          <div className="value">{health?.ollama?.model_present ? 'ready' : 'missing'}</div>
          <div className="sub">{health?.ollama?.model || 'mimo-v2.6:9b-q4_K_M'}</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <h3>Model reply</h3>
            <span className="hint">Smoke check via /api/ollama/test</span>
          </div>
          <div className="mono">{reply || 'Run a smoke test to confirm the local model responds.'}</div>
        </div>
        <div className="panel">
          <div className="panel-header">
            <h3>Roadmap on this module</h3>
            <span className="hint">Job first</span>
          </div>
          <ul style={{ margin: 0, paddingLeft: '1.1rem', color: 'var(--text-secondary)', lineHeight: 1.7 }}>
            <li>Phase 0 scaffold — complete</li>
            <li>RAG knowledge base — live (ingest + grounded answers)</li>
            <li>Chrome extension scaffold — load unpacked from /extension</li>
            <li>Next: discovery/ranking + Easy Apply DOM steps</li>
          </ul>
        </div>
      </div>
    </section>
  )
}
