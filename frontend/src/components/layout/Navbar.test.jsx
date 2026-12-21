import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
const FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }
import { fakeApi, USERS } from '../../test/helpers'

let api
let currentUser = null
vi.mock('../../utils/api', () => ({ get notificationsApi() { return api.notificationsApi } }))
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: currentUser, logout: vi.fn() }) }))
import Navbar from './Navbar'

const renderNav = () => render(<MemoryRouter future={FUTURE}><Navbar /></MemoryRouter>)

describe('Navbar', () => {
  beforeEach(() => { api = fakeApi(); currentUser = null })

  it('renders the public links and login buttons without a bell for guests', () => {
    renderNav()
    expect(screen.getByText('Programs')).toBeInTheDocument()
    expect(screen.getByText('Login')).toBeInTheDocument()
    expect(screen.queryAllByRole('button', { name: /notifications/i })).toHaveLength(0)
    expect(api.notificationsApi.list).not.toHaveBeenCalled()
  })

  it('mounts exactly ONE notification bell (and polls once) for a logged-in user', async () => {
    currentUser = USERS.OWNER
    renderNav()
    expect(await screen.findAllByRole('button', { name: /notifications/i })).toHaveLength(1)
    expect(api.notificationsApi.list).toHaveBeenCalledTimes(1)
  })
})
