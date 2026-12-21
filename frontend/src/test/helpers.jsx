import { vi } from 'vitest'

export const USERS = {
  OWNER: { user_id: 1, role: 'OWNER', full_name: 'Shayan Ahmed', branch_id: null, email: 'owner@shayancricket.pk' },
  ACCOUNTANT: { user_id: 5, role: 'ACCOUNTANT', full_name: 'Acc Ountant', branch_id: 1, email: 'accounts.gulshan@shayancricket.pk' },
  COACH: { user_id: 3, role: 'COACH', full_name: 'Coach Asif', branch_id: 1, email: 'coach.asif@shayancricket.pk' },
  PLAYER: { user_id: 9, role: 'PLAYER', full_name: 'Player Ahmed', branch_id: 1, email: 'player.ahmed@email.com' },
}

/** A fake `utils/api` module: every method resolves to an empty list-like payload and is a vi.fn() spy. */
export function fakeApi() {
  const ok = () => vi.fn().mockResolvedValue({ data: [] })
  const group = (...names) => Object.fromEntries(names.map((n) => [n, ok()]))
  return {
    authApi: {
      googleStatus: vi.fn().mockResolvedValue({ data: { configured: false, message: 'not configured', setup_steps: [] } }),
      login: vi.fn(), register: vi.fn(), me: vi.fn().mockResolvedValue({ data: {} }),
    },
    branchesApi: group('list'),
    playersApi: { list: vi.fn().mockResolvedValue({ data: { items: [], total: 0 } }) },
    coachesApi: group('list'),
    teamsApi: group('list'),
    trialsApi: group('list'),
    financeApi: {
      reconciliation: vi.fn().mockResolvedValue({ data: { net_collected: 1000, pending_cash_amount: 0 } }),
      playerFees: vi.fn().mockResolvedValue({ data: [] }),
    },
    scoringApi: group('matches'),
    trainingApi: group('sessions'),
    notificationsApi: {
      list: vi.fn().mockResolvedValue({
        data: {
          total: 2, unread: 2,
          items: [
            { notification_id: 1, title: 'Refund approved', message: 'Rs. 200', priority: 'HIGH', is_read: 0, created_at: new Date().toISOString() },
            { notification_id: 2, title: 'Trial result', message: 'Accepted', priority: 'MEDIUM', is_read: 0, created_at: new Date().toISOString() },
          ],
        },
      }),
      markRead: vi.fn().mockResolvedValue({ data: {} }),
      markAllRead: vi.fn().mockResolvedValue({ data: {} }),
    },
  }
}
