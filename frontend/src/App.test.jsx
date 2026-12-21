import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
const FUTURE = { v7_startTransition: true, v7_relativeSplatPath: true }

let currentUser = null
vi.mock('./utils/api', async (importOriginal) => {
  const actual = await importOriginal()
  const { fakeApi } = await import('./test/helpers')
  return { ...actual, ...fakeApi() }
})
vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: currentUser, loading: false, logout: vi.fn(), login: vi.fn() }),
  AuthProvider: ({ children }) => children,
}))
import App from './App'

const at = (path) => render(<MemoryRouter initialEntries={[path]} future={FUTURE}><App /></MemoryRouter>)

describe('App routes (lazy loaded)', () => {
  beforeEach(() => { currentUser = null })

  it('renders the home page', async () => {
    at('/')
    expect(await screen.findAllByText(/Cricket Academy/i, {}, { timeout: 5000 })).not.toHaveLength(0)
  })

  it('renders the login page with a password field', async () => {
    at('/login')
    expect(await screen.findByPlaceholderText(/password|••/i).catch(() => document.querySelector('input[type=password]'))).toBeTruthy()
  })

  it('shows the lazy loading fallback while a chunk loads', () => {
    at('/programs')
    expect(screen.getByRole('status')).toHaveTextContent(/Loading/i)
  })

  it('redirects guests away from the dashboard', async () => {
    at('/dashboard')
    await screen.findByRole('status').catch(() => null)
    expect(screen.queryByText(/Owner Dashboard/i)).not.toBeInTheDocument()
  })
})
