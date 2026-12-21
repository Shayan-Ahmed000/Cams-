import { describe, it, expect, vi } from 'vitest'
import { render, screen, act } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
const FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }
import axe from 'axe-core'
import { USERS } from './helpers'

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn(), googleLogin: vi.fn(), register: vi.fn(), user: globalThis.__user ?? null, loading: false, logout: vi.fn() }),
}))
vi.mock('../utils/api', async (orig) => ({ ...(await orig()), ...(await import('./helpers')).fakeApi() }))
import Login from '../pages/Login'
import Register from '../pages/Register'
import NotificationBell from '../components/NotificationBell'
import DashboardLayout from '../components/layout/DashboardLayout'
import { Routes, Route } from 'react-router-dom'

// color-contrast needs real layout/CSS (jsdom has none); the rest of axe's rules run.
const check = async (container) => {
  const r = await axe.run(container, { rules: { 'color-contrast': { enabled: false }, region: { enabled: false } } })
  return r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)
}

describe('accessibility (axe-core)', () => {
  it('Login has no violations', async () => {
    const { container } = render(<MemoryRouter future={FUTURE}><Login /></MemoryRouter>)
    await act(async () => {})                    // settle the Google status fetch so axe audits the final DOM
    expect(await check(container)).toEqual([])
  })
  it('Register has no violations', async () => {
    const { container } = render(<MemoryRouter future={FUTURE}><Register /></MemoryRouter>)
    await act(async () => {})
    expect(await check(container)).toEqual([])
  })
  it('NotificationBell (closed) has no violations', async () => {
    const { container } = render(<NotificationBell pollMs={600000} />)
    await screen.findByRole('button', { name: /unread/i })
    expect(await check(container)).toEqual([])
  })
  it('Dashboard shell has no violations for each role', async () => {
    for (const role of ['OWNER', 'ACCOUNTANT', 'COACH', 'PLAYER']) {
      globalThis.__user = USERS[role]
      const { container, unmount } = render(
        <MemoryRouter initialEntries={['/dashboard']} future={FUTURE}>
          <Routes><Route path="/dashboard" element={<DashboardLayout />}><Route index element={<h1>Overview</h1>} /></Route></Routes>
        </MemoryRouter>)
      await screen.findByRole('heading', { name: 'Overview' })
      expect(await check(container), role).toEqual([])
      unmount()
    }
    globalThis.__user = null
  })
})
