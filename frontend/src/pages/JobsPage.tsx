import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type JobRow } from '../api'

const SOURCE_FILTERS = [
  { id: 'linkedin', label: 'LinkedIn' },
  { id: 'li_google', label: 'LI Google' },
  { id: 'li_posts', label: 'LI Posts' },
  { id: 'indeed', label: 'Indeed' },
  { id: 'naukrigulf', label: 'Naukrigulf' },
  { id: 'bayt', label: 'Bayt.com' },
  { id: 'careers', label: 'Careers' },
] as const

const STATUS_TABS = [
  { id: 'all', label: 'All', statuses: [] as string[] },
  { id: 'new', label: 'New', statuses: ['new'] },
  { id: 'prepared', label: 'Prepared', statuses: ['prepared', 'dry_run_ready'] },
  { id: 'progress', label: 'In progress', statuses: ['queued', 'applying', 'connected', 'messaged'] },
  { id: 'applied', label: 'Applied', statuses: ['applied'] },
  { id: 'review', label: 'Needs attention', statuses: ['skipped', 'needs_review', 'failed'] },
] as const

type SourceId = (typeof SOURCE_FILTERS)[number]['id']
type StatusTabId = (typeof STATUS_TABS)[number]['id']

function statusPillClass(status: string): string {
  const s = (status || '').toLowerCase()
  if (s === 'applied') return 'ok'
  if (s === 'prepared' || s === 'queued' || s === 'connected' || s === 'messaged') return 'info'
  if (s === 'needs_review' || s === 'failed') return 'warn'
  if (s === 'skipped') return 'neutral'
  return 'neutral'
}

function statusLabel(status: string): string {
  const s = (status || '').toLowerCase()
  const map: Record<string, string> = {
    new: 'New',
    prepared: 'Prepared',
    queued: 'Queued',
    connected: 'Connected',
    messaged: 'Messaged',
    applied: 'Applied',
    needs_review: 'Needs review',
    failed: 'Failed',
    skipped: 'Skipped',
  }
  return map[s] || status || '—'
}

function openJobInNewTab(url: string, event?: { preventDefault(): void; stopPropagation(): void }) {
  event?.preventDefault()
  event?.stopPropagation()
  const href = (url || '').trim()
  if (!href) return
  const win = window.open(href, '_blank', 'noopener,noreferrer')
  if (win) win.opener = null
}

function openArtifact(jobId: number, kind: 'cv' | 'cover') {
  const win = window.open(
    `/api/jobs/${jobId}/${kind}`,
    '_blank',
    'noopener,noreferrer',
  )
  if (win) win.opener = null
}

