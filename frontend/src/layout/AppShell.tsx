import type { ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import type { Health } from '../api'

const NAV = [
  {
    label: 'Control',
    items: [
      { to: '/', end: true, icon: '◆', label: 'Overview' },
      { to: '/rag', end: false, icon: '◈', label: 'Knowledge / RAG' },
      { to: '/agent', end: false, icon: '◎', label: 'Agent' },
    ],
  },
  {
    label: 'Job module',
    items: [
      { to: '/targets', end: false, icon: '▣', label: 'Targets' },
      { to: '/profile', end: false, icon: '☰', label: 'Profile & CVs' },
      { to: '/jobs', end: false, icon: '▦', label: 'Jobs' },
      { to: '/outreach', end: false, icon: '↗', label: 'Outreach' },
    ],
  },
]

const TITLES: Record<string, { module: string; title: string }> = {
  '/': { module: 'Control plane', title: 'Overview' },
  '/rag': { module: 'Control plane', title: 'Knowledge / RAG' },
  '/targets': { module: 'Job module', title: 'Targets' },
  '/profile': { module: 'Job module', title: 'Profile & CVs' },
  '/jobs': { module: 'Job module', title: 'Jobs' },
  '/outreach': { module: 'Job module', title: 'Outreach' },
  '/agent': { module: 'Control plane', title: 'Browser agent' },
}

function HealthPill({ health }: { health: Health | null }) {
  if (!health) return <span className="pill warn">Checking</span>
  if (health.status === 'ok') return <span className="pill ok">Healthy</span>
  return <span className="pill bad">Degraded</span>
}

export function AppShell({
  health,
  children,
}: {
  health: Health | null
  children: ReactNode
}) {
  const { pathname } = useLocation()
  const meta = TITLES[pathname] || { module: 'Job module', title: 'Apply Control' }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark" aria-hidden>
            A
          </div>
          <div className="brand-copy">
            <div className="eyebrow">Enterprise</div>
            <h1>Apply Control</h1>
          </div>
        </div>

        {NAV.map((group) => (
          <div className="nav-group" key={group.label}>
            <div className="nav-group-label">{group.label}</div>
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
              >
                <span className="nav-ico" aria-hidden>
                  {item.icon}
                </span>
                <span>{item.label}</span>
              </NavLink>
            ))}
          </div>
        ))}

        <div className="sidebar-foot">
          <HealthPill health={health} />
          <div className="meta">
            dry-run: {health?.dry_run === false ? 'OFF' : 'ON'}
            {'\n'}
            model: {health?.ollama?.model || 'mimo-v2.6'}
            {'\n'}
            browser: Chrome extension DOM
          </div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="topbar-title">
            <span className="module">{meta.module}</span>
            <h2>{meta.title}</h2>
          </div>
          <div className="topbar-actions">
            <span className={`pill ${health?.dry_run === false ? 'warn' : 'info'}`}>
              {health?.dry_run === false ? 'Live mode' : 'Dry-run'}
            </span>
            <span className={`pill ${health?.ollama?.ok ? 'ok' : 'bad'}`}>
              Ollama {health?.ollama?.ok ? 'up' : 'down'}
            </span>
            <span className={`pill ${health?.database?.ok ? 'ok' : 'bad'}`}>
              DB {health?.database?.ok ? 'up' : 'down'}
            </span>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  )
}
