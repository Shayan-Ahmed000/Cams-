import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
const FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }

const h = vi.hoisted(() => ({ login: vi.fn(), toast: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }), nav: vi.fn() }))
vi.mock('../context/AuthContext', () => ({ useAuth: () => ({ login: h.login, googleLogin: vi.fn(), user: null, loading: false, logout: vi.fn() }) }))
vi.mock('react-hot-toast', () => ({ default: h.toast }))
vi.mock('react-router-dom', async (orig) => ({ ...(await orig()), useNavigate: () => h.nav }))
vi.mock('../utils/api', async (orig) => ({ ...(await orig()), ...(await import('../test/helpers')).fakeApi() }))
import Login from './Login'

const setup = () => render(<MemoryRouter future={FUTURE}><Login /></MemoryRouter>)
const submitBtn = () => document.querySelector('form button[type=submit]')

describe('Login form', () => {
  beforeEach(() => vi.clearAllMocks())

  it('empty submit shows a validation error and does not call the API', async () => {
    setup()
    await userEvent.click(submitBtn())
    expect(h.toast.error).toHaveBeenCalledWith('Email and password required')
    expect(h.login).not.toHaveBeenCalled()
  })

  it('wrong password: shows the server message and stays on the page', async () => {
    h.login.mockRejectedValue({ response: { status: 401, data: { detail: 'Invalid email or password' } } })
    setup()
    await userEvent.type(screen.getByPlaceholderText(/email/i), 'a@b.com')
    await userEvent.type(screen.getByPlaceholderText('••••••••'), 'nope')
    await userEvent.click(submitBtn())
    await waitFor(() => expect(h.toast.error).toHaveBeenCalledWith('Invalid email or password'))
    expect(h.nav).not.toHaveBeenCalled()
  })

  it('rate limited (429): shows the message instead of crashing', async () => {
    h.login.mockRejectedValue({ response: { status: 429, data: { detail: 'Too many attempts. Please wait a minute and try again.' } } })
    setup()
    await userEvent.type(screen.getByPlaceholderText(/email/i), 'a@b.com')
    await userEvent.type(screen.getByPlaceholderText('••••••••'), 'x')
    await userEvent.click(submitBtn())
    await waitFor(() => expect(h.toast.error).toHaveBeenCalledWith(expect.stringMatching(/Too many attempts/)))
  })

  it('success goes to the dashboard; the password field can be toggled', async () => {
    h.login.mockResolvedValue({ full_name: 'Shayan', role: 'OWNER' })
    setup()
    const pw = screen.getByPlaceholderText('••••••••')
    expect(pw).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByLabelText(/show password/i))
    expect(pw).toHaveAttribute('type', 'text')
    await userEvent.type(screen.getByPlaceholderText(/email/i), 'a@b.com')
    await userEvent.type(pw, 'Password1')
    await userEvent.click(submitBtn())
    await waitFor(() => expect(h.nav).toHaveBeenCalledWith('/dashboard'))
    expect(h.login).toHaveBeenCalledWith('a@b.com', 'Password1')
  })
})
