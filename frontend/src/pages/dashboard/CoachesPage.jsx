import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { coachesApi, branchesApi } from '../../utils/api'
import { getMobileError, mobileInputProps, getNameError, sanitizeName, sanitizePhone, getPasswordError, getEmailError } from '../../utils/validators'
import MarkVerifiedButton from '../../components/MarkVerifiedButton'
import { useAuth } from '../../context/AuthContext'
import { notifyVerification } from '../../utils/verification'

// Turns a FastAPI 422 detail array into { field: message }
function fieldErrors(err) {
  const d = err.response?.data?.detail
  if (!Array.isArray(d)) return null
  const map = {}
  d.forEach((x) => {
    const f = x.loc?.[x.loc.length - 1]
    if (f) map[f] = (x.msg || 'Invalid').replace(/^Value error, /, '')
  })
  return map
}

const empty = {
  full_name: '', email: '', password: '', phone: '', branch_id: '',
  specialization: '', experience_years: '0', certifications: '', is_head_coach: false,
}

export default function CoachesPage() {
  const { user, hasRole } = useAuth()
  const canManage = hasRole('OWNER', 'BRANCH_MANAGER')
  const isOwner = hasRole('OWNER')
  const [items, setItems] = useState([])
  const [branches, setBranches] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const r = await coachesApi.list({})
      setItems(Array.isArray(r.data) ? r.data : r.data?.items || [])
    } catch {
      toast.error('Failed to load Coaches')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    branchesApi.list().then((r) => setBranches(r.data || [])).catch(() => {})
  }, [])

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const handleCreate = async (e) => {
    e.preventDefault()
    const eMap = {}
    const ne = getNameError(form.full_name, 'Full name')
    if (ne) eMap.full_name = ne
    const ee = getEmailError(form.email)
    if (ee) eMap.email = ee
    const pwe = getPasswordError(form.password)
    if (pwe) eMap.password = pwe
    if (form.phone && getMobileError(form.phone)) eMap.phone = getMobileError(form.phone)
    const branchId = isOwner ? form.branch_id : user?.branch_id
    if (!branchId) eMap.branch_id = 'Required'
    const exp = Number(form.experience_years)
    if (!Number.isInteger(exp) || exp < 0 || exp > 60) eMap.experience_years = 'Enter a whole number from 0 to 60'
    setErrors(eMap)
    if (Object.keys(eMap).length) return

    setSaving(true)
    try {
      const { data: created } = await coachesApi.create({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone || null,
        branch_id: Number(branchId),
        specialization: form.specialization || null,
        experience_years: exp,
        certifications: form.certifications || null,
        is_head_coach: form.is_head_coach,
      })
      toast.success('Coach added')
      notifyVerification(created, form.email)
      setShowForm(false)
      setForm(empty)
      setErrors({})
      load()
    } catch (err) {
      const fe = fieldErrors(err)
      if (fe) {
        setErrors(fe)
        toast.error('Please fix the highlighted fields')
      } else {
        const d = err.response?.data?.detail
        toast.error(typeof d === 'string' ? d : 'Failed')
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Coaches</h2>
        {canManage && (
          <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Add Coach'}</Button>
        )}
      </div>

      {showForm && canManage && (
        <Card className="mb-6">
          <h3 className="mb-4 font-semibold text-white">Add Coach</h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <Input label="Full Name" value={form.full_name} onChange={(e) => set('full_name', sanitizeName(e.target.value))} maxLength={120} error={errors.full_name} />
            <Input label="Email" type="email" value={form.email} onChange={(e) => set('email', e.target.value)} error={errors.email} />
            <Input label="Password" type="password" value={form.password} onChange={(e) => set('password', e.target.value)} error={errors.password} />
            <Input label="Phone" {...mobileInputProps()} value={form.phone} onChange={(e) => set('phone', sanitizePhone(e.target.value))} error={errors.phone} />
            {isOwner ? (
              <Select label="Branch" value={form.branch_id} onChange={(e) => set('branch_id', e.target.value)} error={errors.branch_id}>
                <option value="">Select branch</option>
                {branches.map((b) => <option key={b.branch_id} value={b.branch_id}>{b.name}</option>)}
              </Select>
            ) : (
              <Select label="Branch" value={user?.branch_id || ''} disabled error={errors.branch_id}>
                <option value={user?.branch_id || ''}>
                  {branches.find((b) => b.branch_id === user?.branch_id)?.name || 'Your branch'}
                </option>
              </Select>
            )}
            <Input label="Specialization" value={form.specialization} onChange={(e) => set('specialization', e.target.value)} error={errors.specialization} />
            <Input label="Experience (years)" type="number" min="0" max="60" step="1" value={form.experience_years} onChange={(e) => set('experience_years', e.target.value)} error={errors.experience_years} />
            <Input label="Certifications" value={form.certifications} onChange={(e) => set('certifications', e.target.value)} error={errors.certifications} />
            <label className="flex items-center gap-2 text-sm text-slate-300 sm:col-span-2">
              <input type="checkbox" checked={form.is_head_coach} onChange={(e) => set('is_head_coach', e.target.checked)} />
              Head coach
            </label>
            <div className="sm:col-span-2">
              <Button type="submit" loading={saving}>Add Coach</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((c) => {
            const branchName = c.branch_name || branches.find((b) => b.branch_id === c.branch_id)?.name || (c.branch_id ? `Branch #${c.branch_id}` : null)
            return (
              <Card key={c.coach_id}>
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-white">{c.full_name}</p>
                  {branchName && (
                    <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                      {branchName}
                    </span>
                  )}
                </div>
                <p className="text-sm text-emerald-400">{c.specialization || 'Coach'}</p>
                <p className="text-xs text-slate-400">{c.experience_years} yrs · {c.email}</p>
                {!c.is_email_verified && isOwner && <div className="mt-2"><MarkVerifiedButton userId={c.user_id} verified={false} onDone={load} /></div>}
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
