import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { fakeApi, USERS } from '../../test/helpers'

let api
let currentUser
const { NAMES, holder } = vi.hoisted(() => ({
  NAMES: ['branchesApi', 'playersApi', 'coachesApi', 'teamsApi', 'trialsApi', 'financeApi', 'scoringApi', 'trainingApi'],
  holder: { api: null },
}))
vi.mock('../../utils/api', () => Object.fromEntries(NAMES.map((n) => [n, new Proxy({}, { get: (_, fn) => holder.api[n][fn] })])))
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ user: currentUser }) }))
import Overview from './Overview'

const calls = () => Object.fromEntries(
  Object.entries(api).filter(([g]) => NAMES.includes(g)).flatMap(([group, fns]) =>
    Object.entries(fns).map(([name, fn]) => [`${group}.${name}`, fn.mock.calls.length])))

describe('Overview role gating', () => {
  beforeEach(() => { api = fakeApi(); holder.api = api })

  it('ACCOUNTANT never calls endpoints that answer 403 for that role', async () => {
    currentUser = USERS.ACCOUNTANT
    render(<Overview />)
    await waitFor(() => expect(api.financeApi.reconciliation).toHaveBeenCalled())
    const c = calls()
    expect(c['trainingApi.sessions']).toBe(0)
    expect(c['scoringApi.matches']).toBe(0)
    expect(c['branchesApi.list']).toBe(0)
    expect(c['coachesApi.list']).toBe(0)
    expect(c['teamsApi.list']).toBe(0)
    expect(c['trialsApi.list']).toBe(0)
    expect(c['playersApi.list']).toBeGreaterThan(0)
    expect(c['financeApi.playerFees']).toBeGreaterThan(0)
  })

  it('OWNER loads everything', async () => {
    currentUser = USERS.OWNER
    render(<Overview />)
    await waitFor(() => expect(api.financeApi.reconciliation).toHaveBeenCalled())
    const c = calls()
    for (const k of ['trainingApi.sessions', 'scoringApi.matches', 'branchesApi.list', 'coachesApi.list',
      'teamsApi.list', 'trialsApi.list', 'financeApi.playerFees', 'playersApi.list']) {
      expect(c[k], k).toBeGreaterThan(0)
    }
  })

  it('PLAYER only reads what a player may read (no finance, no staff lists)', async () => {
    currentUser = USERS.PLAYER
    render(<Overview />)
    await waitFor(() => expect(api.trainingApi.sessions).toHaveBeenCalled())
    const c = calls()
    expect(c['financeApi.reconciliation']).toBe(0)
    expect(c['financeApi.playerFees']).toBe(0)
    expect(c['coachesApi.list']).toBe(0)
    expect(c['branchesApi.list']).toBe(0)
  })

  it('COACH reads sessions, matches and pending trials only', async () => {
    currentUser = USERS.COACH
    render(<Overview />)
    await waitFor(() => expect(api.trialsApi.list).toHaveBeenCalled())
    const c = calls()
    expect(c['trainingApi.sessions']).toBeGreaterThan(0)
    expect(c['financeApi.reconciliation']).toBe(0)
    expect(c['teamsApi.list']).toBe(0)
  })

  it('renders without crashing and shows the dashboard heading', async () => {
    currentUser = USERS.ACCOUNTANT
    render(<Overview />)
    expect(await screen.findByText(/Dashboard/i)).toBeInTheDocument()
  })
})
