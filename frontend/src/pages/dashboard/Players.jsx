import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { playersApi, branchesApi } from '../../utils/api'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { getMobileError, getDobError, dobInputProps, mobileInputProps, getNameError, sanitizeName, sanitizePhone, getPasswordError, getEmailError } from '../../utils/validators'
import { asList } from '../../utils/format'
import MarkVerifiedButton from '../../components/MarkVerifiedButton'
import { notifyVerification } from '../../utils/verification'
import { useAuth } from '../../context/AuthContext'
import { Search } from 'lucide-react'

export default function Players() {
  const { hasRole, user } = useAuth()
  const isOwner = hasRole('OWNER')
  const [branches, setBranches] = useState([])
  const [data, setData] = useState({ items: [], total: 0 })
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({
    email: '', password: '', full_name: '', phone: '', branch_id: user?.branch_id ? String(user.branch_id) : '',
    date_of_birth: '', player_role: 'BATSMAN', batting_style: 'RIGHT_HAND',
  })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [updatingBranchId, setUpdatingBranchId] = useState(null)

  const handleBranchChange = async (player, nextBranchId) => {
    const branchIdNum = Number(nextBranchId)
    if (!branchIdNum || branchIdNum === Number(player.branch_id)) return
    const nextBranchObj = branches.find((b) => Number(b.branch_id) === branchIdNum)
    setUpdatingBranchId(player.player_id)
    try {
      await playersApi.update(player.player_id, { branch_id: branchIdNum })
      setData((prev) => ({
        ...prev,
        items: asList(prev.items).map((item) =>
          item.player_id === player.player_id
            ? { ...item, branch_id: branchIdNum, branch_name: nextBranchObj?.name || item.branch_name }
            : item
        ),
      }))
      toast.success('Player branch updated')
      await load()
    } catch (err) {
      const d = err.response?.data?.detail
      toast.error(typeof d === 'string' ? d : 'Failed to update branch')
    } finally {
      setUpdatingBranchId(null)
    }
  }

  const load = async () => {
    setLoading(true)
    try {
      const { data: res } = await playersApi.list({ search: search.trim() || undefined, page_size: 50 })
      setData({ items: asList(res), total: res?.total ?? asList(res).length })
    } catch {
      toast.error('Failed to load players')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  // Live search: wait a moment after typing stops
  useEffect(() => {
    const t = setTimeout(() => { load() }, 350)
    return () => clearTimeout(t)
  }, [search])

  // Owner picks any branch (from the real list); a manager is locked to their own branch.
  useEffect(() => {
    if (!isOwner) return
    branchesApi.list().then(({ data: b }) => {
      const list = asList(b)
      setBranches(list)
      setForm((f) => (f.branch_id || !list.length ? f : { ...f, branch_id: String(list[0].branch_id) }))
    }).catch(() => {})
  }, [isOwner])

  const handleCreate = async (e) => {
    e.preventDefault()
    const eMap = {}
    const ne = getNameError(form.full_name, 'Full name')
    if (ne) eMap.full_name = ne
    const ee = getEmailError(form.email)
    if (ee) eMap.email = ee
    const pwe = getPasswordError(form.password)
    if (pwe) eMap.password = pwe
    if (!form.branch_id) eMap.branch_id = 'Select a branch'
    const pe = getMobileError(form.phone)
    if (form.phone && pe) eMap.phone = pe
    const de = getDobError(form.date_of_birth)
    if (de) eMap.date_of_birth = de
    setErrors(eMap)
    if (Object.keys(eMap).length) return

    setSaving(true)
    try {
      const { data: created } = await playersApi.create({
        ...form,
        full_name: form.full_name.trim(),
        email: form.email.trim().toLowerCase(),
        branch_id: Number(form.branch_id),
        phone: form.phone || null,
      })
      toast.success('Player registered')
      notifyVerification(created, form.email)
      setShowForm(false)
      load()
    } catch (err) {
      const d = err.response?.data?.detail
      toast.error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg?.replace('Value error, ', '')).join('; ') : 'Failed')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Players</h2>
        <div className="flex flex-wrap gap-2">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && load()}
              maxLength={100}
              placeholder="Search name, phone or email"
              className="rounded-xl border border-slate-700 bg-slate-900/60 py-2 pl-9 pr-3 text-sm text-white outline-none focus:border-emerald-500"
            />
          </div>
          <Button variant="outline" onClick={load}>Search</Button>
          {hasRole('OWNER', 'BRANCH_MANAGER') && (
            <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Add Player'}</Button>
          )}
        </div>
      </div>

      {showForm && (
        <Card className="mb-6">
          <h3 className="mb-4 font-semibold text-white">Register Player</h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <Input label="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: sanitizeName(e.target.value) })} maxLength={120} error={errors.full_name} />
            <Input label="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} error={errors.email} />
            <Input label="Password" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} error={errors.password} />
            <Input label="Phone" {...mobileInputProps()} value={form.phone} onChange={(e) => setForm({ ...form, phone: sanitizePhone(e.target.value) })} error={errors.phone} />
            <Input label="DOB" {...dobInputProps()} value={form.date_of_birth} onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })} error={errors.date_of_birth} />
            {isOwner ? (
              <Select label="Branch" value={form.branch_id} onChange={(e) => setForm({ ...form, branch_id: e.target.value })} error={errors.branch_id}>
                {branches.map((b) => <option key={b.branch_id} value={b.branch_id}>{b.name}</option>)}
              </Select>
            ) : (
              <Input label="Branch" value={branches.find((b) => String(b.branch_id) === form.branch_id)?.name || user?.branch_name || 'Your branch'} disabled readOnly />
            )}
            <Select label="Role" value={form.player_role} onChange={(e) => setForm({ ...form, player_role: e.target.value })}>
              <option value="BATSMAN">Batsman</option>
              <option value="BOWLER">Bowler</option>
              <option value="ALL_ROUNDER">All-rounder</option>
              <option value="WICKET_KEEPER">Wicket-keeper</option>
            </Select>
            <div className="sm:col-span-2">
              <Button type="submit" loading={saving}>Register</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? (
        <p className="text-slate-400">Loading…</p>
      ) : asList(data.items).length === 0 ? (
        <Card className="text-center text-slate-400">{search.trim() ? `No players match “${search.trim()}”` : 'No players found'}</Card>
      ) : (
        <div className="w-0 min-w-full overflow-x-auto rounded-xl border border-white/5">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 text-slate-400">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Branch</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Age</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3">Status</th>
                {isOwner && <th className="px-4 py-3">Email</th>}
              </tr>
            </thead>
            <tbody>
              {asList(data.items).map((p) => (
                <tr key={p.player_id} className="border-t border-white/5 hover:bg-slate-900/40">
                  <td className="px-4 py-3 font-medium text-white">{p.full_name}</td>
                  <td className="px-4 py-3 text-slate-400">{isOwner && branches.length > 0 ? (<select value={String(p.branch_id || '')} disabled={updatingBranchId === p.player_id} onChange={(e) => handleBranchChange(p, e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900/80 px-2.5 py-1.5 text-xs text-white outline-none focus:border-emerald-500 disabled:opacity-50">{branches.map((b) => (<option key={b.branch_id} value={b.branch_id}>{b.name}</option>))}</select>) : p.branch_name}</td>
                  <td className="px-4 py-3 text-slate-300">{p.player_role}</td>
                  <td className="px-4 py-3 text-slate-300">{p.age ?? '—'}</td>
                  <td className="px-4 py-3 text-slate-400">{p.phone || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                      p.status === 'ACTIVE' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-slate-500/15 text-slate-400'
                    }`}>{p.status}</span>
                  </td>
                  {isOwner && (
                    <td className="px-4 py-3">
                      {p.is_email_verified ? <span className="text-xs text-emerald-400">Verified</span> : <MarkVerifiedButton userId={p.user_id} verified={false} onDone={load} />}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

