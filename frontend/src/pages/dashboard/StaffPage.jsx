import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { staffApi, branchesApi } from '../../utils/api'
import { mobileInputProps, getNameError, sanitizeName, sanitizePhone, getPasswordError, getEmailError, getMobileError } from '../../utils/validators'
import { asList } from '../../utils/format'
import MarkVerifiedButton from '../../components/MarkVerifiedButton'
import { notifyVerification } from '../../utils/verification'
import { useAuth } from '../../context/AuthContext'

const empty = { full_name: '', email: '', password: '', phone: '', role: 'ACCOUNTANT', branch_id: '' }

function fieldErrors(err) {
  const d = err.response?.data?.detail
  if (!Array.isArray(d)) return null
  const map = {}
  d.forEach((x) => { const f = x.loc?.[x.loc.length - 1]; if (f) map[f] = (x.msg || 'Invalid').replace(/^Value error, /, '') })
  return map
}

export default function StaffPage() {
  const { user, hasRole } = useAuth()
  const isOwner = hasRole('OWNER')
  const [items, setItems] = useState([])
  const [branches, setBranches] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const load = () => {
    setLoading(true)
    staffApi.list().then(({ data }) => setItems(asList(data))).catch(() => toast.error('Could not load staff')).finally(() => setLoading(false))
  }
  useEffect(() => { load(); branchesApi.list().then(({ data }) => setBranches(asList(data))).catch(() => {}) }, [])

  const submit = async (e) => {
    e.preventDefault()
    const branchId = isOwner ? form.branch_id : user?.branch_id
    const errs = {}
    const ne = getNameError(form.full_name, 'Full name')
    if (ne) errs.full_name = ne
    const ee = getEmailError(form.email)
    if (ee) errs.email = ee
    const pwe = getPasswordError(form.password)
    if (pwe) errs.password = pwe
    if (form.phone && getMobileError(form.phone)) errs.phone = getMobileError(form.phone)
    if (!branchId) errs.branch_id = 'Select a branch'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    try {
      const { data } = await staffApi.create({ ...form, phone: form.phone || null, branch_id: Number(branchId) })
      toast.success(`${form.role === 'BRANCH_MANAGER' ? 'Branch manager' : 'Accountant'} added`)
      notifyVerification(data, form.email)
      setShowForm(false); setForm(empty); setErrors({}); load()
    } catch (err) {
      const fe = fieldErrors(err)
      if (fe) { setErrors(fe); toast.error('Please fix the highlighted fields') }
      else { const d = err.response?.data?.detail; toast.error(typeof d === 'string' ? d : 'Could not add staff') }
    } finally { setSaving(false) }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-white">Staff (Managers &amp; Accountants)</h1>
        <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Add Staff'}</Button>
      </div>

      {showForm && (
        <Card className="mb-6">
          <h3 className="mb-1 font-semibold text-white">Add Staff</h3>
          <p className="mb-4 text-xs text-slate-400">The new user must verify their email with a 6-digit code before first login.</p>
          <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
            <Input label="Full Name" name="full_name" value={form.full_name} onChange={(e) => set('full_name', sanitizeName(e.target.value))} maxLength={120} error={errors.full_name} />
            <Input label="Email" name="email" type="email" value={form.email} onChange={(e) => set('email', e.target.value)} error={errors.email} />
            <Input label="Password" name="password" type="password" value={form.password} onChange={(e) => set('password', e.target.value)} error={errors.password} />
            <Input label="Phone" name="phone" {...mobileInputProps()} value={form.phone} onChange={(e) => set('phone', sanitizePhone(e.target.value))} error={errors.phone} />
            <Select label="Role" name="role" value={form.role} onChange={(e) => set('role', e.target.value)} error={errors.role}>
              <option value="ACCOUNTANT">Accountant</option>
              {isOwner && <option value="BRANCH_MANAGER">Branch Manager</option>}
            </Select>
            {isOwner ? (
              <Select label="Branch" name="branch_id" value={form.branch_id} onChange={(e) => set('branch_id', e.target.value)} error={errors.branch_id}>
                <option value="">Select branch</option>
                {branches.map((b) => <option key={b.branch_id} value={b.branch_id}>{b.name}</option>)}
              </Select>
            ) : (
              <Select label="Branch" name="branch_id" value={user?.branch_id || ''} disabled>
                <option value={user?.branch_id || ''}>{branches.find((b) => b.branch_id === user?.branch_id)?.name || 'Your branch'}</option>
              </Select>
            )}
            <div className="sm:col-span-2"><Button type="submit" loading={saving}>Add Staff</Button></div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No staff found</Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((s) => (
            <Card key={s.user_id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="truncate font-semibold text-white">{s.full_name}</h3>
                  <p className="truncate text-xs text-slate-400">{s.email}</p>
                </div>
                <span className="shrink-0 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">
                  {s.role === 'BRANCH_MANAGER' ? 'MANAGER' : 'ACCOUNTANT'}
                </span>
              </div>
              <p className="mt-2 text-xs text-slate-400">{s.branch_name || '—'}{s.phone ? ` · ${s.phone}` : ''}</p>
              <p className={`mt-1 text-xs ${s.is_email_verified ? 'text-emerald-400' : 'text-amber-400'}`}>
                {s.is_email_verified ? '✓ Email verified' : 'Email not verified yet'}
              </p>
              {!s.is_email_verified && isOwner && <div className="mt-2"><MarkVerifiedButton userId={s.user_id} verified={false} onDone={load} /></div>}
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
