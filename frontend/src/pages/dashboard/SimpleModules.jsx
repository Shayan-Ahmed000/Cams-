import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import { coachesApi, teamsApi, trainingApi, bookingsApi, branchesApi, financeApi, scoringApi } from '../../utils/api'

function ModuleList({ title, loader, renderItem }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    loader()
      .then((r) => setItems(Array.isArray(r.data) ? r.data : r.data?.items || []))
      .catch(() => toast.error(`Failed to load ${title}`))
      .finally(() => setLoading(false))
  }, [])
  return (
    <div>
      <h2 className="mb-6 text-xl font-bold text-white">{title}</h2>
      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map(renderItem)}
        </div>
      )}
    </div>
  )
}

export function CoachesPage() {
  return (
    <ModuleList
      title="Coaches"
      loader={() => coachesApi.list({})}
      renderItem={(c) => (
        <Card key={c.coach_id}>
          <p className="font-semibold text-white">{c.full_name}</p>
          <p className="text-sm text-emerald-400">{c.specialization || 'Coach'}</p>
          <p className="text-xs text-slate-400">{c.experience_years} yrs · {c.email}</p>
        </Card>
      )}
    />
  )
}

export function TeamsPage() {
  return (
    <ModuleList
      title="Teams"
      loader={() => teamsApi.list({})}
      renderItem={(t) => (
        <Card key={t.team_id}>
          <p className="font-semibold text-white">{t.name}</p>
          <p className="text-sm text-slate-400">{t.branch_name} · {t.age_group_name}</p>
          <p className="text-xs text-emerald-400">{t.player_count} players · Coach: {t.coach_name || '—'}</p>
        </Card>
      )}
    />
  )
}

export function TrainingPage() {
  return (
    <ModuleList
      title="Training Sessions"
      loader={() => trainingApi.sessions({})}
      renderItem={(s) => (
        <Card key={s.session_id}>
          <p className="font-semibold text-white">{s.title}</p>
          <p className="text-sm text-slate-400">{s.session_date} · {s.start_time}–{s.end_time}</p>
          <p className="text-xs text-emerald-400">{s.session_type} · {s.status}</p>
        </Card>
      )}
    />
  )
}

export function BookingsPage() {
  return (
    <ModuleList
      title="Ground Bookings"
      loader={() => bookingsApi.list({})}
      renderItem={(b) => (
        <Card key={b.booking_id}>
          <p className="font-semibold text-white">{b.ground_name}</p>
          <p className="text-sm text-slate-400">{b.booking_date} · {b.start_time}–{b.end_time}</p>
          <p className="text-xs text-emerald-400">{b.purpose} · {b.status}</p>
        </Card>
      )}
    />
  )
}

export function BranchesPage() {
  return (
    <ModuleList
      title="Branches"
      loader={() => branchesApi.list()}
      renderItem={(b) => (
        <Card key={b.branch_id}>
          <p className="font-semibold text-white">{b.name}</p>
          <p className="text-sm text-slate-400">{b.area}, {b.city}</p>
          <p className="text-xs text-emerald-400">{b.phone} · Capacity {b.capacity_players}</p>
        </Card>
      )}
    />
  )
}

export function InventoryPage() {
  return (
    <ModuleList
      title="Inventory"
      loader={() => financeApi.inventory({})}
      renderItem={(i) => (
        <Card key={i.item_id}>
          <p className="font-semibold text-white">{i.name}</p>
          <p className="text-sm text-slate-400">{i.category} · Stock: {i.stock_quantity}</p>
          <p className={`text-xs ${i.low_stock ? 'text-red-400' : 'text-emerald-400'}`}>
            Rs. {Number(i.unit_price).toLocaleString()} {i.low_stock ? '· LOW STOCK' : ''}
          </p>
        </Card>
      )}
    />
  )
}

export function MyStatsPage() {
  const [stats, setStats] = useState(null)
  useEffect(() => {
    // Player would use their own player_id — demo loads leaderboard
    scoringApi.leaderboard({ stat: 'runs', limit: 10 })
      .then((r) => setStats(r.data))
      .catch(() => {})
  }, [])
  return (
    <div>
      <h2 className="mb-6 text-xl font-bold text-white">Leaderboard (Runs)</h2>
      {!stats ? <p className="text-slate-400">Loading…</p> : (
        <div className="space-y-2">
          {stats.map((s, i) => (
            <Card key={s.player_id} hover={false}>
              <div className="flex justify-between">
                <span className="text-white">#{i + 1} {s.player_name}</span>
                <span className="font-bold text-emerald-400">{s.value} runs</span>
              </div>
            </Card>
          ))}
          {stats.length === 0 && <p className="text-slate-400">No stats yet — play matches to generate data.</p>}
        </div>
      )}
    </div>
  )
}

export function MyFeesPage() {
  const [fees, setFees] = useState([])
  useEffect(() => {
    financeApi.playerFees({}).then((r) => setFees(r.data)).catch(() => {})
  }, [])
  return (
    <div>
      <h2 className="mb-6 text-xl font-bold text-white">Fees</h2>
      {fees.length === 0 ? <Card className="text-slate-400">No fees</Card> : fees.map((f) => (
        <Card key={f.player_fee_id} className="mb-2" hover={false}>
          <div className="flex justify-between">
            <div>
              <p className="text-white">{f.fee_name || f.player_name}</p>
              <p className="text-sm text-slate-400">Due {f.due_date}</p>
            </div>
            <div className="text-right">
              <p className="font-bold text-white">Rs. {Number(f.amount_due).toLocaleString()}</p>
              <p className="text-xs text-emerald-400">{f.status}</p>
            </div>
          </div>
        </Card>
      ))}
    </div>
  )
}
