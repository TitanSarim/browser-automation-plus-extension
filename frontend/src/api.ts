export type Health = {
  status: string
  dry_run: boolean
  database: { ok: boolean; error?: string | null }
  ollama: {
    ok: boolean
    host?: string
    model?: string
    model_present?: boolean
    models?: string[]
    error?: string
  }
  timestamp: string
}

export type JobConfig = {
  titles: string[]
  countries: string[]
  sources: string[]
  easy_apply: boolean
  email_recruiters: boolean
  daily_apply_cap: number
  daily_connect_cap: number
  max_messages_per_recruiter: number
  min_days_between_recruiter_msgs: number
  automation_enabled: boolean
  min_match_score: number
  artifact_match_score: number
  fetch_hours: number
  strict_match: boolean
  exclude_keywords: string[]
  dry_run: boolean
}

export type JobRow = {
  id: number
  title: string
  company: string
  location: string
  country: string
  url: string
  source: string
  match_score: number
  match_reasons: string
  has_easy_apply: boolean
  apply_channel?: string
  tailored_pdf_path?: string | null
  cover_letter_pdf_path?: string | null
  status: string
  error?: string | null
}

export type Profile = {
  id: number
  full_name: string
  email: string
  phone: string
  location: string
  current_title: string
  experience_years: string
  linkedin_url: string
  portfolio_url: string
  skills: string
  summary: string
  notice_period: string
  expected_salary: string
  willing_to_relocate: boolean
  work_authorized: boolean
  needs_sponsorship: boolean
  default_years: string
  qa_json: string
  cv_template?: string
  cv_font?: string
  cover_template?: string
  cover_font?: string
}

export type CvTemplateInfo = {
  id: string
  name: string
  description: string
  kind: string
}

