import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'

type AgentStatus = Awaited<ReturnType<typeof api.agentStatus>>

export function AgentPage() {
  const [status, setStatus] = useState<AgentStatus | null>(null)
  const [jobUrl, setJobUrl] = useState('')
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  const refresh = useCallback(() => {
    api
      .agentStatus()
      .then(setStatus)
      .catch((e) => setMsg({ type: 'error', text: String(e) }))
  }, [])

  useEffect(() => {
    refresh()
    const id = window.setInterval(refresh, 3000)
    return () => window.clearInterval(id)
  }, [refresh])

  async function setKill(enable: boolean) {
    try {
      await api.agentKill(enable)
      refresh()
      setMsg({
        type: 'success',
        text: enable ? 'Kill switch ON — queue cleared.' : 'Kill switch cleared.',
      })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  async function runDryApply() {
    setMsg(null)
    try {
      await api.queueEasyApply(jobUrl.trim() || undefined)
      setMsg({
        type: 'success',
        text: 'Queued Easy Apply dry-run. Focus a LinkedIn tab with the extension loaded.',
      })
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  async function observe() {
    await api.enqueueAgent('observe')
    refresh()
    setMsg({ type: 'success', text: 'Observe command queued.' })
  }

  return (
    <section>
      <div className="page-hero">
        <div>
          <h2>Browser agent</h2>
          <p>
            Extension polls the command queue and runs DOM actions on your logged-in LinkedIn tab.
            Dry-run never clicks final Submit.
          </p>
        </div>
        <div className="actions">
          <button className="btn" onClick={refresh}>
            Refresh
          </button>
          <button className="btn" onClick={observe}>
            Observe tab
          </button>
          <button className="btn" onClick={() => setKill(false)}>
            Clear kill
          </button>
          <button className="btn primary" onClick={() => setKill(true)}>
            Kill switch
          </button>
        </div>
      </div>

      <div className="grid-3" style={{ marginBottom: '1rem' }}>
        <div className="panel stat-card">
          <div className="label">Extension</div>
          <div className="value">{status?.extension_connected ? 'seen' : 'waiting'}</div>
          <div className="sub">{status?.last_seen || 'Open LinkedIn after reloading the extension'}</div>
        </div>
        <div className="panel stat-card">
          <div className="label">Queue</div>
          <div className="value">{status?.queue_length ?? 0}</div>
          <div className="sub">
            inflight: {status?.inflight ? 'yes' : 'no'} · dry-run {status?.dry_run ? 'ON' : 'OFF'}
          </div>
        </div>
        <div className="panel stat-card">
          <div className="label">Kill switch</div>
          <div className="value">{status?.kill_switch ? 'ON' : 'off'}</div>
          <div className="sub">{status?.control || 'chrome_extension_dom'}</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <h3>Queue Easy Apply (dry-run)</h3>
            <span className="hint">extension must be v0.3.0+</span>
          </div>
          <div className="toast" style={{ marginTop: 0, marginBottom: '0.85rem' }}>
            If commands stay queued with empty history: open <code>chrome://extensions</code>,
            click <strong>Reload</strong> on Apply Control Agent, then refresh the LinkedIn tab.
            v0.3 moves the command poller into the background worker.
          </div>
          <div className="field">
            <label>Optional LinkedIn job URL</label>
            <input
              placeholder="https://www.linkedin.com/jobs/view/…"
              value={jobUrl}
              onChange={(e) => setJobUrl(e.target.value)}
            />
          </div>
          <div className="actions">
            <button className="btn primary" onClick={runDryApply}>
              Run dry-run on current / URL
            </button>
          </div>
          <div className="divider" />
          <ol style={{ margin: 0, paddingLeft: '1.15rem', color: 'var(--text-secondary)', lineHeight: 1.7 }}>
            <li>
              Chrome → Extensions → reload <strong>Apply Control Agent</strong>
            </li>
            <li>Open a LinkedIn job with Easy Apply</li>
            <li>Click Run dry-run (or Queue apply from Jobs)</li>
            <li>Watch events — stops before Submit while dry-run is ON</li>
          </ol>
        </div>
        <div className="panel">
          <div className="panel-header">
            <h3>Live feed</h3>
            <span className="hint">page + events + history</span>
          </div>
          <div className="mono">
            {JSON.stringify(
              {
                last_page: status?.last_page,
                inflight: status?.inflight,
                history: status?.history || [],
                events: status?.events || [],
              },
              null,
              2,
            )}
          </div>
        </div>
      </div>

      {msg && <div className={`toast ${msg.type}`}>{msg.text}</div>}
    </section>
  )
}
