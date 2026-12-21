import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { branchesApi, playersApi, trialsApi, trainingApi } from '../../utils/api'
import { asList } from '../../utils/format'
import { useAuth } from '../../context/AuthContext'

const msg = (err, fallback) => {
  const d = err?.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x) => x.msg).join('; ')
  return fallback
}

function Tag({ children }) {
  return <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-400">{children}</span>
}

export default function DsaTools() {
  const { user, hasRole } = useAuth()
  const isOwner = user?.role === 'OWNER'
  const [branches, setBranches] = useState([])
  const [branchId, setBranchId] = useState('')
  const [jersey, setJersey] = useState('')
  const [jerseyRes, setJerseyRes] = useState(null)
  const [q, setQ] = useState('')
  const [searchRes, setSearchRes] = useState(null)
  const [queue, setQueue] = useState(null)
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState('')
  const [rotation, setRotation] = useState(null)

  const loadQueue = () => trialsApi.queue({}).then(({ data }) => setQueue(data)).catch(() => setQueue(null))

  useEffect(() => {
    loadQueue()
    trainingApi.sessions({}).then(({ data }) => setSessions(asList(data))).catch(() => {})
    if (isOwner) {
      branchesApi.list().then(({ data }) => {
        const list = asList(data)
        setBranches(list)
        if (list.length > 0) setBranchId(String(list[0].branch_id))
      }).catch(() => {})
    }
  }, [isOwner])

  const getBranchArg = () => (isOwner && branchId ? Number(branchId) : undefined)

  const doJersey = async (e) => {
    e.preventDefault()
    const n = Number(jersey)
    if (jersey === '' || !Number.isInteger(n) || n < 0 || n > 999) return toast.error('Enter a jersey number from 0 to 999')
    if (isOwner && !branchId) return toast.error('Select a branch first')
    try {
      const { data } = await playersApi.lookup(n, getBranchArg())
      setJerseyRes(data)
    } catch (err) { toast.error(msg(err, 'Lookup failed')) }
  }

  const doSearch = async (e) => {
    e.preventDefault()
    if (!q.trim()) return toast.error('Type a name or email to search')
    if (isOwner && !branchId) return toast.error('Select a branch first')
    try {
      const { data } = await playersApi.search(q.trim(), getBranchArg())
      setSearchRes(data)
    } catch (err) { toast.error(msg(err, 'Search failed')) }
  }

  const doRotation = async () => {
    if (!sessionId) return toast.error('Select a training session')
    try {
      const { data } = await trainingApi.rotation(sessionId)
      setRotation(data)
    } catch (err) { toast.error(msg(err, 'Could not build rotation')) }
  }

  const takeNext = async () => {
    try {
      const { data } = await trialsApi.queueNext({})
      toast.success(`Taken: ${data?.application?.full_name || 'next application'}`)
      loadQueue()
    } catch (err) { toast.error(msg(err, 'Queue is empty')) }
  }

  const players = (res) => asList(res?.items)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">DSA tools</h2>
          <p className="text-sm text-slate-400">The academy features below run on hand-written data structures and algorithms (see docs/DSA_USAGE.md).</p>
        </div>
        {isOwner && (
          <div className="w-60">
            <Select label="Branch" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
              {branches.map((b) => (
                <option key={b.branch_id} value={b.branch_id}>{b.name || b.branch_name || `Branch #${b.branch_id}`}</option>
              ))}
            </Select>
          </div>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card hover={false}>
          <div className="mb-3 flex items-center gap-2"><h3 className="font-semibold text-white">Jersey lookup</h3><Tag>Binary search</Tag></div>
          <form onSubmit={doJersey} className="flex items-end gap-2">
            <Input label="Jersey number" type="number" min="0" max="999" step="1" value={jersey} onChange={(e) => setJersey(e.target.value)} className="flex-1" />
            <Button type="submit">Find</Button>
          </form>
          {jerseyRes && (
            <div className="mt-3 text-sm">
              <p className="text-xs text-slate-500">{jerseyRes.complexity} · checked {jerseyRes.searched} players</p>
              {players(jerseyRes).length === 0 ? <p className="mt-2 text-slate-400">Nobody wears #{jerseyRes.jersey_number}.</p> : players(jerseyRes).map((p) => (
                <p key={p.player_id} className="mt-2 text-slate-200">#{p.jersey_number} · {p.full_name} <span className="text-slate-500">({p.player_role})</span></p>
              ))}
            </div>
          )}
        </Card>

        <Card hover={false}>
          <div className="mb-3 flex items-center gap-2"><h3 className="font-semibold text-white">Player search</h3><Tag>Linear search</Tag></div>
          <form onSubmit={doSearch} className="flex items-end gap-2">
            <Input label="Name or email" value={q} maxLength={100} onChange={(e) => setQ(e.target.value)} className="flex-1" />
            <Button type="submit">Search</Button>
          </form>
          {searchRes && (
            <div className="mt-3 text-sm">
              <p className="text-xs text-slate-500">{searchRes.complexity} · {searchRes.count} found of {searchRes.searched}</p>
              {players(searchRes).length === 0 ? <p className="mt-2 text-slate-400">No match.</p> : players(searchRes).map((p) => (
                <p key={p.player_id} className="mt-2 text-slate-200">{p.full_name} <span className="text-slate-500">{p.email}</span></p>
              ))}
            </div>
          )}
        </Card>

        <Card hover={false}>
          <div className="mb-3 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2"><h3 className="font-semibold text-white">Trial queue</h3><Tag>Queue + merge sort</Tag></div>
            <Button variant="outline" className="!px-3 !py-1.5" onClick={takeNext}>Take next</Button>
          </div>
          {!queue ? <p className="text-sm text-slate-400">Queue not available.</p> : asList(queue.items).length === 0 ? (
            <p className="text-sm text-slate-400">No applications waiting.</p>
          ) : (
            <ol className="space-y-1 text-sm text-slate-200">
              {asList(queue.items).map((t, i) => (
                <li key={t.application_id}>{i + 1}. {t.full_name} <span className="text-slate-500">· {t.preferred_role}</span></li>
              ))}
            </ol>
          )}
        </Card>

        {hasRole('OWNER', 'BRANCH_MANAGER', 'COACH') && (
          <Card hover={false}>
            <div className="mb-3 flex items-center gap-2"><h3 className="font-semibold text-white">Practice rotation</h3><Tag>Circular queue</Tag></div>
            <div className="flex items-end gap-2">
              <Select label="Training session" value={sessionId} onChange={(e) => setSessionId(e.target.value)} className="flex-1">
                <option value="">Select session</option>
                {sessions.map((s) => <option key={s.session_id} value={s.session_id}>{s.title} · {s.session_date}</option>)}
              </Select>
              <Button onClick={doRotation}>Build</Button>
            </div>
            {rotation && (
              <div className="mt-3 space-y-2 text-sm">
                <p className="text-xs text-slate-500">{rotation.player_count} players · {rotation.station_count} stations</p>
                {asList(rotation.rounds).map((r) => (
                  <div key={r.round} className="rounded-lg border border-white/5 p-2">
                    <p className="text-xs font-semibold text-emerald-400">Round {r.round}{r.from ? ` · ${r.from}–${r.to}` : ''}</p>
                    {asList(r.stations).map((a, i) => (
                      <p key={i} className="text-slate-300">{a.station}: <span className="text-slate-400">{asList(a.players).map((p) => p.name).join(', ') || '—'}</span></p>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </Card>
        )}
      </div>
    </div>
  )
}
