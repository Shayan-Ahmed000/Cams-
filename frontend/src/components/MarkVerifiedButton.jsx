import { useState } from 'react'
import toast from 'react-hot-toast'
import { usersApi } from '../utils/api'
import { useAuth } from '../context/AuthContext'

/**
 * Owner-only fallback when email (SMTP) is not configured:
 * marks a user's email as verified so they can log in. The action is audit-logged on the server.
 */
export default function MarkVerifiedButton({ userId, verified, onDone }) {
  const { hasRole } = useAuth()
  const [busy, setBusy] = useState(false)
  if (verified || !userId) return null
  if (!hasRole('OWNER')) return <span className="text-xs text-amber-400">Email not verified</span>

  const run = async () => {
    if (!window.confirm('Mark this email address as verified? Only do this if you know the person owns it.')) return
    setBusy(true)
    try {
      await usersApi.markEmailVerified(userId)
      toast.success('Email marked as verified')
      onDone?.()
    } catch (err) {
      const d = err.response?.data?.detail
      toast.error(typeof d === 'string' ? d : 'Could not mark as verified')
    } finally {
      setBusy(false)
    }
  }
  return (
    <button
      type="button"
      disabled={busy}
      onClick={run}
      className="rounded-lg border border-amber-500/40 px-2 py-1 text-xs text-amber-300 hover:bg-amber-500/10 disabled:opacity-50"
    >
      {busy ? '…' : 'Mark verified'}
    </button>
  )
}
