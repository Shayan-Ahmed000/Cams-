import { useEffect, useState } from 'react'
import { authApi } from '../utils/api'
import { useAuth } from '../context/AuthContext'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'

const GoogleIcon = () => (
  <svg viewBox="0 0 48 48" className="h-5 w-5" aria-hidden="true">
    <path fill="#FFC107" d="M43.6 20.1H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 8 3l5.7-5.7C34 6.1 29.3 4 24 4 13 4 4 13 4 24s9 20 20 20 20-9 20-20c0-1.3-.1-2.6-.4-3.9z"/>
    <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 8 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/>
    <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z"/>
    <path fill="#1976D2" d="M43.6 20.1H42V20H24v8h11.3c-.8 2.2-2.2 4.1-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.6-.4-3.9z"/>
  </svg>
)

export default function GoogleSignInButton() {
  const [hostNode, setHostNode] = useState(null)
  const [status, setStatus] = useState({ loading: true, configured: false, clientId: null, error: null })
  const { googleLogin } = useAuth()
  const navigate = useNavigate()

  const loadStatus = async () => {
    setStatus((s) => ({ ...s, loading: true, error: null }))
    try {
      const { data } = await authApi.googleStatus()
      const payload = data?.data ?? data
      if (payload?.configured && payload?.client_id) {
        setStatus({ loading: false, configured: true, clientId: payload.client_id, error: null })
      } else {
        setStatus({ loading: false, configured: false, clientId: null, error: null })
      }
    } catch {
      setStatus({ loading: false, configured: false, clientId: null, error: 'Could not reach the server.' })
    }
  }

  useEffect(() => {
    let active = true
    authApi.googleStatus()
      .then(({ data }) => {
        if (!active) return
        const payload = data?.data ?? data
        if (payload?.configured && payload?.client_id) {
          setStatus({ loading: false, configured: true, clientId: payload.client_id, error: null })
        } else {
          setStatus({ loading: false, configured: false, clientId: null, error: null })
        }
      })
      .catch(() => {
        if (active) {
          setStatus({ loading: false, configured: false, clientId: null, error: 'Could not reach the server.' })
        }
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (status.loading || !status.configured || !status.clientId || status.error || !hostNode) return

    let active = true

    const renderButton = () => {
      if (!active || !window.google?.accounts?.id || !hostNode) return
      window.google.accounts.id.initialize({
        client_id: status.clientId,
        auto_select: false,
        callback: async (response) => {
          try {
            const user = await googleLogin(response.credential)
            toast.success(`Welcome, ${user.full_name}`)
            navigate('/dashboard')
          } catch (error) {
            const d = error.response?.data?.detail
            toast.error(typeof d === 'string' ? d : 'Google sign-in failed')
          }
        },
      })
      hostNode.innerHTML = ''
      window.google.accounts.id.renderButton(hostNode, {
        theme: 'filled_black',
        size: 'large',
        shape: 'pill',
        text: 'continue_with',
        width: 340,
      })
    }

    if (window.google?.accounts?.id) {
      renderButton()
      return () => { active = false }
    }

    let script = document.querySelector('script[src="https://accounts.google.com/gsi/client"]')
    if (!script) {
      script = document.createElement('script')
      script.src = 'https://accounts.google.com/gsi/client'
      script.async = true
      script.defer = true
      document.head.appendChild(script)
    }

    const onLoad = () => renderButton()
    const onError = () => {
      if (active) {
        setStatus((s) => ({ ...s, error: 'Could not load Google (check your internet connection).' }))
      }
    }

    script.addEventListener('load', onLoad)
    script.addEventListener('error', onError)

    return () => {
      active = false
      script.removeEventListener('load', onLoad)
      script.removeEventListener('error', onError)
    }
  }, [status.loading, status.configured, status.clientId, status.error, hostNode, googleLogin, navigate])

  if (status.loading) return <p className="text-center text-xs text-slate-500">Checking Google sign-in…</p>

  if (status.configured && !status.error) {
    return <div className="flex min-h-[44px] justify-center" ref={setHostNode} />
  }

  if (status.configured && status.error) {
    return (
      <div className="space-y-2">
        <button
          type="button"
          onClick={() => setStatus((s) => ({ ...s, error: null }))}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-600 bg-slate-800 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-700"
        >
          <GoogleIcon /> Continue with Google
        </button>
        <p className="text-center text-xs text-amber-400">{status.error} Click to try again.</p>
      </div>
    )
  }

  return (
    <button
      type="button"
      onClick={async () => {
        await loadStatus()
        toast.error('Google sign-in is currently unavailable. Please sign in with your email and password.')
      }}
      className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-600 bg-slate-800 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-700"
    >
      <GoogleIcon /> Continue with Google
    </button>
  )
}
