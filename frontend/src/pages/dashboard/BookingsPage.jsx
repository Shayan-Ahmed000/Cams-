import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { bookingsApi } from '../../utils/api'
import { useAuth } from '../../context/AuthContext'
import { asList } from '../../utils/format'
import { getTodayISO } from '../../utils/validators'

const STATUS_INFO = {
  CONFIRMED: { label: 'Confirmed', note: 'Slot is reserved', badge: 'bg-emerald-500/15 text-emerald-400' },
  CANCELLED: { label: 'Cancelled', note: 'Slot is free again', badge: 'bg-slate-500/20 text-slate-400' },
  COMPLETED: { label: 'Completed', note: 'Session took place', badge: 'bg-blue-500/15 text-blue-400' },
}

function errMsg(err, fallback = 'Request failed') {
  const d = err?.response?.data?.detail
  if (Array.isArray(d)) {
    return d.map((x) => `${(x.loc || []).filter((l) => l !== 'body').join('.') || 'field'}: ${x.msg}`).join('; ')
  }
  if (typeof d === 'string') return d
  return err?.message || fallback
}

const PURPOSES = ['TRAINING', 'MATCH', 'TRIAL', 'RENTAL', 'MAINTENANCE']

export default function BookingsPage() {
  const { hasRole } = useAuth()
  const canManage = !!hasRole('OWNER', 'BRANCH_MANAGER', 'COACH')
  const canComplete = !!hasRole('OWNER', 'BRANCH_MANAGER')
  const purposes = hasRole('COACH') ? PURPOSES.filter((p) => !['RENTAL', 'MAINTENANCE'].includes(p)) : PURPOSES
  const [items, setItems] = useState([])
  const [grounds, setGrounds] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ ground_id: '', booking_date: '', start_time: '', end_time: '', purpose: 'TRAINING' })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [busyId, setBusyId] = useState(null)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await bookingsApi.list({})
      setItems(asList(data))
    } catch (err) {
      toast.error(errMsg(err, 'Failed to load Ground Bookings'))
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [])

  useEffect(() => {
    if (!canManage) return
    bookingsApi.grounds({}).then((r) => {
      const list = asList(r.data)
      setGrounds(list)
      setForm((f) => (f.ground_id || !list[0] ? f : { ...f, ground_id: String(list[0].ground_id) }))
    }).catch(() => toast.error('Failed to load grounds'))
  }, [canManage])

  const handleCreate = async (e) => {
    e.preventDefault()
    const eMap = {}
    if (!form.ground_id) eMap.ground_id = 'Required'
    if (!form.booking_date) eMap.booking_date = 'Required'
    if (!form.start_time) eMap.start_time = 'Required'
    if (!form.end_time) eMap.end_time = 'Required'
    if (form.booking_date && form.booking_date < getTodayISO()) eMap.booking_date = 'Date cannot be in the past'
    if (form.start_time && form.end_time && form.end_time <= form.start_time) eMap.end_time = 'End time must be after start time'
    if (form.start_time && form.end_time && form.end_time > form.start_time) {
      const mins = (Number(form.end_time.slice(0, 2)) * 60 + Number(form.end_time.slice(3, 5))) - (Number(form.start_time.slice(0, 2)) * 60 + Number(form.start_time.slice(3, 5)))
      if (mins < 30) eMap.end_time = 'A booking must be at least 30 minutes'
    }
    setErrors(eMap)
    if (Object.keys(eMap).length) return
    setSaving(true)
    try {
      await bookingsApi.create({ ...form, ground_id: Number(form.ground_id) })
      toast.success('Ground booked')
      setShowForm(false)
      setForm({ ...form, booking_date: '', start_time: '', end_time: '' })
      load()
    } catch (err) {
      toast.error(errMsg(err, 'Failed to book ground'))
    } finally {
      setSaving(false)
    }
  }

  const cancel = async (b) => {
    if (!window.confirm(`Cancel the booking for ${b.ground_name} on ${b.booking_date}? The slot will become free again.`)) return
    setBusyId(b.booking_id)
    try {
      await bookingsApi.cancel(b.booking_id)
      toast.success('Booking cancelled')
      load()
    } catch (err) {
      toast.error(errMsg(err, 'Failed to cancel booking'))
    } finally {
      setBusyId(null)
    }
  }

  const complete = async (b) => {
    setBusyId(b.booking_id)
    try {
      await bookingsApi.complete(b.booking_id)
      toast.success('Booking marked as completed')
      load()
    } catch (err) {
      toast.error(errMsg(err, 'Failed to complete booking'))
    } finally {
      setBusyId(null)
    }
  }

  const f = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Ground Bookings</h2>
        {canManage && <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Book Ground'}</Button>}
      </div>

      {showForm && canManage && (
        <Card className="mb-6" hover={false}>
          <h3 className="mb-4 font-semibold text-white">Book Ground</h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <Select label="Ground" name="ground_id" value={form.ground_id} onChange={f('ground_id')} error={errors.ground_id}>
              {grounds.map((g) => <option key={g.ground_id} value={g.ground_id}>{g.name}{g.branch_name ? ` (${g.branch_name})` : ''}</option>)}
            </Select>
            <Select label="Purpose" name="purpose" value={form.purpose} onChange={f('purpose')}>
              {purposes.map((p) => <option key={p} value={p}>{p}</option>)}
            </Select>
            <Input label="Date" name="booking_date" type="date" min={getTodayISO()} value={form.booking_date} onChange={f('booking_date')} error={errors.booking_date} />
            <div className="grid grid-cols-2 gap-3">
              <Input label="Start Time" name="start_time" type="time" value={form.start_time} onChange={f('start_time')} error={errors.start_time} />
              <Input label="End Time" name="end_time" type="time" value={form.end_time} onChange={f('end_time')} error={errors.end_time} />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" loading={saving}>Book</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((b) => {
            const info = STATUS_INFO[b.status] || { label: b.status, note: '', badge: 'bg-slate-500/20 text-slate-400' }
            const cancelled = b.status === 'CANCELLED'
            return (
              <Card key={b.booking_id} className={cancelled ? 'opacity-60' : ''}>
                <div className="flex items-start justify-between gap-2">
                  <p className={`font-semibold ${cancelled ? 'text-slate-400 line-through' : 'text-white'}`}>{b.ground_name}</p>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${info.badge}`}>{info.label}</span>
                </div>
                <p className="text-sm text-slate-400">{b.booking_date} · {String(b.start_time || '').slice(0, 5)}–{String(b.end_time || '').slice(0, 5)}</p>
                <p className="text-xs text-slate-400">{b.purpose}{info.note ? ` · ${info.note}` : ''}</p>
                {canManage && b.status === 'CONFIRMED' && (
                  <div className="mt-3 flex gap-2">
                    {canComplete && (
                      <Button variant="outline" className="!px-3 !py-1.5" loading={busyId === b.booking_id} onClick={() => complete(b)}>Mark completed</Button>
                    )}
                    <Button variant="danger" className="!px-3 !py-1.5" loading={busyId === b.booking_id} onClick={() => cancel(b)}>Cancel</Button>
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
