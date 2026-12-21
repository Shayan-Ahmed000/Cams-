import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, act } from '@testing-library/react'

const h = vi.hoisted(() => ({ authApi: {} }))
vi.mock('../utils/api', () => ({ authApi: h.authApi, default: {} }))
import { AuthProvider, useAuth } from './AuthContext'
import { getCsrf, setCsrf } from '../utils/authSession'

let ctx
function Probe() { ctx = useAuth(); return <div data-testid="who">{ctx.loading ? 'loading' : ctx.user ? ctx.user.role : 'guest'}</div> }
const mount = () => render(<AuthProvider><Probe /></AuthProvider>)

beforeEach(() => {
  localStorage.clear(); setCsrf(null)
  Object.assign(h.authApi, {
    login: vi.fn(), logout: vi.fn().mockResolvedValue({}), me: vi.fn(), csrf: vi.fn(), googleLogin: vi.fn(),
  })
})

describe('AuthProvider (cookie mode)', () => {
  it('a visitor with no session makes NO api call and is a guest', async () => {
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('guest'))
    expect(h.authApi.me).not.toHaveBeenCalled(); expect(h.authApi.csrf).not.toHaveBeenCalled()
  })

  it('login keeps only a boolean hint + memory csrf: no token, no user object in localStorage', async () => {
    h.authApi.login.mockResolvedValue({ data: { access_token: 'SECRET', refresh_token: 'SECRET2', csrf_token: 'csrf-9', user: { role: 'COACH', full_name: 'C' } } })
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('guest'))
    await act(async () => { await ctx.login('a@b.com', 'pw') })
    expect(screen.getByTestId('who')).toHaveTextContent('COACH')
    expect(getCsrf()).toBe('csrf-9')
    expect({ ...localStorage }).toEqual({ cams_session: '1' })
  })

  it('after a reload the session is restored from the cookie via /auth/csrf + /auth/me', async () => {
    localStorage.setItem('cams_session', '1')
    h.authApi.csrf.mockResolvedValue({ data: { csrf_token: 'fresh' } })
    h.authApi.me.mockResolvedValue({ data: { role: 'OWNER' } })
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('OWNER'))
    expect(getCsrf()).toBe('fresh')
  })

  it('an expired/revoked session (me fails) ends as guest and clears the hint', async () => {
    localStorage.setItem('cams_session', '1')
    h.authApi.csrf.mockRejectedValue({ response: { status: 401 } })
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('guest'))
    expect(localStorage.getItem('cams_session')).toBeNull()
  })

  it('logout calls the API, clears hint + csrf and the user, even if the API call fails', async () => {
    h.authApi.login.mockResolvedValue({ data: { csrf_token: 'c', user: { role: 'PLAYER' } } })
    h.authApi.logout.mockRejectedValue(new Error('network'))
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('guest'))
    await act(async () => { await ctx.login('a@b.com', 'pw') })
    await act(async () => { await ctx.logout() })
    expect(screen.getByTestId('who')).toHaveTextContent('guest')
    expect(localStorage.length).toBe(0); expect(getCsrf()).toBeNull()
  })

  it('hasRole reflects the current user', async () => {
    h.authApi.login.mockResolvedValue({ data: { csrf_token: 'c', user: { role: 'ACCOUNTANT' } } })
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('guest'))
    await act(async () => { await ctx.login('a@b.com', 'pw') })
    expect(ctx.hasRole('ACCOUNTANT', 'OWNER')).toBe(true); expect(ctx.hasRole('PLAYER')).toBe(false)
  })

  it('the XSS surface: nothing secret is readable from window storage', async () => {
    h.authApi.login.mockResolvedValue({ data: { access_token: 'TOPSECRET', refresh_token: 'TOPSECRET', csrf_token: 'c', user: { role: 'OWNER' } } })
    mount()
    await waitFor(() => expect(screen.getByTestId('who')).toHaveTextContent('guest'))
    await act(async () => { await ctx.login('a@b.com', 'pw') })
    const dump = JSON.stringify({ ...localStorage, ...sessionStorage }) + document.cookie
    expect(dump).not.toContain('TOPSECRET')
  })
})
