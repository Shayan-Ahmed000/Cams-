import { createContext, useContext, useState, useEffect, useCallback } from 'react'
import { authApi } from '../utils/api'
import { isCookieMode, setCsrf, setSessionHint, hasSessionHint, tokenStore, clearSession } from '../utils/authSession'

const AuthContext = createContext(null)

// Cookie mode keeps NOTHING secret in the browser storage and no user object either (it is re-read from /auth/me).
// Token mode (VITE_AUTH_MODE=token) is the explicit legacy fallback.
const readCachedUser = () => {
  if (isCookieMode()) return null
  try {
    const raw = localStorage.getItem('cams_user')
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readCachedUser)
  const [loading, setLoading] = useState(true)

  // Called with the login / google response body.
  const persist = (data) => {
    if (isCookieMode()) {
      setCsrf(data.csrf_token)
      setSessionHint(true)
    } else {
      tokenStore.set(data.access_token, data.refresh_token)
      localStorage.setItem('cams_user', JSON.stringify(data.user))
    }
    setUser(data.user)
    return data.user
  }

  const login = async (email, password) => {
    const { data } = await authApi.login(email, password)
    return persist(data)
  }

  const googleLogin = useCallback(async (idToken) => {
    const { data } = await authApi.googleLogin(idToken)
    return persist(data)
  }, [])

  const logout = async () => {
    try { await authApi.logout() } catch { /* ignore */ }
    clearSession()
    setUser(null)
  }

  const refreshMe = useCallback(async () => {
    if (isCookieMode()) tokenStore.clear()          // drop tokens an older (localStorage) version may have left behind
    const signedIn = isCookieMode() ? hasSessionHint() : !!tokenStore.access()
    if (!signedIn) {
      setLoading(false)
      return
    }
    try {
      if (isCookieMode()) {
        const { data: c } = await authApi.csrf()      // 401 -> the api client refreshes the cookies once and retries
        setCsrf(c.csrf_token)
      }
      const { data } = await authApi.me()
      if (!isCookieMode()) localStorage.setItem('cams_user', JSON.stringify(data))
      setUser(data)
    } catch {
      clearSession()
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshMe()
  }, [refreshMe])

  const hasRole = (...roles) => user && roles.includes(user.role)

  return (
    <AuthContext.Provider value={{ user, loading, login, googleLogin, logout, hasRole, refreshMe, persist }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