export type CvFontInfo = {
  id: string
  name: string
  available: boolean
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || res.statusText)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/api/health'),
  getConfig: () => request<JobConfig>('/api/jobs/config'),
  putConfig: (body: Partial<JobConfig>) =>
    request<JobConfig>('/api/jobs/config', {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  getProfile: () => request<Profile>('/api/jobs/profile'),
  putProfile: (body: Partial<Profile>) =>
    request<Profile>('/api/jobs/profile', {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  cvTemplates: () =>
    request<{
      ok: boolean
      cv: CvTemplateInfo[]
      cover: CvTemplateInfo[]
      fonts: CvFontInfo[]
      defaults: { cv_template: string; cover_template: string; font: string }
    }>('/api/cv/templates'),
  cvPrefs: () =>
    request<{
      ok: boolean
      cv_template: string
      cv_font: string
      cover_template: string
      cover_font: string
    }>('/api/cv/prefs'),
  saveCvPrefs: (body: Partial<Profile>) =>
    request<{
      ok: boolean
      cv_template: string
      cv_font: string
      cover_template: string
      cover_font: string
    }>('/api/cv/prefs', { method: 'PUT', body: JSON.stringify(body) }),
  cvPreview: (body: {
    kind: 'cv' | 'cover'
    template?: string
    font?: string
    job_title?: string
    company?: string
    save_prefs?: boolean
  }) =>
    request<{
      ok: boolean
      url?: string
      download_url?: string
      template?: string
      font?: string
      page_count?: number
      engine?: string
      error?: string
    }>('/api/cv/preview', { method: 'POST', body: JSON.stringify(body) }),
  listJobs: (opts?: { source?: string; status?: string }) => {
    const params = new URLSearchParams()
    if (opts?.source) params.set('source', opts.source)
    if (opts?.status) params.set('status', opts.status)
    const q = params.toString()
    return request<JobRow[]>(`/api/jobs/list${q ? `?${q}` : ''}`)
  },
  jobStats: () =>
    request<{
      ok: boolean
      total: number
      by_source: Record<string, number>
      by_status: Record<string, number>
    }>('/api/jobs/stats'),
  clearJobs: (sources?: string) =>
    request<{ ok: boolean; deleted: number; sources: string[] }>(
      `/api/jobs/clear${sources ? `?sources=${encodeURIComponent(sources)}` : ''}`,
      { method: 'POST', body: '{}' },
    ),
  fetchJobs: (phases?: string) =>
    request<{ ok: boolean; started?: boolean; error?: string }>(
      `/api/jobs/fetch${phases ? `?phases=${encodeURIComponent(phases)}` : ''}`,
      { method: 'POST', body: '{}' },
    ),
  queueProfileReview: (board: 'bayt' | 'naukrigulf') =>
    request<{ ok: boolean; error?: string; url?: string }>(
      `/api/jobs/profile-review/queue?board=${encodeURIComponent(board)}`,
      { method: 'POST', body: '{}' },
    ),
  discoverUrl: (url: string, country?: string) =>
    request<{ ok: boolean; error?: string; board?: string; url?: string }>(
      '/api/jobs/discover-url',
      {
        method: 'POST',
        body: JSON.stringify({ url, country: country || '' }),
      },
    ),
  fetchProgress: () =>
    request<{ running: boolean; message: string; found: number; added: number; phase?: string }>(
      '/api/jobs/fetch/progress',
    ),
  startCycle: () =>
    request<{ ok: boolean; started?: boolean; error?: string }>('/api/jobs/cycle', {
      method: 'POST',
      body: '{}',
    }),
  applyMode: (body: { enabled: boolean; dry_run?: boolean }) =>
    request<{
      ok: boolean
      enabled: boolean
      automation_enabled: boolean
      dry_run: boolean
      cycle_started?: boolean
      allow_submit?: boolean
      error?: string
    }>('/api/jobs/apply-mode', { method: 'POST', body: JSON.stringify(body) }),
  cycleStatus: () =>
    request<{
      running: boolean
      message: string
      queued: number
      prepared: number
      dry_run: boolean
      last_run: string | null
    }>('/api/jobs/cycle/status'),
  reviewJob: (jobId: number) =>
    request<{
      ok: boolean
      approved?: boolean
      score?: number
      reason?: string
      method?: string
      status?: string
      error?: string
    }>(`/api/jobs/${jobId}/review`, { method: 'POST', body: '{}' }),
  prepareArtifacts: (jobId: number) =>
    request<{ ok: boolean; cv?: string; cover_letter?: string; error?: string; review?: unknown }>(
      `/api/jobs/${jobId}/artifacts`,
      { method: 'POST', body: '{}' },
    ),
  queueApply: (jobId: number) =>
    request<{
      ok: boolean
      error?: string
      url?: string
      artifacts?: unknown
      review?: unknown
      match_score?: number
      board?: string | null
    }>(`/api/jobs/${jobId}/queue-apply`, { method: 'POST', body: '{}' }),
  markJobApplied: (jobId: number) =>
    request<{ ok: boolean; status?: string; error?: string }>(
      `/api/jobs/${jobId}/mark-applied`,
      { method: 'POST', body: '{}' },
    ),
  discardJob: (jobId: number) =>
    request<{ ok: boolean; status?: string; error?: string }>(
      `/api/jobs/${jobId}/discard`,
      { method: 'POST', body: '{}' },
    ),
  queueEasyApply: (url?: string) =>
    request<{ ok: boolean; commands?: unknown[] }>(
      `/api/agent/easy-apply${url ? `?url=${encodeURIComponent(url)}` : ''}`,
      { method: 'POST', body: '{}' },
    ),
  enqueueAgent: (action: string, payload: Record<string, unknown> = {}) =>
    request<{ ok: boolean; command?: unknown }>('/api/agent/commands', {
      method: 'POST',
      body: JSON.stringify({ action, payload }),
    }),
  testOllama: (prompt: string) =>
    request<{ ok: boolean; reply?: string; error?: string }>('/api/ollama/test', {
      method: 'POST',
      body: JSON.stringify({ prompt }),
    }),
  ragStatus: () =>
    request<{
      ok: boolean
      path: string
      embedding: string
      collections: Record<string, number>
      total_chunks: number
      top_k: number
    }>('/api/rag/status'),
  ragIngest: () =>
    request<{
      ok: boolean
      upserted: Record<string, number>
      totals: Record<string, number>
      embedding: string
    }>('/api/rag/ingest', { method: 'POST', body: '{}' }),
  ragAnswer: (question: string) =>
    request<{
      ok: boolean
      answer?: string
      error?: string
      sources?: Array<{ collection: string; document: string; distance?: number | null }>
    }>('/api/rag/answer', {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),
  agentStatus: () =>
    request<{
      ok: boolean
      dry_run: boolean
      kill_switch: boolean
      extension_connected: boolean
      last_seen: string | null
      last_page: unknown
      queue_length?: number
      inflight?: unknown
      control: string
      events: Array<{ at: string; level: string; message: string }>
      history?: unknown[]
    }>('/api/agent/status'),
  agentKill: (enable: boolean) =>
    request<{ ok: boolean; kill_switch: boolean }>(
      `/api/agent/kill?enable=${enable ? 'true' : 'false'}`,
      { method: 'POST', body: '{}' },
    ),
}
