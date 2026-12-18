import { useEffect, useState } from 'react'
import { api, type JobConfig } from '../api'

const COUNTRY_OPTIONS = [
  'Saudi Arabia',
  'Remote - Europe',
  'Remote - United Kingdom',
  'Remote - Australia',
  'Remote - Canada',
  'Remote - United States',
  'Ireland',
  'United Arab Emirates',
  'Qatar',
  'Bahrain',
  'Remote',
]

const TITLE_OPTIONS = [
  'Software Engineer',
  'Senior Software Engineer',
  'Team Lead',
  'Technical Lead',
  'Full Stack Developer',
  'Backend Developer',
  'Senior Backend Developer',
  'Frontend Developer',
  'Solutions Architect',
  'Integration Engineer',
  'AI Engineer',
  'ELT Developer',
  'Forward Deployed Engineer',
  'Go Developer',
  'Golang Developer',
  'Rust Developer',
  '.NET Developer',
  'C# Developer',
  'ASP.NET Developer',
]

const SOURCE_OPTIONS = ['linkedin', 'indeed', 'bayt', 'naukrigulf']

function toggleInList(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
}

export function TargetsPage() {
  const [cfg, setCfg] = useState<JobConfig | null>(null)
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .getConfig()
      .then(setCfg)
      .catch((e) => setMsg({ type: 'error', text: String(e) }))
  }, [])

  async function save() {
    if (!cfg) return
    setBusy(true)
    setMsg(null)
    try {
      const saved = await api.putConfig({
        titles: cfg.titles,
        countries: cfg.countries,
        sources: cfg.sources,
        easy_apply: cfg.easy_apply,
        email_recruiters: cfg.email_recruiters,
        daily_apply_cap: cfg.daily_apply_cap,
        daily_connect_cap: cfg.daily_connect_cap,
        max_messages_per_recruiter: cfg.max_messages_per_recruiter,
        min_days_between_recruiter_msgs: cfg.min_days_between_recruiter_msgs,
        min_match_score: cfg.min_match_score,
        fetch_hours: cfg.fetch_hours,
        strict_match: cfg.strict_match,
        automation_enabled: cfg.automation_enabled,
      })
      setCfg(saved)
      setMsg({ type: 'success', text: 'Targets saved to jam_job_config.' })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  if (!cfg) return <div className="skeleton">Loading targeting configuration…</div>

  return (
    <section>
      <div className="page-hero">
        <div>
          <h2>Market targets</h2>
          <p>
            Multi-select countries and roles, source boards, and patience caps that gate apply
            and recruiter messaging.
          </p>
        </div>
        <div className="actions">
          <button className="btn primary" onClick={save} disabled={busy}>
            {busy ? 'Saving…' : 'Save targets'}
          </button>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <h3>Geography & roles</h3>
            <span className="hint">{cfg.countries.length} countries · {cfg.titles.length} titles</span>
          </div>
          <div className="field">
            <label>Countries</label>
            <div className="chips">
              {COUNTRY_OPTIONS.map((c) => (
                <button
                  key={c}
                  type="button"
                  className={`chip ${cfg.countries.includes(c) ? 'on' : ''}`}
                  onClick={() => setCfg({ ...cfg, countries: toggleInList(cfg.countries, c) })}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <div className="field">
            <label>Job titles</label>
            <div className="chips">
              {TITLE_OPTIONS.map((t) => (
                <button
                  key={t}
                  type="button"
                  className={`chip ${cfg.titles.includes(t) ? 'on' : ''}`}
                  onClick={() => setCfg({ ...cfg, titles: toggleInList(cfg.titles, t) })}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
          <div className="field">
            <label>Sources</label>
            <div className="chips">
              {SOURCE_OPTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  className={`chip ${cfg.sources.includes(s) ? 'on' : ''}`}
                  onClick={() => setCfg({ ...cfg, sources: toggleInList(cfg.sources, s) })}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3>Caps & filters</h3>
            <span className="hint">Env dry-run stays authoritative</span>
          </div>
          <div className="grid-2">
            <div className="field">
              <label>Daily apply cap</label>
              <input
                type="number"
                value={cfg.daily_apply_cap}
                onChange={(e) => setCfg({ ...cfg, daily_apply_cap: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Daily connect cap</label>
              <input
                type="number"
                value={cfg.daily_connect_cap}
                onChange={(e) => setCfg({ ...cfg, daily_connect_cap: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Max messages / recruiter</label>
              <input
                type="number"
                value={cfg.max_messages_per_recruiter}
                onChange={(e) =>
                  setCfg({ ...cfg, max_messages_per_recruiter: Number(e.target.value) })
                }
              />
            </div>
            <div className="field">
              <label>Min days between messages</label>
              <input
                type="number"
                value={cfg.min_days_between_recruiter_msgs}
                onChange={(e) =>
                  setCfg({ ...cfg, min_days_between_recruiter_msgs: Number(e.target.value) })
                }
              />
            </div>
            <div className="field">
              <label>Min match score</label>
              <input
                type="number"
                value={cfg.min_match_score}
                onChange={(e) => setCfg({ ...cfg, min_match_score: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Fetch window (hours)</label>
              <input
                type="number"
                value={cfg.fetch_hours}
                onChange={(e) => setCfg({ ...cfg, fetch_hours: Number(e.target.value) })}
              />
            </div>
          </div>
          <div className="divider" />
          <div className="chips">
            <label className={`chip check ${cfg.easy_apply ? 'on' : ''}`}>
              <input
                type="checkbox"
                checked={cfg.easy_apply}
                onChange={(e) => setCfg({ ...cfg, easy_apply: e.target.checked })}
              />
              Easy Apply
            </label>
            <label className={`chip check ${cfg.strict_match ? 'on' : ''}`}>
              <input
                type="checkbox"
                checked={cfg.strict_match}
                onChange={(e) => setCfg({ ...cfg, strict_match: e.target.checked })}
              />
              Strict match
            </label>
            <label className={`chip check ${cfg.automation_enabled ? 'on' : ''}`}>
              <input
                type="checkbox"
                checked={cfg.automation_enabled}
                onChange={(e) => setCfg({ ...cfg, automation_enabled: e.target.checked })}
              />
              Automation
            </label>
            <label className={`chip check ${cfg.email_recruiters ? 'on' : ''}`}>
              <input
                type="checkbox"
                checked={cfg.email_recruiters}
                onChange={(e) => setCfg({ ...cfg, email_recruiters: e.target.checked })}
              />
              Email recruiters
            </label>
          </div>
        </div>
      </div>

      {msg && <div className={`toast ${msg.type}`}>{msg.text}</div>}
    </section>
  )
}
