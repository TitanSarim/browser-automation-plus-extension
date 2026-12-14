import { useEffect, useState } from 'react'
import { api, type CvTemplateInfo, type Profile } from '../api'

type Tab = 'profile' | 'cv' | 'cover'

export function ProfilePage() {
  const [tab, setTab] = useState<Tab>('profile')
  const [profile, setProfile] = useState<Profile | null>(null)
  const [cvTemplates, setCvTemplates] = useState<CvTemplateInfo[]>([])
  const [coverTemplates, setCoverTemplates] = useState<CvTemplateInfo[]>([])
  const [cvTemplate, setCvTemplate] = useState('sarim_2page')
  const [cvFont, setCvFont] = useState('lmodern')
  const [coverTemplate, setCoverTemplate] = useState('classic_letter')
  const [coverFont, setCoverFont] = useState('lmodern')
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .getProfile()
      .then((p) => {
        setProfile(p)
        setCvTemplate(p.cv_template || 'sarim_2page')
        setCvFont(p.cv_font || 'lmodern')
        setCoverTemplate(p.cover_template || 'classic_letter')
        setCoverFont(p.cover_font || 'lmodern')
      })
      .catch((e) => setMsg({ type: 'error', text: String(e) }))
    api
      .cvTemplates()
      .then((t) => {
        setCvTemplates(t.cv || [])
        setCoverTemplates(t.cover || [])
      })
      .catch(() => undefined)
  }, [])

  async function saveProfile() {
    if (!profile) return
    setBusy(true)
    setMsg(null)
    try {
      const saved = await api.putProfile(profile)
      setProfile(saved)
      setMsg({ type: 'success', text: 'Profile saved.' })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function saveTemplatePrefs() {
    setBusy(true)
    setMsg(null)
    try {
      const saved = await api.saveCvPrefs({
        cv_template: cvTemplate,
        cv_font: cvFont,
        cover_template: coverTemplate,
        cover_font: coverFont,
      })
      setCvTemplate(saved.cv_template)
      setCvFont(saved.cv_font)
      setCoverTemplate(saved.cover_template)
      setCoverFont(saved.cover_font)
      if (profile) {
        setProfile({
          ...profile,
          cv_template: saved.cv_template,
          cv_font: saved.cv_font,
          cover_template: saved.cover_template,
          cover_font: saved.cover_font,
        })
      }
      setMsg({ type: 'success', text: 'Template & font saved — used for job CV builds.' })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  async function buildPreview(kind: 'cv' | 'cover') {
    setBusy(true)
    setMsg(null)
    try {
      const res = await api.cvPreview({
        kind,
        template: kind === 'cv' ? cvTemplate : coverTemplate,
        font: kind === 'cv' ? cvFont : coverFont,
        job_title: profile?.current_title || 'Software Engineer',
        company: 'Sample Company',
        save_prefs: true,
      })
      if (!res.ok || !res.url) {
        setMsg({ type: 'error', text: res.error || 'Preview failed' })
        return
      }
      // Relative /api/... is proxied by Vite — keep inline for iframe (not download).
      setPreviewUrl(`${res.url}?t=${Date.now()}#view=FitH`)
      setMsg({
        type: 'success',
        text: `Built ${kind === 'cv' ? 'CV' : 'cover letter'} · ${res.template}${
          res.page_count ? ` · ${res.page_count}p` : ''
        }`,
      })
    } catch (err) {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  if (!profile) return <div className="skeleton">Loading candidate profile…</div>

  const set = (key: keyof Profile, value: string | boolean) =>
    setProfile({ ...profile, [key]: value })

  return (
    <section>
      <div className="page-hero">
        <div>
          <h2>Candidate profile</h2>
          <p>
            Master identity for form fills and RAG. Pick a CV / cover-letter template and font —
            job pipeline builds PDFs with your selection.
          </p>
        </div>
        {tab === 'profile' ? (
          <button className="btn primary" onClick={saveProfile} disabled={busy}>
            {busy ? 'Saving…' : 'Save profile'}
          </button>
        ) : (
          <div className="actions">
            <button className="btn" onClick={saveTemplatePrefs} disabled={busy}>
              Save prefs
            </button>
            <button
              className="btn primary"
              onClick={() => buildPreview(tab === 'cover' ? 'cover' : 'cv')}
              disabled={busy}
            >
              {busy ? 'Building…' : tab === 'cover' ? 'Build cover letter' : 'Build CV preview'}
            </button>
          </div>
        )}
      </div>

      <div className="tabs" role="tablist">
        {(
          [
            ['profile', 'Profile'],
            ['cv', 'CV templates'],
            ['cover', 'Cover letter'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            className={`tab ${tab === id ? 'on' : ''}`}
            aria-selected={tab === id}
            onClick={() => {
              setTab(id)
              setPreviewUrl(null)
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'profile' && (
        <div className="grid-2">
          <div className="panel">
            <div className="panel-header">
              <h3>Identity</h3>
              <span className="hint">jam_profile</span>
            </div>
            <div className="field">
              <label>Full name</label>
              <input value={profile.full_name} onChange={(e) => set('full_name', e.target.value)} />
            </div>
            <div className="field">
              <label>Email</label>
              <input value={profile.email} onChange={(e) => set('email', e.target.value)} />
            </div>
            <div className="field">
              <label>Phone</label>
              <input value={profile.phone} onChange={(e) => set('phone', e.target.value)} />
            </div>
            <div className="field">
              <label>Location</label>
              <input value={profile.location} onChange={(e) => set('location', e.target.value)} />
            </div>
            <div className="field">
              <label>Current title</label>
              <input
                value={profile.current_title}
                onChange={(e) => set('current_title', e.target.value)}
              />
            </div>
            <div className="field">
              <label>Years of experience</label>
              <input
                value={profile.experience_years}
                onChange={(e) => set('experience_years', e.target.value)}
              />
            </div>
          </div>

          <div className="panel">
            <div className="panel-header">
              <h3>Narrative & answers</h3>
              <span className="hint">Feeds form answer bank</span>
            </div>
            <div className="field">
              <label>LinkedIn URL</label>
              <input
                value={profile.linkedin_url}
                onChange={(e) => set('linkedin_url', e.target.value)}
              />
            </div>
            <div className="field">
              <label>Skills (comma separated)</label>
              <textarea value={profile.skills} onChange={(e) => set('skills', e.target.value)} />
            </div>
            <div className="field">
              <label>Summary</label>
              <textarea value={profile.summary} onChange={(e) => set('summary', e.target.value)} />
            </div>
            <div className="field">
              <label>Answer bank JSON</label>
              <textarea value={profile.qa_json} onChange={(e) => set('qa_json', e.target.value)} />
            </div>
          </div>
        </div>
      )}

      {tab === 'cv' && (
        <div className="grid-2">
          <div className="panel">
            <div className="panel-header">
              <h3>CV template</h3>
              <span className="hint">LaTeX · same layouts as your reference resumes</span>
            </div>
            <div className="template-grid">
              {cvTemplates.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`template-card ${cvTemplate === t.id ? 'on' : ''}`}
                  onClick={() => setCvTemplate(t.id)}
                >
                  <strong>{t.name}</strong>
                  <span>{t.description}</span>
                </button>
              ))}
            </div>
            <p className="hint" style={{ marginTop: '1rem' }}>
              Fonts are locked to Latin Modern inside the LaTeX templates (matching the reference repo).
            </p>
          </div>
          <div className="panel">
            <div className="panel-header">
              <h3>Preview</h3>
              <span className="hint">Build to refresh PDF</span>
            </div>
            {previewUrl ? (
              <iframe title="CV preview" className="pdf-frame" src={previewUrl} />
            ) : (
              <div className="empty-state">
                <strong>No preview yet</strong>
                Choose a template and font, then Build CV preview.
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'cover' && (
        <div className="grid-2">
          <div className="panel">
            <div className="panel-header">
              <h3>Cover letter template</h3>
              <span className="hint">LaTeX letterhead matching reference</span>
            </div>
            <div className="template-grid">
              {coverTemplates.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`template-card ${coverTemplate === t.id ? 'on' : ''}`}
                  onClick={() => setCoverTemplate(t.id)}
                >
                  <strong>{t.name}</strong>
                  <span>{t.description}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="panel">
            <div className="panel-header">
              <h3>Preview</h3>
              <span className="hint">Build to refresh PDF</span>
            </div>
            {previewUrl ? (
              <iframe title="Cover letter preview" className="pdf-frame" src={previewUrl} />
            ) : (
              <div className="empty-state">
                <strong>No preview yet</strong>
                Choose a template and font, then Build cover letter.
              </div>
            )}
          </div>
        </div>
      )}

      {msg && <div className={`toast ${msg.type}`}>{msg.text}</div>}
    </section>
  )
}
