import { useEffect, useState } from 'react'
import { Route, Routes } from 'react-router-dom'
import { api, type Health } from './api'
import { AppShell } from './layout/AppShell'
import { AgentPage } from './pages/AgentPage'
import { JobsPage } from './pages/JobsPage'
import { OverviewPage } from './pages/OverviewPage'
import { PlaceholderPage } from './pages/PlaceholderPage'
import { ProfilePage } from './pages/ProfilePage'
import { RagPage } from './pages/RagPage'
import { TargetsPage } from './pages/TargetsPage'
import './styles/app.css'

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)

  useEffect(() => {
    let alive = true
    const load = () =>
      api
        .health()
        .then((h) => {
          if (alive) setHealth(h)
        })
        .catch(() => {
          if (!alive) return
          setHealth({
            status: 'degraded',
            dry_run: true,
            database: { ok: false, error: 'unreachable' },
            ollama: { ok: false, error: 'unreachable' },
            timestamp: new Date().toISOString(),
          })
        })
    load()
    const id = window.setInterval(load, 15000)
    return () => {
      alive = false
      window.clearInterval(id)
    }
  }, [])

  return (
    <AppShell health={health}>
      <Routes>
        <Route path="/" element={<OverviewPage health={health} />} />
        <Route path="/rag" element={<RagPage />} />
        <Route path="/agent" element={<AgentPage />} />
        <Route path="/targets" element={<TargetsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/jobs" element={<JobsPage />} />
        <Route
          path="/outreach"
          element={
            <PlaceholderPage
              title="Recruiter outreach"
              blurb="Connect → accept → message with patience timers and per-recruiter caps."
              phase="Depends on Chrome extension DOM agent + RecruiterContact model."
            />
          }
        />
      </Routes>
    </AppShell>
  )
}
