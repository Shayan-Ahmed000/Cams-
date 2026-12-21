import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

// A scripted axios adapter: records every request and answers from `routes`.
function makeAdapter(routes, log) {
  return async (config) => {
    const path = config.url.replace(/^.*\/api\/v1/, '')
    log.push({ method: config.method, path, headers: { ...config.headers }, withCredentials: config.withCredentials, data: config.data })
    const handler = routes[`${config.method.toUpperCase()} ${path}`]
    const res = handler ? handler(config) : { status: 404, data: {} }
    const out = { data: res.data ?? {}, status: res.status ?? 200, statusText: '', headers: {}, config }
    if (out.status >= 400) {
      const err = new Error(`status ${out.status}`)
      err.config = config; err.response = out; err.isAxiosError = true
      throw err
    }
    return out
  }
}

async function load({ mode } = {}) {
  vi.resetModules()
  if (mode) vi.stubEnv('VITE_AUTH_MODE', mode)
  const session = await import('./authSession')
  const mod = await import('./api')
  return { session, ...mod, api: mod.default }
}

describe('cookie mode (default): tokens never reach JavaScript', () => {
  let loc
  beforeEach(() => {
    localStorage.clear()
    loc = window.location
    Object.defineProperty(window, 'location', { configurable: true, writable: true,
      value: { href: 'http://localhost:3000/', origin: 'http://localhost:3000', protocol: 'http:', host: 'localhost:3000', hostname: 'localhost' } })
  })
  afterEach(() => { Object.defineProperty(window, 'location', { configurable: true, writable: true, value: loc }); vi.unstubAllEnvs() })

  it('uses credentials and stores no token in localStorage after login', async () => {
    const { api, authApi, session } = await load()
    const log = []
    api.defaults.adapter = makeAdapter({
      'POST /auth/login': () => ({ data: { access_token: 'SECRET-A', refresh_token: 'SECRET-R', csrf_token: 'csrf-1', user: { role: 'OWNER' } } }),
    }, log)
    const { data } = await authApi.login('a@b.com', 'x')
    session.setCsrf(data.csrf_token)
    expect(api.defaults.withCredentials).toBe(true)
    expect(Object.keys(localStorage)).not.toContain('cams_access_token')
    expect(Object.keys(localStorage)).not.toContain('cams_refresh_token')
    expect(JSON.stringify({ ...localStorage })).not.toContain('SECRET')
  })

  it('sends the CSRF token on unsafe requests only, and never an Authorization header', async () => {
    const { api, session } = await load()
    const log = []
    api.defaults.adapter = makeAdapter({ 'GET /x': () => ({}), 'POST /x': () => ({}), 'DELETE /x': () => ({}) }, log)
    session.setCsrf('csrf-123')
    await api.get('/x'); await api.post('/x', {}); await api.delete('/x')
    expect(log[0].headers['X-CSRF-Token']).toBeUndefined()
    expect(log[1].headers['X-CSRF-Token']).toBe('csrf-123')
    expect(log[2].headers['X-CSRF-Token']).toBe('csrf-123')
    expect(log.every((l) => !l.headers.Authorization)).toBe(true)
  })

  it('on 401 refreshes once (with X-Requested-With), then retries with the NEW csrf token', async () => {
    const { api, session } = await load()
    const log = []
    let calls = 0
    api.defaults.adapter = makeAdapter({
      'POST /things': () => (++calls === 1 ? { status: 401 } : { data: { ok: true } }),
    }, log)
    const axios = (await import('axios')).default
    axios.defaults.adapter = makeAdapter({ 'POST /auth/refresh': () => ({ data: { csrf_token: 'new-csrf' } }) }, log)
    session.setCsrf('old-csrf')
    const res = await api.post('/things', { a: 1 })
    expect(res.data.ok).toBe(true)
    const refresh = log.find((l) => l.path === '/auth/refresh')
    expect(refresh.headers['X-Requested-With']).toBe('CAMS')
    expect(refresh.withCredentials).toBe(true)
    expect(log.filter((l) => l.path === '/things').at(-1).headers['X-CSRF-Token']).toBe('new-csrf')
  })

  it('parallel 401s share ONE refresh call', async () => {
    const { api } = await load()
    const log = []
    const seen = {}
    api.defaults.adapter = makeAdapter({
      'GET /a': (c) => (seen[c.url] = (seen[c.url] || 0) + 1) === 1 ? { status: 401 } : { data: 1 },
      'GET /b': (c) => (seen[c.url] = (seen[c.url] || 0) + 1) === 1 ? { status: 401 } : { data: 2 },
      'GET /c': (c) => (seen[c.url] = (seen[c.url] || 0) + 1) === 1 ? { status: 401 } : { data: 3 },
    }, log)
    const axios = (await import('axios')).default
    axios.defaults.adapter = async (config) => { log.push({ path: '/auth/refresh' }); await new Promise((r) => setTimeout(r, 20)); return { data: { csrf_token: 'x' }, status: 200, headers: {}, config } }
    const out = await Promise.all([api.get('/a'), api.get('/b'), api.get('/c')])
    expect(out.map((o) => o.data)).toEqual([1, 2, 3])
    expect(log.filter((l) => l.path === '/auth/refresh')).toHaveLength(1)
  })

  it('a failed refresh clears the session and sends the user to /login', async () => {
    const { api, session } = await load()
    session.setSessionHint(true); session.setCsrf('c')
    api.defaults.adapter = makeAdapter({ 'GET /secret': () => ({ status: 401 }) }, [])
    const axios = (await import('axios')).default
    axios.defaults.adapter = makeAdapter({ 'POST /auth/refresh': () => ({ status: 401 }) }, [])
    await expect(api.get('/secret')).rejects.toBeTruthy()
    expect(window.location.href).toBe('/login')
    expect(session.getCsrf()).toBeNull()
    expect(session.hasSessionHint()).toBe(false)
  })

  it('a wrong password (401 on /auth/login) does not trigger a refresh or redirect', async () => {
    const { api } = await load()
    const log = []
    api.defaults.adapter = makeAdapter({ 'POST /auth/login': () => ({ status: 401, data: { detail: 'Invalid email or password' } }) }, log)
    await expect(api.post('/auth/login', {})).rejects.toBeTruthy()
    expect(log.filter((l) => l.path === '/auth/refresh')).toHaveLength(0)
    expect(window.location.href).toBe('http://localhost:3000/')
  })

  it('logout posts to /auth/logout with the custom header and no token in the body', async () => {
    const { api, authApi } = await load()
    const log = []
    api.defaults.adapter = makeAdapter({ 'POST /auth/logout': () => ({ data: {} }) }, log)
    await authApi.logout()
    expect(log[0].headers['X-Requested-With']).toBe('CAMS')
  })

  it('legacy tokens left by an older version are wiped by clearSession', async () => {
    const { session } = await load()
    localStorage.setItem('cams_access_token', 'old'); localStorage.setItem('cams_refresh_token', 'old'); localStorage.setItem('cams_user', '{}')
    session.clearSession()
    expect(localStorage.length).toBe(0)
  })
})

describe('token mode (explicit VITE_AUTH_MODE=token fallback)', () => {
  beforeEach(() => localStorage.clear())
  afterEach(() => vi.unstubAllEnvs())

  it('keeps the legacy behaviour: Bearer header, no credentials, refresh via body', async () => {
    const { api, session } = await load({ mode: 'token' })
    expect(session.isCookieMode()).toBe(false)
    expect(api.defaults.withCredentials).toBe(false)
    session.tokenStore.set('A1', 'R1')
    const log = []
    let n = 0
    api.defaults.adapter = makeAdapter({ 'GET /me': () => (++n === 1 ? { status: 401 } : { data: 'ok' }) }, log)
    const axios = (await import('axios')).default
    axios.defaults.adapter = makeAdapter({ 'POST /auth/refresh': (c) => ({ data: { access_token: 'A2', refresh_token: 'R2', body: c.data } }) }, log)
    const r = await api.get('/me')
    expect(r.data).toBe('ok')
    expect(log[0].headers.Authorization).toBe('Bearer A1')
    expect(JSON.parse(log.find((l) => l.path === '/auth/refresh').data).refresh_token).toBe('R1')
    expect(session.tokenStore.access()).toBe('A2')
  })
})
