import { formatDate } from '../utils/format'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Bell, CheckCheck } from 'lucide-react'
import { notificationsApi } from '../utils/api'

const PRIORITY_STYLE = {
  HIGH: 'bg-red-500/20 text-red-300',
  MEDIUM: 'bg-amber-500/20 text-amber-300',
  LOW: 'bg-slate-500/20 text-slate-300',
}

function timeAgo(value) {
  if (!value) return ''
  const then = new Date(value)
  if (Number.isNaN(then.getTime())) return ''
  const mins = Math.max(0, Math.round((Date.now() - then.getTime()) / 60000))
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  if (mins < 1440) return `${Math.round(mins / 60)} h ago`
  return formatDate(value)
}

/**
 * Bell + dropdown with the user's in-app notifications (GET /notifications, HIGH priority first).
 * Mark one as read by clicking it, or all with the check button. Only rendered for logged-in users.
 */
export default function NotificationBell({ pollMs = 60000 }) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const [unread, setUnread] = useState(0)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const box = useRef(null)

  const load = useCallback(async () => {
    try {
      const { data } = await notificationsApi.list({ limit: 20 })
      setItems(Array.isArray(data?.items) ? data.items : [])
      setUnread(Number(data?.unread ?? 0))
      setFailed(false)
    } catch {
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    const timer = setInterval(load, pollMs)
    return () => clearInterval(timer)
  }, [load, pollMs])

  useEffect(() => {
    if (!open) return undefined
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])

  const toggle = () => {
    if (!open) { setLoading(true); load() }
    setOpen(!open)
  }

  const markRead = async (n) => {
    if (n.is_read) return
    setItems((list) => list.map((x) => (x.notification_id === n.notification_id ? { ...x, is_read: 1 } : x)))
    setUnread((u) => Math.max(0, u - 1))
    try { await notificationsApi.markRead(n.notification_id) } catch { load() }
  }

  const markAll = async () => {
    setItems((list) => list.map((x) => ({ ...x, is_read: 1 })))
    setUnread(0)
    try { await notificationsApi.markAllRead() } catch { load() }
  }

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={toggle}
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-expanded={open}
        className="relative rounded-lg p-2 text-slate-300 transition hover:bg-slate-800/60 hover:text-white"
      >
        <Bell className="h-5 w-5" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-[60] mt-2 w-80 max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-white/10 bg-slate-900 shadow-2xl">
          <div className="flex items-center justify-between border-b border-white/5 px-4 py-3">
            <p className="text-sm font-semibold text-white">Notifications</p>
            <button
              type="button"
              onClick={markAll}
              disabled={unread === 0}
              className="flex items-center gap-1 text-xs text-emerald-400 hover:underline disabled:cursor-not-allowed disabled:text-slate-500 disabled:no-underline"
            >
              <CheckCheck className="h-3.5 w-3.5" /> Mark all read
            </button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {loading && items.length === 0 ? (
              <p className="px-4 py-6 text-center text-sm text-slate-400">Loading...</p>
            ) : failed && items.length === 0 ? (
              <p className="px-4 py-6 text-center text-sm text-slate-400">Could not load notifications.</p>
            ) : items.length === 0 ? (
              <p className="px-4 py-6 text-center text-sm text-slate-400">You are all caught up.</p>
            ) : (
              items.map((n) => (
                <button
                  type="button"
                  key={n.notification_id}
                  onClick={() => markRead(n)}
                  className={`block w-full border-b border-white/5 px-4 py-3 text-left transition hover:bg-slate-800/60 ${n.is_read ? 'opacity-60' : ''}`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-white">
                      {!n.is_read && <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-emerald-400" />}
                      {n.title}
                    </p>
                    <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold ${PRIORITY_STYLE[n.priority] || PRIORITY_STYLE.LOW}`}>
                      {n.priority}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{n.message}</p>
                  <p className="mt-1 text-[10px] text-slate-500">{timeAgo(n.created_at)}</p>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