export function JobsPage() {
  const [jobs, setJobs] = useState<JobRow[]>([])
  const [stats, setStats] = useState<{
    total: number
    by_source: Record<string, number>
    by_status: Record<string, number>
  } | null>(null)
  const [statusTab, setStatusTab] = useState<StatusTabId>('all')
  const [selected, setSelected] = useState<SourceId[]>([
    'linkedin',
    'li_google',
    'li_posts',
    'indeed',
    'naukrigulf',
    'bayt',
    'careers',
  ])
  const [progress, setProgress] = useState<{
    running: boolean
    message: string
    found: number
    added: number
    phase?: string
  } | null>(null)
  const [cycle, setCycle] = useState<{
    running: boolean
    message: string
    queued: number
    prepared: number
    dry_run: boolean
    last_run: string | null
  } | null>(null)
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [extOnline, setExtOnline] = useState<boolean | null>(null)
  const [dryRun, setDryRun] = useState(true)
  const [applying, setApplying] = useState(false)
  const [discoverUrl, setDiscoverUrl] = useState(
    'https://sa.indeed.com/jobs?q=developer&l=Saudi+Arabia',
  )
  const [showTools, setShowTools] = useState(false)
  const [markingApplied, setMarkingApplied] = useState<Set<number>>(() => new Set())

  const sourceParam = useMemo(
    () => (selected.length ? selected.join(',') : undefined),
    [selected],
  )

  const activeStatuses = useMemo(
    () => STATUS_TABS.find((t) => t.id === statusTab)?.statuses ?? [],
    [statusTab],
  )

  const filteredJobs = useMemo(() => {
    if (!activeStatuses.length) return jobs
    const wanted = new Set(activeStatuses)
    return jobs.filter((j) => wanted.has((j.status || '').toLowerCase()))
  }, [jobs, activeStatuses])

  const statusCounts = useMemo(() => {
    const by = stats?.by_status || {}
    const sum = (...keys: string[]) => keys.reduce((n, k) => n + (by[k] || 0), 0)
    return {
      all: stats?.total ?? 0,
      new: sum('new'),
      prepared: sum('prepared', 'dry_run_ready'),
      progress: sum('queued', 'applying', 'connected', 'messaged'),
      applied: sum('applied'),
      review: sum('needs_review', 'failed', 'skipped'),
    }
  }, [stats])

  const refresh = useCallback(() => {
    api
      .listJobs({ source: sourceParam })
      .then(setJobs)
      .catch((e) => setMsg({ type: 'error', text: String(e) }))
    api
      .jobStats()
      .then((s) =>
        setStats({
          total: s.total,
          by_source: s.by_source || {},
          by_status: s.by_status || {},
        }),
      )
      .catch(() => undefined)
    api.fetchProgress().then(setProgress).catch(() => undefined)
    api
      .cycleStatus()
      .then((c) => {
        setCycle(c)
        if (typeof c.dry_run === 'boolean') setDryRun(c.dry_run)
      })
      .catch(() => undefined)
    api
      .getConfig()
      .then((c) => {
        setApplying(!!c.automation_enabled)
        if (typeof c.dry_run === 'boolean') setDryRun(c.dry_run)
      })
      .catch(() => undefined)
    api
      .agentStatus()
      .then((s) => setExtOnline(!!s.extension_connected))
      .catch(() => setExtOnline(false))
  }, [sourceParam])

  useEffect(() => {
    refresh()
    const id = window.setInterval(refresh, 4000)
    return () => window.clearInterval(id)
  }, [refresh])

  function toggleSource(id: SourceId) {
    setSelected((prev) => (prev.includes(id) ? prev.filter((s) => s !== id) : [...prev, id]))
  }

  async function discoverSelected() {
    if (!selected.length) {
      setMsg({ type: 'error', text: 'Select at least one source.' })
      return
    }
    const needsExt = selected.some((s) => s === 'indeed' || s === 'bayt' || s === 'naukrigulf')
    if (needsExt && extOnline === false) {
      setMsg({ type: 'error', text: 'Extension offline — reload Apply Control Agent first.' })
      return
    }
    setMsg(null)
    setBusy(true)
    try {
      const res = await api.fetchJobs(selected.join(','))
      setMsg(
        res.ok
          ? { type: 'success', text: 'Discovery started.' }
          : { type: 'error', text: res.error || 'Fetch failed' },
      )
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function scrapeUrl() {
    if (!discoverUrl.trim()) return
    if (extOnline === false) {
      setMsg({ type: 'error', text: 'Extension offline.' })
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      const res = await api.discoverUrl(discoverUrl.trim(), 'Saudi Arabia')
      setMsg(
        res.ok
          ? { type: 'success', text: `Queued ${res.board} scrape.` }
          : { type: 'error', text: res.error || 'Queue failed' },
      )
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function clearAndRefetch() {
    if (!selected.length) {
      setMsg({ type: 'error', text: 'Select sources to clear.' })
      return
    }
    setMsg(null)
    setBusy(true)
    try {
      const phases = selected.join(',')
      const cleared = await api.clearJobs(phases)
      const res = await api.fetchJobs(phases)
      const kept = Number((cleared as { kept_terminal?: number }).kept_terminal || 0)
      setMsg(
        res.ok
          ? {
              type: 'success',
              text: `Cleared ${cleared.deleted}${kept ? ` · kept ${kept} applied/skipped` : ''} · refetching.`,
            }
          : { type: 'error', text: res.error || 'Fetch failed' },
      )
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function runCycle() {
    setMsg(null)
    try {
      const res = await api.startCycle()
      setMsg(
        res.ok
          ? { type: 'success', text: 'Full cycle started.' }
          : { type: 'error', text: res.error || 'Cycle failed' },
      )
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  async function toggleDryRun(next: boolean) {
    setBusy(true)
    setMsg(null)
    try {
      const saved = await api.putConfig({ dry_run: next })
      setDryRun(!!saved.dry_run)
      setMsg({
        type: 'success',
        text: saved.dry_run ? 'Dry-run ON' : 'Dry-run OFF (live submit)',
      })
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function toggleApplying(next: boolean) {
    if (next && extOnline === false) {
      setMsg({ type: 'error', text: 'Extension offline — cannot start applying.' })
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      const res = await api.applyMode({ enabled: next, dry_run: dryRun })
      setApplying(!!res.automation_enabled)
      if (typeof res.dry_run === 'boolean') setDryRun(res.dry_run)
      if (!res.ok) setMsg({ type: 'error', text: res.error || 'Failed' })
      else if (next)
        setMsg({
          type: 'success',
          text: res.cycle_started
            ? `Applying ON · cycle started${res.dry_run ? ' (dry-run)' : ' (LIVE)'}`
            : `Applying ON${res.error ? ` · ${res.error}` : ''}`,
        })
      else setMsg({ type: 'success', text: 'Applying OFF' })
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function review(job: JobRow) {
    setMsg(null)
    try {
      const res = await api.reviewJob(job.id)
      if (!res.ok) {
        setMsg({ type: 'error', text: res.error || 'Review failed' })
      } else if (res.approved) {
        setMsg({
          type: 'success',
          text: `Approved #${job.id} · ${res.score}/100 — ${res.reason || 'fit'}`,
        })
      } else {
        setMsg({
          type: 'error',
          text: `Rejected #${job.id} · ${res.reason || 'not aligned'}`,
        })
      }
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  async function prepare(job: JobRow) {
    try {
      const res = await api.prepareArtifacts(job.id)
      setMsg(
        res.ok
          ? { type: 'success', text: `Prepared #${job.id}` }
          : { type: 'error', text: res.error || 'Failed' },
      )
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  async function queueApply(job: JobRow) {
    setMsg(null)
    try {
      const res = await api.queueApply(job.id)
      setMsg(
        res.ok
          ? { type: 'success', text: `Queued #${job.id}` }
          : { type: 'error', text: res.error || 'Queue failed' },
      )
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  async function markApplied(job: JobRow) {
    setMarkingApplied((previous) => new Set(previous).add(job.id))
    try {
      const result = await api.markJobApplied(job.id)
      if (!result.ok) {
        setMsg({ type: 'error', text: result.error || 'Could not mark the job as applied.' })
        return
      }
      setJobs((previous) => previous.map((row) =>
        row.id === job.id ? { ...row, status: 'applied', error: null } : row,
      ))
      setMsg({ type: 'success', text: `Marked ${job.title} as applied.` })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setMarkingApplied((previous) => {
        const next = new Set(previous)
        next.delete(job.id)
        return next
      })
    }
  }

  async function discardJob(job: JobRow) {
    setMsg(null)
    try {
      const result = await api.discardJob(job.id)
      if (!result.ok) {
        setMsg({ type: 'error', text: result.error || 'Could not discard job.' })
        return
      }
      setJobs((previous) =>
        previous.map((row) =>
          row.id === job.id ? { ...row, status: 'skipped', error: 'discarded by user' } : row,
        ),
      )
      setMsg({ type: 'success', text: `Discarded ${job.title}.` })
      refresh()
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    }
  }

  return (
    <section className="jobs-page">
      <div className="page-hero jobs-hero">
        <div className="jobs-meta">
          <span className={`pill ${extOnline ? 'ok' : 'bad'}`}>
            Ext {extOnline == null ? '…' : extOnline ? 'online' : 'offline'}
          </span>
          <span className={`pill ${dryRun ? 'info' : 'warn'}`}>
            {dryRun ? 'Dry-run' : 'LIVE'}
          </span>
          {applying && <span className="pill ok">Applying</span>}
        </div>
        <div className="actions jobs-hero-actions">
          <label className={`chip check ${dryRun ? 'on' : ''}`}>
            <input
              type="checkbox"
              checked={dryRun}
              disabled={busy}
              onChange={(e) => toggleDryRun(e.target.checked)}
            />
            Dry-run
          </label>
          <label className={`chip check ${applying ? 'on' : ''}`}>
            <input
              type="checkbox"
              checked={applying}
              disabled={busy || !!cycle?.running}
              onChange={(e) => toggleApplying(e.target.checked)}
            />
            {applying ? 'Applying' : 'Apply'}
          </label>
          <button className="btn" onClick={refresh} type="button">
            Refresh
          </button>
          <button
            className="btn"
            type="button"
            onClick={discoverSelected}
            disabled={busy || !!progress?.running || !selected.length}
          >
            {progress?.running ? '…' : 'Discover'}
          </button>
          <button
            className="btn primary"
            type="button"
            onClick={runCycle}
            disabled={!!cycle?.running || busy}
          >
            {cycle?.running ? 'Running…' : 'Run cycle'}
          </button>
        </div>
      </div>

      <div className="grid-3 jobs-stats">
        <div className="panel stat-card">
          <div className="label">Jobs</div>
          <div className="value">
            {filteredJobs.length}
            <span className="stat-total"> / {stats?.total ?? '—'}</span>
          </div>
          <div className="sub">{statusTab === 'all' ? 'all statuses' : statusTab}</div>
        </div>
        <div className="panel stat-card">
          <div className="label">Discovery</div>
          <div className="value truncate" title={progress?.message || undefined}>
            {progress?.running ? progress?.phase || 'running' : 'idle'}
          </div>
          <div className="sub">
            +{progress?.added ?? 0} / {progress?.found ?? 0}
          </div>
        </div>
        <div className="panel stat-card">
          <div className="label">Cycle</div>
          <div className="value truncate" title={cycle?.message || undefined}>
            {cycle?.running ? 'running' : cycle?.message === 'done' ? 'done' : 'idle'}
          </div>
          <div className="sub">
            prep {cycle?.prepared ?? 0} · queue {cycle?.queued ?? 0}
          </div>
        </div>
      </div>

      <div className="panel jobs-toolbar">
        <div className="jobs-toolbar-row">
          <div className="chips">
            {SOURCE_FILTERS.map((s) => (
              <button
                key={s.id}
                type="button"
                className={`chip ${selected.includes(s.id) ? 'on' : ''}`}
                onClick={() => toggleSource(s.id)}
              >
                {s.label}
                <span className="chip-count">{stats?.by_source?.[s.id] ?? 0}</span>
              </button>
            ))}
          </div>
          <div className="actions">
            <button
              className="btn ghost"
              type="button"
              onClick={() => setShowTools((v) => !v)}
            >
              {showTools ? 'Hide tools' : 'Tools'}
            </button>
            <button
              className="btn"
              type="button"
              onClick={clearAndRefetch}
              disabled={busy || !!progress?.running || !selected.length}
            >
              Clear &amp; refetch
            </button>
          </div>
        </div>

        {showTools && (
          <div className="jobs-tools">
            <div className="jobs-tools-url">
              <input
                value={discoverUrl}
                onChange={(e) => setDiscoverUrl(e.target.value)}
                placeholder="Paste Indeed / Bayt / Naukrigulf search URL"
              />
              <button className="btn primary" type="button" onClick={scrapeUrl} disabled={busy}>
                Scrape URL
              </button>
            </div>
            <div className="actions">
              <button className="btn" type="button" onClick={() => api.queueProfileReview('bayt')}>
                Review Bayt
              </button>
              <button
                className="btn"
                type="button"
                onClick={() => api.queueProfileReview('naukrigulf')}
              >
                Review Naukrigulf
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="tabs jobs-status-tabs" role="tablist">
        {STATUS_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            className={`tab ${statusTab === t.id ? 'on' : ''}`}
            aria-selected={statusTab === t.id}
            onClick={() => setStatusTab(t.id)}
          >
            {t.label}
            <span className="tab-count">{statusCounts[t.id]}</span>
          </button>
        ))}
      </div>

      <div className="panel jobs-table-panel">
        {filteredJobs.length === 0 ? (
          <div className="empty-state">
            <strong>No jobs here</strong>
            Switch status tab or discover more sources.
          </div>
        ) : (
          <div className="jobs-table-wrap">
            <table className="data-table jobs-table">
              <thead>
                <tr>
                  <th className="col-ats">ATS</th>
                  <th className="col-role">Role</th>
                  <th className="col-company">Company</th>
                  <th className="col-source">Source</th>
                  <th className="col-status">Status</th>
                  <th className="col-art">CV</th>
                  <th className="col-actions" scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredJobs.map((j) => (
                  <tr key={j.id}>
                    <td className="col-ats">
                      <strong className="mono">{j.match_score}</strong>
                    </td>
                    <td className="col-role">
                      <a
                        href={j.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        title={j.title}
                        onClick={(e) => openJobInNewTab(j.url, e)}
                        onAuxClick={(e) => {
                          if (e.button === 1) openJobInNewTab(j.url, e)
                        }}
                      >
                        {j.title}
                      </a>
                      {j.error && (
                        <div className="job-error" title={j.error}>
                          {j.error}
                        </div>
                      )}
                    </td>
                    <td className="col-company" title={j.company}>
                      {j.company}
                    </td>
                    <td className="col-source">{j.source}</td>
                    <td className="col-status">
                      <span className={`pill ${statusPillClass(j.status)}`}>
                        {statusLabel(j.status)}
                      </span>
                    </td>
                    <td className="col-art">
                      {j.tailored_pdf_path ? (
                        <div className="actions row-actions art-links">
                          <button
                            className="btn ghost"
                            type="button"
                            onClick={() => openArtifact(j.id, 'cv')}
                            title="Open tailored CV"
                          >
                            CV
                          </button>
                          {j.cover_letter_pdf_path && (
                            <button
                              className="btn ghost"
                              type="button"
                              onClick={() => openArtifact(j.id, 'cover')}
                              title="Open cover letter"
                            >
                              CL
                            </button>
                          )}
                        </div>
                      ) : (
                        <span className="mono">—</span>
                      )}
                    </td>
                    <td className="col-actions">
                      <div className="actions row-actions">
                        {(j.status === 'new' || j.status === 'skipped') && (
                          <button className="btn" type="button" onClick={() => review(j)}>
                            Review
                          </button>
                        )}
                        {(j.status === 'new' || !j.tailored_pdf_path) &&
                          j.status !== 'skipped' && (
                            <button className="btn" type="button" onClick={() => prepare(j)}>
                              Prep
                            </button>
                          )}
                        {(j.status || '').toLowerCase() === 'applied' ? (
                          <span className="pill ok">Done</span>
                        ) : (
                          <button
                            className="btn primary"
                            type="button"
                            onClick={() => queueApply(j)}
                            disabled={['queued', 'applying', 'connected', 'messaged', 'skipped'].includes(
                              (j.status || '').toLowerCase(),
                            )}
                          >
                            Apply
                          </button>
                        )}
                        <button
                          className="btn ghost"
                          type="button"
                          onClick={() => markApplied(j)}
                          disabled={
                            markingApplied.has(j.id) ||
                            ['applied', 'queued', 'applying'].includes((j.status || '').toLowerCase())
                          }
                          aria-label={`Mark ${j.title} as applied`}
                        >
                          {markingApplied.has(j.id) ? 'Saving…' : 'Applied'}
                        </button>
                        {(j.status || '').toLowerCase() !== 'skipped' &&
                          (j.status || '').toLowerCase() !== 'applied' && (
                            <button
                              className="btn ghost danger-ghost"
                              type="button"
                              onClick={() => discardJob(j)}
                              disabled={['queued', 'applying'].includes((j.status || '').toLowerCase())}
                              aria-label={`Discard ${j.title}`}
                              title="Discard unrelated job"
                            >
                              Discard
                            </button>
                          )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {msg && <div className={`toast ${msg.type}`}>{msg.text}</div>}
    </section>
  )
}
