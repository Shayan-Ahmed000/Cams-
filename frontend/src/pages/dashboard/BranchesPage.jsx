import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input from '../../components/ui/Input'
import { branchesApi } from '../../utils/api'
import { getMobileError, mobileInputProps } from '../../utils/validators'
import { useAuth } from '../../context/AuthContext'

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
  name: '', code: '', address_line1: '', area: '', city: 'Karachi',
  phone: '', email: '', capacity_players: '200',
}

function validate(f, isNew) {
  const e = {}
  if (!f.name || f.name.trim().length < 2) e.name = 'Min 2 characters'
  if (isNew && (!f.code || f.code.trim().length < 2)) e.code = 'Min 2 characters'
  if (!f.address_line1 || f.address_line1.trim().length < 5) e.address_line1 = 'Min 5 characters'
  if (!f.area || f.area.trim().length < 2) e.area = 'Min 2 characters'
  const pe = getMobileError(f.phone)
  if (pe) e.phone = pe
  const cap = Number(f.capacity_players)
  if (!Number.isInteger(cap) || cap < 1) e.capacity_players = 'Must be a positive number'
  return e
}

export default function BranchesPage() {
  const { hasRole } = useAuth()
  const isOwner = hasRole('OWNER')
  const canEdit = hasRole('OWNER', 'BRANCH_MANAGER')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [editId, setEditId] = useState(null)
  const [editForm, setEditForm] = useState({})
  const [editErrors, setEditErrors] = useState({})
  const [editSaving, setEditSaving] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const r = await branchesApi.list()
      setItems(Array.isArray(r.data) ? r.data : r.data?.items || [])
    } catch {
      toast.error('Failed to load Branches')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [])

  const handleCreate = async (e) => {
    e.preventDefault()
    const eMap = validate(form, true)
    setErrors(eMap)
    if (Object.keys(eMap).length) return
    setSaving(true)
    try {
      await branchesApi.create({
        name: form.name.trim(),
        code: form.code.trim(),
        address_line1: form.address_line1.trim(),
        area: form.area.trim(),
        city: form.city.trim() || 'Karachi',
        phone: form.phone,
        email: form.email.trim() || null,
        capacity_players: Number(form.capacity_players),
      })
      toast.success('Branch added')
      setShowForm(false)
      setForm(empty)
      setErrors({})
      load()
    } catch (err) {
      const fe = fieldErrors(err)
      if (fe) { setErrors(fe); toast.error('Please fix the highlighted fields') }
      else toast.error(err.response?.data?.detail || 'Failed')
    } finally {
      setSaving(false)
    }
  }

  const startEdit = (b) => {
    setEditId(b.branch_id)
    setEditErrors({})
    setEditForm({
      name: b.name || '', address_line1: b.address_line1 || '', area: b.area || '',
      phone: b.phone || '', email: b.email || '', capacity_players: String(b.capacity_players ?? ''),
    })
  }

  const handleUpdate = async (e) => {
    e.preventDefault()
    const eMap = validate(editForm, false)
    setEditErrors(eMap)
    if (Object.keys(eMap).length) return
    setEditSaving(true)
    try {
      await branchesApi.update(editId, {
        name: editForm.name.trim(),
        address_line1: editForm.address_line1.trim(),
        area: editForm.area.trim(),
        phone: editForm.phone,
        email: editForm.email.trim() || null,
        capacity_players: Number(editForm.capacity_players),
      })
      toast.success('Branch updated')
      setEditId(null)
      load()
    } catch (err) {
      const fe = fieldErrors(err)
      if (fe) { setEditErrors(fe); toast.error('Please fix the highlighted fields') }
      else toast.error(err.response?.data?.detail || 'Failed')
    } finally {
      setEditSaving(false)
    }
  }

  const setE = (k, v) => setEditForm((f) => ({ ...f, [k]: v }))
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Branches</h2>
        {isOwner && (
          <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Add Branch'}</Button>
        )}
      </div>

      {showForm && isOwner && (
        <Card className="mb-6">
          <h3 className="mb-4 font-semibold text-white">Add Branch</h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <Input label="Name" value={form.name} onChange={(e) => set('name', e.target.value)} error={errors.name} />
            <Input label="Code" value={form.code} onChange={(e) => set('code', e.target.value)} error={errors.code} />
            <Input label="Address" value={form.address_line1} onChange={(e) => set('address_line1', e.target.value)} error={errors.address_line1} />
            <Input label="Area" value={form.area} onChange={(e) => set('area', e.target.value)} error={errors.area} />
            <Input label="City" value={form.city} onChange={(e) => set('city', e.target.value)} error={errors.city} />
            <Input label="Phone" {...mobileInputProps()} value={form.phone} onChange={(e) => set('phone', e.target.value.replace(/\D/g, '').slice(0, 11))} error={errors.phone} />
            <Input label="Email" type="email" value={form.email} onChange={(e) => set('email', e.target.value)} error={errors.email} />
            <Input label="Capacity (players)" type="number" min="1" value={form.capacity_players} onChange={(e) => set('capacity_players', e.target.value)} error={errors.capacity_players} />
            <div className="sm:col-span-2">
              <Button type="submit" loading={saving}>Add Branch</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((b) => (
            editId === b.branch_id ? (
              <Card key={b.branch_id} hover={false} className="sm:col-span-2 lg:col-span-3">
                <h3 className="mb-4 font-semibold text-white">Edit {b.name}</h3>
                <form onSubmit={handleUpdate} className="grid gap-3 sm:grid-cols-2">
                  <Input label="Name" value={editForm.name} onChange={(e) => setE('name', e.target.value)} error={editErrors.name} />
                  <Input label="Address" value={editForm.address_line1} onChange={(e) => setE('address_line1', e.target.value)} error={editErrors.address_line1} />
                  <Input label="Area" value={editForm.area} onChange={(e) => setE('area', e.target.value)} error={editErrors.area} />
                  <Input label="Phone" {...mobileInputProps()} value={editForm.phone} onChange={(e) => setE('phone', e.target.value.replace(/\D/g, '').slice(0, 11))} error={editErrors.phone} />
                  <Input label="Email" type="email" value={editForm.email} onChange={(e) => setE('email', e.target.value)} error={editErrors.email} />
                  <Input label="Capacity (players)" type="number" min="1" value={editForm.capacity_players} onChange={(e) => setE('capacity_players', e.target.value)} error={editErrors.capacity_players} />
                  <div className="flex gap-2 sm:col-span-2">
                    <Button type="submit" loading={editSaving}>Save</Button>
                    <Button variant="outline" onClick={() => setEditId(null)}>Cancel</Button>
                  </div>
                </form>
              </Card>
            ) : (
              <Card key={b.branch_id}>
                <p className="font-semibold text-white">{b.name}</p>
                <p className="text-sm text-slate-400">{b.area}, {b.city}</p>
                <p className="text-xs text-emerald-400">{b.phone} · Capacity {b.capacity_players}</p>
                {canEdit && (
                  <Button variant="outline" className="mt-3 !px-3 !py-1.5 text-xs" onClick={() => startEdit(b)}>Edit</Button>
                )}
              </Card>
            )
          ))}
        </div>
      )}
    </div>
  )
}
