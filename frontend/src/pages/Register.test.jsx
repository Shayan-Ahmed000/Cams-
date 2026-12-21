import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
const FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }

const h = vi.hoisted(() => ({ toast: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }), register: vi.fn() }))
vi.mock('react-hot-toast', () => ({ default: h.toast }))
vi.mock('../context/AuthContext', () => ({ useAuth: () => ({ login: vi.fn(), googleLogin: vi.fn(), user: null, loading: false }) }))
vi.mock('../utils/api', async (orig) => {
  const { fakeApi } = await import('../test/helpers')
  const f = fakeApi(); f.authApi.register = h.register
  return { ...(await orig()), ...f }
})
import Register from './Register'

const field = (label) => screen.getByLabelText(new RegExp(label, 'i'))
const submit = async () => { await userEvent.click(document.querySelector('form button[type=submit]')) }

async function fill({ name = 'Ali Khan', email = 'ali@gmail.com', phone = '03001234567', password = 'Abcdef12', confirm = 'Abcdef12' } = {}) {
  await userEvent.type(field('Full name'), name)
  await userEvent.type(field('Email'), email)
  await userEvent.type(field('Phone'), phone)
  const pws = document.querySelectorAll('input[type=password]')
  await userEvent.type(pws[0], password)
  if (pws[1]) await userEvent.type(pws[1], confirm)
}

describe('Register form', () => {
  beforeEach(() => vi.clearAllMocks())

  it('rejects a malformed phone number without calling the API', async () => {
    render(<MemoryRouter future={FUTURE}><Register /></MemoryRouter>)
    await fill({ phone: '12345' })
    await submit()
    expect(await screen.findByText(/valid Pakistani mobile number/i)).toBeInTheDocument()
    expect(h.register).not.toHaveBeenCalled()
  })

  it('rejects mismatching passwords', async () => {
    render(<MemoryRouter future={FUTURE}><Register /></MemoryRouter>)
    await fill({ confirm: 'Different1' })
    await submit()
    await waitFor(() => expect(h.toast.error).toHaveBeenCalledWith('Passwords do not match'))
    expect(h.register).not.toHaveBeenCalled()
  })

  it('shows the server error when the e-mail is already registered', async () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})   // Register logs failed sign-ups on purpose
    h.register.mockRejectedValue({ response: { status: 409, data: { detail: 'Email already registered' } }, message: 'x' })
    render(<MemoryRouter future={FUTURE}><Register /></MemoryRouter>)
    await act(async () => {})                    // Google status fetch resolves inside act()
    await fill()
    await submit()
    await waitFor(() => expect(h.toast.error).toHaveBeenCalled())
    expect(JSON.stringify(h.toast.error.mock.calls)).toMatch(/already registered/i)
    expect(logged).toHaveBeenCalledWith('CAMS API Error:', expect.objectContaining({ status: 409 }))
    logged.mockRestore()
  })
})

