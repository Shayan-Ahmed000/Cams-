import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { teamsApi, branchesApi, playersApi } from '../../utils/api'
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
const errMsg = (err) => {
  const d = err.response?.data?.detail
  if (Array.isArray(d)) return d.map((x) => x.msg).join('; ')
  return d || 'Failed'
}

const empty = { branch_id: '', age_group_id: '', name: '', short_name: '', max_players: '16' }

function RosterPanel({ team, canManage, onChanged }) {
  const [roster, setRoster] = useState([])
  const [players, setPlayers] = useState([])
  const [loading, setLoading] = useState(true)
  const [playerId, setPlayerId] = useState('')
  const [jersey, setJersey] = useState('')
  const [adding, setAdding] = useState(false)

  const loadRoster = async () => {
    try {
      const r = await teamsApi.roster(team.team_id)
      setRoster(r.data || [])
    } catch (err) {
      toast.error(errMsg(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadRoster()
    if (canManage) {
      playersApi.list({ branch_id: team.branch_id, status: 'ACTIVE', page_size: 100 })
        .then((r) => setPlayers(r.data?.items || []))
        .catch(() => {})
    }
  }, [])

  const available = players.filter((p) => !roster.some((r) => r.player_id === p.player_id))

  const add = async (e) => {
    e.preventDefault()
    if (!playerId) return toast.error('Select a player')
    setAdding(true)
    try {
      await teamsApi.addRoster(team.team_id, {
        player_id: Number(playerId),
        jersey_number: jersey === '' ? null : Number(jersey),
      })
      toast.success('Player added to roster')
      setPlayerId('')
      setJersey('')
      await loadRoster()
      onChanged()
    } catch (err) {
      toast.error(errMsg(err))
    } finally {
      setAdding(false)
    }
  }

  const remove = async (r) => {
    try {
      await teamsApi.removeRoster(team.team_id, r.player_id)
      toast.success('Player removed')
      await loadRoster()
      onChanged()
    } catch (err) {
      toast.error(errMsg(err))
    }
  }

  return (
    <div className="mt-4 border-t border-white/5 pt-4">
      {loading ? <p className="text-sm text-slate-400">Loading…</p> : roster.length === 0 ? (
        <p className="text-sm text-slate-400">No players in this team yet</p>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-white/5">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 text-slate-400">
              <tr>
                <th className="px-4 py-2">#</th>
                <th className="px-4 py-2">Name</th>
                <th className="px-4 py-2">Role</th>
                {canManage && <th className="px-4 py-2" />}
              </tr>
            </thead>
            <tbody>
              {roster.map((r) => (
                <tr key={r.player_id} className="border-t border-white/5 hover:bg-slate-900/40">
                  <td className="px-4 py-2 text-slate-300">{r.jersey_number ?? '—'}</td>
                  <td className="px-4 py-2 font-medium text-white">{r.full_name}{r.is_captain ? ' (C)' : ''}</td>
                  <td className="px-4 py-2 text-slate-400">{r.player_role}</td>
                  {canManage && (
                    <td className="px-4 py-2 text-right">
                      <Button variant="danger" className="!px-3 !py-1 text-xs" onClick={() => remove(r)}>Remove</Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {canManage && (
        <form onSubmit={add} className="mt-4 grid gap-3 sm:grid-cols-[1fr_8rem_auto] sm:items-end">
          <Select label="Add player" value={playerId} onChange={(e) => setPlayerId(e.target.value)}>
            <option value="">Select player</option>
            {available.map((p) => <option key={p.player_id} value={p.player_id}>{p.full_name}</option>)}
          </Select>
          <Input label="Jersey #" type="number" min="0" value={jersey} onChange={(e) => setJersey(e.target.value)} />
          <Button type="submit" loading={adding}>Add</Button>
        </form>
      )}
    </div>
  )
}

export default function TeamsPage() {
  const { user, hasRole } = useAuth()
  const canManage = hasRole('OWNER', 'BRANCH_MANAGER', 'COACH')
  const canCreate = hasRole('OWNER', 'BRANCH_MANAGER')
  const isOwner = hasRole('OWNER')
  const [items, setItems] = useState([])
  const [branches, setBranches] = useState([])
  const [ageGroups, setAgeGroups] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [openId, setOpenId] = useState(null)

  const load = async () => {
    try {
      const r = await teamsApi.list({})
      setItems(Array.isArray(r.data) ? r.data : r.data?.items || [])
    } catch {
      toast.error('Failed to load Teams')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    if (canCreate) {
      branchesApi.list().then((r) => setBranches(r.data || [])).catch(() => {})
      teamsApi.ageGroups().then((r) => setAgeGroups(r.data || [])).catch(() => {})
    }
  }, [])

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const handleCreate = async (e) => {
    e.preventDefault()
    const eMap = {}
    const branchId = isOwner ? form.branch_id : user?.branch_id
    if (!branchId) eMap.branch_id = 'Required'
    if (!form.age_group_id) eMap.age_group_id = 'Required'
    const nm = form.name.trim()
    if (!/^[A-Za-z0-9 .,&'()/+-]+$/.test(nm) || (nm.match(/[A-Za-z]/g) || []).length < 2) eMap.name = 'Use at least 2 letters; no symbols like @ # $ %'
    if (form.short_name.trim() && !/^[A-Za-z0-9 .,&'()/+-]+$/.test(form.short_name.trim())) eMap.short_name = 'No symbols like @ # $ %'
    const mp = Number(form.max_players)
    if (!Number.isInteger(mp) || mp < 11 || mp > 30) eMap.max_players = 'A cricket squad needs 11 to 30 players'
    setErrors(eMap)
    if (Object.keys(eMap).length) return
    setSaving(true)
    try {
      await teamsApi.create({
        branch_id: Number(branchId),
        age_group_id: Number(form.age_group_id),
        name: form.name.trim(),
        short_name: form.short_name.trim() || null,
        max_players: mp,
      })
      toast.success('Team created')
      setShowForm(false)
      setForm(empty)
      setErrors({})
      load()
    } catch (err) {
      const fe = fieldErrors(err)
      if (fe) { setErrors(fe); toast.error('Please fix the highlighted fields') }
      else toast.error(errMsg(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Teams</h2>
        {canCreate && (
          <Button onClick={() => setShowForm(!showForm)}>{showForm ? 'Cancel' : 'Create Team'}</Button>
        )}
      </div>

      {showForm && canCreate && (
        <Card className="mb-6">
          <h3 className="mb-4 font-semibold text-white">Create Team</h3>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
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
            <Select label="Age Group" value={form.age_group_id} onChange={(e) => set('age_group_id', e.target.value)} error={errors.age_group_id}>
              <option value="">Select age group</option>
              {ageGroups.map((a) => <option key={a.age_group_id} value={a.age_group_id}>{a.name}</option>)}
            </Select>
            <Input label="Team Name" value={form.name} onChange={(e) => set('name', e.target.value)} error={errors.name} />
            <Input label="Short Name" value={form.short_name} onChange={(e) => set('short_name', e.target.value)} error={errors.short_name} />
            <Input label="Max Players (11-30)" type="number" min="11" max="30" step="1" value={form.max_players} onChange={(e) => set('max_players', e.target.value)} error={errors.max_players} />
            <div className="sm:col-span-2">
              <Button type="submit" loading={saving}>Create Team</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((t) => (
            <Card key={t.team_id} className={openId === t.team_id ? 'sm:col-span-2 lg:col-span-3' : ''}>
              <p className="font-semibold text-white">{t.name}</p>
              <p className="text-sm text-slate-400">{t.branch_name} · {t.age_group_name}</p>
              <p className="text-xs text-emerald-400">{t.player_count} players · Coach: {t.coach_name || '—'}</p>
              <Button variant="outline" className="mt-3 !px-3 !py-1.5 text-xs" onClick={() => setOpenId(openId === t.team_id ? null : t.team_id)}>
                {openId === t.team_id ? 'Hide Roster' : 'Roster'}
              </Button>
              {openId === t.team_id && <RosterPanel team={t} canManage={canManage} onChanged={load} />}
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
