import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, act } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
const FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }
import { USERS } from '../../test/helpers'

let current = { user: null, loading: false }
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ ...current, logout: vi.fn() }) }))
vi.mock('../../utils/api', async () => {
  const { fakeApi } = await import('../../test/helpers')
  return { ...fakeApi(), default: {} }
})
vi.mock('../NotificationBell', () => ({ default: () => null }))
import DashboardLayout from './DashboardLayout'

const at = (path) => render(
  <MemoryRouter initialEntries={[path]} future={FUTURE}>
    <Routes>
      <Route path="/login" element={<div>LOGIN PAGE</div>} />
      <Route path="/dashboard" element={<DashboardLayout />}>
        <Route index element={<div>OVERVIEW PAGE</div>} />
        <Route path="finance" element={<div>FINANCE PAGE</div>} />
        <Route path="branches" element={<div>BRANCHES PAGE</div>} />
        <Route path="inventory" element={<div>INVENTORY PAGE</div>} />
      </Route>
    </Routes>
  </MemoryRouter>,
)

describe('dashboard route + role guard', () => {
  beforeEach(() => { current = { user: null, loading: false } })

  it('guests are sent to /login', async () => {
    at('/dashboard/finance')
    expect(await screen.findByText('LOGIN PAGE')).toBeInTheDocument()
  })

  it('shows a spinner (not content) while the session is being restored', () => {
    current = { user: null, loading: true }
    at('/dashboard')
    expect(screen.queryByText('LOGIN PAGE')).not.toBeInTheDocument()
    expect(screen.queryByText('OVERVIEW PAGE')).not.toBeInTheDocument()
  })

  it.each([
    ['PLAYER', '/dashboard/finance'], ['COACH', '/dashboard/finance'], ['ACCOUNTANT', '/dashboard/branches'],
    ['COACH', '/dashboard/inventory'], ['PLAYER', '/dashboard/branches'],
  ])('%s typing %s in the address bar is bounced back to the overview', async (role, path) => {
    current = { user: USERS[role], loading: false }
    at(path)
    expect(await screen.findByText('OVERVIEW PAGE')).toBeInTheDocument()
  })

  it.each([['OWNER', '/dashboard/branches', 'BRANCHES PAGE'], ['ACCOUNTANT', '/dashboard/finance', 'FINANCE PAGE'], ['ACCOUNTANT', '/dashboard/inventory', 'INVENTORY PAGE']])(
    '%s may open %s', async (role, path, text) => {
      current = { user: USERS[role], loading: false }
      at(path)
      expect(await screen.findByText(text)).toBeInTheDocument()
    })

  it('the sidebar only lists links the role may use', async () => {
    current = { user: USERS.PLAYER, loading: false }
    at('/dashboard')
    await act(async () => {})                    // let the notification bell's first fetch settle inside act()
    expect(screen.queryAllByText('Finance')).toHaveLength(0)
    expect(screen.queryAllByText('Branches')).toHaveLength(0)
    expect(screen.getAllByText('My Fees').length).toBeGreaterThan(0)
  })
})

describe('branch isolation in the shell', () => {
  beforeEach(() => { current = { user: null, loading: false } })
  it('a branch user sees only their own branch label; an owner sees All Branches', async () => {
    current = { user: { ...USERS.ACCOUNTANT, branch_name: 'Gulshan Branch' }, loading: false }
    const { unmount } = at('/dashboard')
    expect(await screen.findByText(/Gulshan Branch/)).toBeInTheDocument()
    expect(screen.queryByText(/All Branches/)).not.toBeInTheDocument()
    unmount()
    current = { user: USERS.OWNER, loading: false }
    at('/dashboard')
    expect(await screen.findByText(/All Branches/)).toBeInTheDocument()
  })
  it('a staff user with no branch is shown as Unassigned (never as all branches)', async () => {
    current = { user: { ...USERS.ACCOUNTANT, branch_id: null }, loading: false }
    at('/dashboard')
    expect(await screen.findByText(/Unassigned Branch/)).toBeInTheDocument()
    expect(screen.queryByText(/All Branches/)).not.toBeInTheDocument()
  })
})
