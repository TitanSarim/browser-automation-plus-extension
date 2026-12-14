import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'

type Status = Awaited<ReturnType<typeof api.ragStatus>>

export function RagPage() {
  const [status, setStatus] = useState<Status | null>(null)
  const [question, setQuestion] = useState(
    'How many years of experience do you have with .NET?',
  )
  const [answer, setAnswer] = useState('')
  const [sources, setSources] = useState<string>('')
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState<'ingest' | 'answer' | null>(null)

  const refresh = useCallback(() => {
    api
      .ragStatus()
      .then(setStatus)
      .catch((e) => setMsg({ type: 'error', text: String(e) }))
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  async function ingest() {
    setBusy('ingest')
    setMsg(null)
    try {
      const res = await api.ragIngest()
      setStatus({
        ok: true,
        path: '',
        embedding: res.embedding,
        collections: res.totals,
        total_chunks: Object.values(res.totals).reduce((a, b) => a + b, 0),
        top_k: 6,
      })
      refresh()
      setMsg({
        type: 'success',
        text: `Ingested profile/answers/policies. Chunks: ${JSON.stringify(res.upserted)}`,
      })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(null)
    }
  }

  async function ask() {
    setBusy('answer')
    setMsg(null)
    setAnswer('')
    setSources('')
    try {
      const res = await api.ragAnswer(question)
      if (!res.ok) {
        setMsg({ type: 'error', text: res.error || 'Answer failed' })
        return
      }
      setAnswer(res.answer || '')
      setSources(
        (res.sources || [])
          .map((s, i) => `${i + 1}. [${s.collection}] ${s.document.slice(0, 180)}…`)
          .join('\n\n'),
      )
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(null)
    }
  }

  const collections = status?.collections || {}

  return (
    <section>
      <div className="page-hero">
        <div>
          <h2>Knowledge base</h2>
          <p>
            Chroma RAG grounds Ollama on your profile, answer bank, and hard policies — so Easy
            Apply answers stay truthful.
          </p>
        </div>
        <div className="actions">
          <button className="btn" onClick={refresh}>
            Refresh
          </button>
          <button className="btn primary" onClick={ingest} disabled={busy !== null}>
            {busy === 'ingest' ? 'Ingesting…' : 'Ingest now'}
          </button>
        </div>
      </div>

      <div className="grid-3" style={{ marginBottom: '1rem' }}>
        <div className="panel stat-card">
          <div className="label">Total chunks</div>
          <div className="value">{status?.total_chunks ?? '—'}</div>
          <div className="sub">{status?.embedding || 'embedding…'}</div>
        </div>
        <div className="panel stat-card">
          <div className="label">Profile + answers</div>
          <div className="value">
            {(collections.profile || 0) + (collections.answers || 0)}
          </div>
          <div className="sub">
            profile {collections.profile || 0} · answers {collections.answers || 0}
          </div>
        </div>
        <div className="panel stat-card">
          <div className="label">Policies + apps</div>
          <div className="value">
            {(collections.policies || 0) + (collections.applications || 0)}
          </div>
          <div className="sub">
            policies {collections.policies || 0} · apps {collections.applications || 0}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <h3>Grounded smoke test</h3>
            <span className="hint">/api/rag/answer</span>
          </div>
          <div className="field">
            <label>Easy Apply style question</label>
            <textarea value={question} onChange={(e) => setQuestion(e.target.value)} />
          </div>
          <button className="btn primary" onClick={ask} disabled={busy !== null || !question.trim()}>
            {busy === 'answer' ? 'Asking model…' : 'Answer from RAG'}
          </button>
          {answer && (
            <>
              <div className="divider" />
              <div className="panel-header">
                <h3>Model answer</h3>
              </div>
              <div className="mono">{answer}</div>
            </>
          )}
        </div>
        <div className="panel">
          <div className="panel-header">
            <h3>Retrieved sources</h3>
            <span className="hint">Top chunks</span>
          </div>
          <div className="mono">{sources || 'Run a question to see retrieved context.'}</div>
        </div>
      </div>

      {msg && <div className={`toast ${msg.type}`}>{msg.text}</div>}
    </section>
  )
}
