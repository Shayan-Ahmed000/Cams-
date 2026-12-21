// Auth session handling.
//
// cookie mode (default): the access + refresh tokens live in HttpOnly cookies set by the API. JavaScript never sees them,
//   so an XSS bug cannot steal them. Only two NON-secret things are kept client-side:
//     * the CSRF token (module memory only, re-fetched from /auth/csrf after a reload; useless without the HttpOnly cookie)
//     * a boolean hint "cams_session=1" in localStorage, so a public visitor does not trigger pointless 401 calls.
// token mode (explicit opt-in: VITE_AUTH_MODE=token): legacy behaviour, tokens in localStorage + Authorization header.
//   Use it only when the API cannot share a site with the frontend or cookies are blocked. It is covered by tests too.
export const AUTH_MODE = import.meta.env.VITE_AUTH_MODE === 'token' ? 'token' : 'cookie'
export const isCookieMode = () => AUTH_MODE === 'cookie'

let csrfToken = null
export const getCsrf = () => csrfToken
export const setCsrf = (t) => { csrfToken = t || null }

const HINT = 'cams_session'
export const hasSessionHint = () => {
  try { return localStorage.getItem(HINT) === '1' } catch { return false }
}
export const setSessionHint = (on) => {
  try { on ? localStorage.setItem(HINT, '1') : localStorage.removeItem(HINT) } catch { /* private mode */ }
}

// token mode helpers
const T = { a: 'cams_access_token', r: 'cams_refresh_token' }
export const tokenStore = {
  access: () => localStorage.getItem(T.a),
  refresh: () => localStorage.getItem(T.r),
  set: (a, r) => { localStorage.setItem(T.a, a); localStorage.setItem(T.r, r) },
  clear: () => { localStorage.removeItem(T.a); localStorage.removeItem(T.r); localStorage.removeItem('cams_user') },
}

export function clearSession() {
  setCsrf(null)
  setSessionHint(false)
  tokenStore.clear()          // also removes tokens left over from an older (token-mode) version
}
