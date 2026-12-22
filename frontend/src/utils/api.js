import axios from 'axios'

import { isCookieMode, getCsrf, setCsrf, setSessionHint, tokenStore, clearSession } from './authSession'

const BASE = import.meta.env.VITE_API_URL || '/api/v1'
const UNSAFE = new Set(['post', 'put', 'patch', 'delete'])
const NO_REFRESH = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout', '/auth/forgot-password',
  '/auth/reset-password', '/auth/verify-email', '/auth/resend-verification', '/auth/google']

const api = axios.create({
  baseURL: BASE,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: isCookieMode(),
})

api.interceptors.request.use((config) => {
  if (isCookieMode()) {
    const csrf = getCsrf()
    if (csrf && UNSAFE.has((config.method || 'get').toLowerCase())) config.headers['X-CSRF-Token'] = csrf
  } else {
    const token = tokenStore.access()
    if (token) config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// One refresh at a time: parallel 401s share the same request (the server rotates the refresh token on every use).
let refreshing = null
function refreshSession() {
  if (!refreshing) {
    refreshing = (async () => {
      if (isCookieMode()) {
        const { data } = await axios.post(`${BASE}/auth/refresh`, null,
          { withCredentials: true, headers: { 'X-Requested-With': 'CAMS' } })
        setCsrf(data.csrf_token)
        return data
      }
      const refresh = tokenStore.refresh()
      if (!refresh) throw new Error('no refresh token')
      const { data } = await axios.post(`${BASE}/auth/refresh`, { refresh_token: refresh })
      tokenStore.set(data.access_token, data.refresh_token)
      return data
    })().finally(() => { refreshing = null })
  }
  return refreshing
}

api.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config
    const url = original?.url || ''
    if (error.response?.status === 401 && original && !original._retry && !NO_REFRESH.some((p) => url.startsWith(p))) {
      original._retry = true
      try {
        const data = await refreshSession()
        if (isCookieMode()) {
          if (UNSAFE.has((original.method || 'get').toLowerCase())) original.headers['X-CSRF-Token'] = getCsrf()
        } else {
          original.headers.Authorization = `Bearer ${data.access_token}`
        }
        return api(original)
      } catch {
        clearSession()
        if (!['/login', '/register'].includes(window.location.pathname)) { window.location.href = '/login' }
      }
    }
    return Promise.reject(error)
  }
)

export default api

// Auth
export const authApi = {
  register: (payload) => api.post('/auth/register', payload),
  verifyEmail: (email, code) => api.post('/auth/verify-email', { email, code }),
  resendVerification: (email) => api.post('/auth/resend-verification', { email }),
  login: (email, password) => api.post('/auth/login', { email, password }),
  logout: () => (isCookieMode()
    ? api.post('/auth/logout', null, { headers: { 'X-Requested-With': 'CAMS' } })
    : api.post('/auth/logout', { refresh_token: tokenStore.refresh() })),
  csrf: () => api.get('/auth/csrf'),
  me: () => api.get('/auth/me'),
  forgotPassword: (email) => api.post('/auth/forgot-password', { email }),
  resetPassword: (token, new_password) => api.post('/auth/reset-password', { token, new_password }),
  googleStatus: () => api.get('/auth/google-status'),
  googleLogin: (id_token) => api.post('/auth/google', { id_token }),
}

// Core
export const branchesApi = {
  list: () => api.get('/branches'),
  get: (id) => api.get(`/branches/${id}`),
  create: (data) => api.post('/branches', data),
  update: (id, data) => api.patch(`/branches/${id}`, data),
}

export const playersApi = {
  list: (params) => api.get('/players', { params }),
  get: (id) => api.get(`/players/${id}`),
  create: (data) => api.post('/players', data),
  update: (id, data) => api.patch(`/players/${id}`, data),
  lookup: (jersey_number, branch_id) => api.get('/players/lookup', { params: { jersey_number, branch_id } }),
  search: (q, branch_id) => api.get('/players/search', { params: { q, branch_id } }),
}

export const coachesApi = {
  list: (params) => api.get('/coaches', { params }),
  create: (data) => api.post('/coaches', data),
}

export const teamsApi = {
  list: (params) => api.get('/teams', { params }),
  create: (data) => api.post('/teams', data),
  roster: (id) => api.get(`/teams/${id}/roster`),
  addRoster: (id, data) => api.post(`/teams/${id}/roster`, data),
  ageGroups: () => api.get('/teams/age-groups'),
  removeRoster: (id, playerId) => api.delete(`/teams/${id}/roster/${playerId}`),
}

export const trainingApi = {
  sessions: (params) => api.get('/training/sessions', { params }),
  createSession: (data) => api.post('/training/sessions', data),
  attendance: (id) => api.get(`/training/sessions/${id}/attendance`),
  markAttendance: (id, records) => api.post(`/training/sessions/${id}/attendance`, { records }),
  updateSession: (id, data) => api.patch(`/training/sessions/${id}`, data),
  attendanceHistory: (id) => api.get(`/training/sessions/${id}/attendance-history`),
  rotation: (id, params) => api.get(`/training/sessions/${id}/rotation`, { params }),
}

export const trialsApi = {
  apply: (data) => api.post('/trials/apply', data),
  list: (params) => api.get('/trials', { params }),
  evaluate: (id, data) => api.patch(`/trials/${id}/evaluate`, data),
  convert: (id, data) => api.post(`/trials/${id}/convert`, data),
  queue: (params) => api.get('/trials/queue', { params }),
  queueNext: (params) => api.post('/trials/queue/next', null, { params }),
}

export const bookingsApi = {
  grounds: (params) => api.get('/bookings/grounds', { params }),
  list: (params) => api.get('/bookings', { params }),
  create: (data) => api.post('/bookings', data),
  cancel: (id) => api.post(`/bookings/${id}/cancel`),
  complete: (id) => api.post(`/bookings/${id}/complete`),
}

export const financeApi = {
  feeStructures: (params) => api.get('/finance/fee-structures', { params }),
  playerFees: (params) => api.get('/finance/player-fees', { params }),
  assignFee: (data) => api.post('/finance/player-fees', data),
  cashPayment: (data) => api.post('/finance/payments/cash', data),
  confirmCash: (id, data) => api.post(`/finance/payments/${id}/confirm-cash`, data || {}),
  onlinePayment: (data) => api.post('/finance/payments/online', data),
  sandboxCallback: (data) => api.post('/finance/payments/callback/sandbox', data),
  // Demo button (backend answers 404 unless DEBUG=true): the public webhook above needs a signed request
  simulateSandbox: (data) => api.post('/finance/payments/simulate-sandbox', data),
  payments: (params) => api.get('/finance/payments', { params }),
  receipt: (id) => api.get(`/finance/payments/${id}/receipt`),
  refunds: (params) => api.get('/finance/refunds', { params }),
  requestRefund: (data) => api.post('/finance/refunds', data),
  refundAction: (id, data) => api.post(`/finance/refunds/${id}/action`, data),
  inventory: (params) => api.get('/finance/inventory', { params }),
  createItem: (data) => api.post('/finance/inventory', data),
  orders: (params) => api.get('/finance/orders', { params }),
  createOrder: (data) => api.post('/finance/orders', data),
  collectCod: (id, data) => api.post(`/finance/orders/${id}/collect-cod`, data || {}),
  reconciliation: (params) => api.get('/finance/reconciliation', { params }),
}

export const scoringApi = {
  matches: (params) => api.get('/matches', { params }),
  createMatch: (data) => api.post('/matches', data),
  getMatch: (id) => api.get(`/matches/${id}`),
  toss: (id, data) => api.post(`/matches/${id}/toss`, data),
  delivery: (id, data) => api.post(`/matches/${id}/deliveries`, data),
  undo: (id, reason) => api.post(`/matches/${id}/undo`, null, { params: { reason } }),
  scorecard: (id) => api.get(`/matches/${id}/scorecard`),
  tournaments: (params) => api.get('/tournaments', { params }),
  createTournament: (data) => api.post('/tournaments', data),
  pointsTable: (id) => api.get(`/tournaments/${id}/points-table`),
  bracket: (id) => api.get(`/tournaments/${id}/bracket`),
  playerStats: (id) => api.get(`/stats/players/${id}`),
  leaderboard: (params) => api.get('/stats/leaderboard', { params }),
}

export const staffApi = {
  list: (params) => api.get('/staff', { params }),
  create: (payload) => api.post('/staff', payload),
}

export const usersApi = {
  markEmailVerified: (userId) => api.post(`/users/${userId}/mark-email-verified`),
}

export const notificationsApi = {
  list: (params) => api.get('/notifications', { params }),
  markRead: (id) => api.patch(`/notifications/${id}/read`),
  markAllRead: () => api.post('/notifications/read-all'),
}

