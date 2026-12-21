import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { trainingApi, teamsApi, bookingsApi, branchesApi } from '../../utils/api'
import { useAuth } from '../../context/AuthContext'
import { todayISO } from '../../utils/format'

function errMsg(err, fallback = 'Request failed') {
  const d = err?.response?.data?.detail
  if (Array.isArray(d)) {
    return d.map((x) => `${(x.loc || []).filter((l) => l !== 'body').join('.') || 'field'}: ${x.msg}`).join('; ')
  }
  if (typeof d === 'string') return d
  return err?.message || fallback
}

const STATUSES = ['PRESENT', 'ABSENT', 'LATE', 'LEAVE']
const TYPES = ['NETS', 'BATTING', 'BOWLING', 'FIELDING', 'FITNESS', 'MATCH_PRACTICE', 'THEORY']
const statusColor = {
  PRESENT: 'bg-emerald-500/15 text-emerald-400',
  ABSENT: 'bg-red-500/15 text-red-400',
  LATE: 'bg-amber-500/15 text-amber-400',
  LEAVE: 'bg-slate-500/15 text-slate-300',
}

function AttendancePanel({ session, canMark }) {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [history, setHistory] = useState(null)

  const load = async () => {
    setLoading(true)
    try {
      const { data: att } = await trainingApi.attendance(session.session_id)
      if (!canMark) {
        setRows(att.map((a) => ({ player_id: a.player_id, name: a.player_name, status: a.status, notes: a.notes || '' })))
        return
      }
      let roster = []
      if (session.team_id) {
        const { data } = await teamsApi.roster(session.team_id)
        roster = data
      }
      const byId = Object.fromEntries(att.map((a) => [a.player_id, a]))
      const list = roster.map((r) => ({
        player_id: r.player_id, name: r.full_name,
        status: byId[r.player_id]?.status || 'PRESENT', notes: byId[r.player_id]?.notes || '',
        marked: !!byId[r.player_id],
      }))
      att.forEach((a) => {
        if (!list.find((l) => l.player_id === a.player_id)) {
          list.push({ player_id: a.player_id, name: a.player_name, status: a.status, notes: a.notes || '', marked: true })
        }
      })
      setRows(list)
    } catch (err) {
      toast.error(errMsg(err, 'Failed to load attendance'))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [session.session_id])

  const setRow = (id, patch) => setRows(rows.map((r) => (r.player_id === id ? { ...r, ...patch } : r)))

  const save = async () => {
    if (!rows.length) return
    setSaving(true)
    try {
      await trainingApi.markAttendance(session.session_id, rows.map((r) => ({
        player_id: r.player_id, status: r.status, notes: r.notes || null,
      })))
      toast.success('Attendance saved')
      load()
      if (history) loadHistory()
    } catch (err) {
      toast.error(errMsg(err, 'Failed to save attendance'))
    } finally {
      setSaving(false)
    }
  }

  const loadHistory = async () => {
    try {
      const { data } = await trainingApi.attendanceHistory(session.session_id)
      setHistory(data)
    } catch (err) {
      toast.error(errMsg(err, 'Failed to load history'))
    }
  }

  if (loading) return <p className="mt-3 text-sm text-slate-400">Loading…</p>

  if (!canMark) {
    return (
      <div className="mt-3 border-t border-white/5 pt-3 text-sm">
        {rows.length === 0 ? <p className="text-slate-400">No attendance recorded yet</p> : rows.map((r) => (
          <div key={r.player_id} className="flex items-center justify-between py-1">
            <span className="text-slate-300">{r.name}</span>
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${statusColor[r.status] || ''}`}>{r.status}</span>
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="mt-3 border-t border-white/5 pt-3">
      {rows.length === 0 ? (
        <p className="text-sm text-slate-400">{session.team_id ? 'No players on this team roster' : 'This session has no team, so there is no roster'}</p>
      ) : (
        <div className="space-y-2">
          {rows.map((r) => (
            <div key={r.player_id} className="grid gap-2 sm:grid-cols-[1fr_8rem_1fr] sm:items-center">
              <span className="text-sm text-white">{r.name}</span>
              <select
                aria-label={`Status for ${r.name}`}
                value={r.status}
                onChange={(e) => setRow(r.player_id, { status: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-slate-900/60 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
              >
                {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              <input
                aria-label={`Notes for ${r.name}`}
                value={r.notes}
                onChange={(e) => setRow(r.player_id, { notes: e.target.value })}
                placeholder="Notes"
                className="w-full rounded-xl border border-slate-700 bg-slate-900/60 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 outline-none focus:border-emerald-500"
              />
            </div>
          ))}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {rows.length > 0 && <Button onClick={save} loading={saving}>Save Attendance</Button>}
        <Button variant="outline" onClick={() => (history ? setHistory(null) : loadHistory())}>
          {history ? 'Hide History' : 'History'}
        </Button>
      </div>
      {history && (
        <div className="mt-3 overflow-x-auto rounded-xl border border-white/5">
          {history.length === 0 ? <p className="p-3 text-sm text-slate-400">No corrections yet</p> : (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900/80 text-slate-400">
                <tr><th className="px-3 py-2">Player</th><th className="px-3 py-2">Change</th><th className="px-3 py-2">By</th><th className="px-3 py-2">When</th></tr>
              </thead>
              <tbody>
                {history.map((h, i) => (
                  <tr key={h.audit_id ?? i} className="border-t border-white/5">
                    <td className="px-3 py-2 text-white">{h.player_name}</td>
                    <td className="px-3 py-2 text-slate-300">{h.old_status} → {h.new_status}</td>
                    <td className="px-3 py-2 text-slate-400">{h.changed_by_name}</td>
                    <td className="px-3 py-2 text-slate-400">{String(h.changed_at).replace('T', ' ').slice(0, 16)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

export default function TrainingPage() {
  const { user, hasRole } = useAuth()
  const canManage = !!hasRole('OWNER', 'BRANCH_MANAGER', 'COACH')
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [branches, setBranches] = useState([])
  const [teams, setTeams] = useState([])
  const [grounds, setGrounds] = useState([])
  const [form, setForm] = useState({
    branch_id: user?.branch_id ? String(user.branch_id) : '', team_id: '', ground_id: '', title: '',
    session_date: '', start_time: '', end_time: '', session_type: 'NETS',
  })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [open, setOpen] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await trainingApi.sessions({})
      setSessions(Array.isArray(data) ? data : data?.items || [])
    } catch (err) {
      toast.error(errMsg(err, 'Failed to load training sessions'))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [])

  useEffect(() => {
    if (!canManage) return
    branchesApi.list().then((r) => {
      const list = Array.isArray(r.data) ? r.data : r.data?.items || []
      setBranches(list)
      setForm((f) => (f.branch_id ? f : { ...f, branch_id: list[0] ? String(list[0].branch_id) : '' }))
    }).catch(() => {})
  }, [canManage])

  useEffect(() => {
    if (!canManage || !form.branch_id) return
    teamsApi.list({ branch_id: form.branch_id }).then((r) => setTeams(Array.isArray(r.data) ? r.data : r.data?.items || [])).catch(() => setTeams([]))
    bookingsApi.grounds({ branch_id: form.branch_id }).then((r) => setGrounds(Array.isArray(r.data) ? r.data : r.data?.items || [])).catch(() => setGrounds([]))
  }, [canManage, form.branch_id])

  const handleCreate = async (e) => {
    e.preventDefault()
    const eMap = {}
    if (!form.title || form.title.trim().length < 2) eMap.title = 'Min 2 characters'
    if (!form.branch_id) eMap.branch_id = 'Required'
    if (!form.session_date) eMap.session_date = 'Required'
    if (!form.start_time) eMap.start_time = 'Required'
    if (!form.end_time) eMap.end_time = 'Required'
    if (form.start_time && form.end_time && form.end_time <= form.start_time) eMap.end_time = 'End time must be after start time'
    setErrors(eMap)
    if (Object.keys(eMap).length) return
    setSaving(true)
    try {
      await trainingApi.createSession({
        branch_id: Number(form.branch_id),
        team_id: form.team_id ? Number(form.team_id) : null,
        ground_id: form.ground_id ? Number(form.ground_id) : null,
        title: form.title.trim(),
        session_date: form.session_date,
        start_time: form.start_time,
        end_time: form.end_time,
        session_type: form.session_type,
      })
      toast.success('Session scheduled')
      setShowForm(false)
      setForm({ ...form, title: '', session_date: '', start_time: '', end_time: '', team_id: '', ground_id: '' })
      load()
    } catch (err) {
      toast.error(errMsg(err, 'Failed to schedule session'))
    } finally {
      setSaving(false)
    }
  }

  const setStatus = async (s, status) => {
    setBusyId(s.session_id)
    try {
      await trainingApi.updateSession(s.session_id, { status })
      toast.success(`Session ${status.toLowerCase()}`)
      load()
    } catch (err) {
      toast.error(errMsg(err, 'Failed to update session'))
    } finally {
      setBusyId(null)
    }
  }

  const f = (k) => (e) => setForm({ ...form, [k]: e.target.value, ...(k === 'branch_id' ? { team_id: '', ground_id: '' } : {}) })

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Training Sessions</h2>
        {canManage && <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Schedule Session'}</Button>}
      </div>

      {showForm && canManage && (
        <Card className="mb-6" hover={false}>
          <h3 className="mb-4 font-semibold text-white">Schedule Session</h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <Input label="Title" name="title" value={form.title} onChange={f('title')} error={errors.title} />
            <Select label="Branch" name="branch_id" value={form.branch_id} onChange={f('branch_id')} error={errors.branch_id} disabled={hasRole('BRANCH_MANAGER', 'COACH') && !!user?.branch_id}>
              {branches.length === 0 && form.branch_id && <option value={form.branch_id}>Branch {form.branch_id}</option>}
              {branches.map((b) => <option key={b.branch_id} value={b.branch_id}>{b.name}</option>)}
            </Select>
            <Select label="Team" name="team_id" value={form.team_id} onChange={f('team_id')}>
              <option value="">No team</option>
              {teams.map((t) => <option key={t.team_id} value={t.team_id}>{t.name}</option>)}
            </Select>
            <Select label="Ground" name="ground_id" value={form.ground_id} onChange={f('ground_id')}>
              <option value="">No ground</option>
              {grounds.map((g) => <option key={g.ground_id} value={g.ground_id}>{g.name}</option>)}
            </Select>
            <Input label="Date" name="session_date" type="date" min={todayISO()} value={form.session_date} onChange={f('session_date')} error={errors.session_date} />
            <Select label="Session Type" name="session_type" value={form.session_type} onChange={f('session_type')}>
              {TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ')}</option>)}
            </Select>
            <Input label="Start Time" name="start_time" type="time" value={form.start_time} onChange={f('start_time')} error={errors.start_time} />
            <Input label="End Time" name="end_time" type="time" value={form.end_time} onChange={f('end_time')} error={errors.end_time} />
            <div className="sm:col-span-2">
              <Button type="submit" loading={saving}>Schedule</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : sessions.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {sessions.map((s) => {
            const isOpen = open === s.session_id
            const active = s.status === 'SCHEDULED' || s.status === 'ONGOING'
            return (
              <Card key={s.session_id} className={isOpen ? 'sm:col-span-2 lg:col-span-3' : ''}>
                <p className="font-semibold text-white">{s.title}</p>
                <p className="text-sm text-slate-400">{s.session_date} · {String(s.start_time).slice(0, 5)}–{String(s.end_time).slice(0, 5)}</p>
                <p className="text-xs text-emerald-400">{s.session_type} · {s.status}{s.team_name ? ` · ${s.team_name}` : ''}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button variant="outline" className="!px-3 !py-1.5" onClick={() => setOpen(isOpen ? null : s.session_id)}>
                    {isOpen ? 'Close' : canManage ? 'Attendance' : 'My Attendance'}
                  </Button>
                  {canManage && active && (
                    <>
                      <Button variant="outline" className="!px-3 !py-1.5" loading={busyId === s.session_id} onClick={() => setStatus(s, 'COMPLETED')}>Complete</Button>
                      <Button variant="danger" className="!px-3 !py-1.5" loading={busyId === s.session_id} onClick={() => setStatus(s, 'CANCELLED')}>Cancel</Button>
                    </>
                  )}
                </div>
                {isOpen && <AttendancePanel session={s} canMark={canManage} />}
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
