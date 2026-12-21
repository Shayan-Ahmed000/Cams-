
import { useEffect, useState } from 'react'
import { StatCard } from '../../components/ui/Card'
import {
  branchesApi,
  playersApi,
  coachesApi,
  teamsApi,
  trialsApi,
  financeApi,
  scoringApi,
  trainingApi,
} from '../../utils/api'
import { useAuth } from '../../context/AuthContext'
import { todayISO } from '../../utils/format'
import {
  Users,
  ClipboardList,
  Wallet,
  Trophy,
  Calendar,
  Building2,
  UserCheck,
  Clock,
} from 'lucide-react'

// Roles allowed to read training sessions and matches (Accountants are not: the API returns 403).
const CAN_READ_ACADEMY = ['OWNER', 'BRANCH_MANAGER', 'COACH', 'PLAYER', 'PARENT']

const emptyStats = {
  branches: 0,
  players: 0,
  coaches: 0,
  teams: 0,
  trials: 0,
  sessions: 0,
  matches: 0,
  collected: 0,
  pendingCash: 0,
  outstanding: 0,
}

function rows(response) {
  const data = response?.data
  if (Array.isArray(data)) return data
  if (Array.isArray(data?.items)) return data.items
  return []
}

function totalCount(response) {
  return response?.data?.total ?? rows(response).length
}

function money(value) {
  return `Rs. ${Number(value || 0).toLocaleString('en-PK')}`
}

export default function Overview() {
  const { user } = useAuth()
  const role = user?.role || 'PLAYER'
  const [stats, setStats] = useState(emptyStats)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true

    const load = async () => {
      setLoading(true)

      const safe = async (request) => {
        try {
          return await request
        } catch {
          return null
        }
      }

      // Only call endpoints this role is allowed to read (the API answers 403 otherwise).
      // `plan` keeps each result next to its key so the order of requests can never get out of step.
      const plan = [['players', () => playersApi.list({ page: 1, page_size: 1 })]]

      if (CAN_READ_ACADEMY.includes(role)) {
        plan.push(
          ['sessions', () => trainingApi.sessions({})],
          ['matches', () => scoringApi.matches({})],
        )
      }

      if (['OWNER', 'BRANCH_MANAGER'].includes(role)) {
        plan.push(
          ['branches', () => branchesApi.list()],
          ['coaches', () => coachesApi.list()],
          ['teams', () => teamsApi.list({})],
          ['trials', () => trialsApi.list({ status: 'PENDING' })],
        )
      }

      if (role === 'COACH') {
        plan.push(['trials', () => trialsApi.list({ status: 'PENDING' })])
      }

      if (role === 'OWNER' || role === 'ACCOUNTANT') {
        plan.push(
          ['recon', () => financeApi.reconciliation({ from_date: '2000-01-01', to_date: todayISO() })],
          ['fees', () => financeApi.playerFees({})],
        )
      }

      const requests = plan.map(([, call]) => safe(call()))
      const results = await Promise.all(requests)

      if (!active) return

      const res = {}
      plan.forEach(([key], i) => { res[key] = results[i] })

      const next = {
        ...emptyStats,
        players: totalCount(res.players),
        sessions: rows(res.sessions).length,
        matches: rows(res.matches).length,
        branches: rows(res.branches).length,
        coaches: rows(res.coaches).length,
        teams: rows(res.teams).length,
        trials: rows(res.trials).length,
      }

      if (res.recon || res.fees) {
        const recon = res.recon?.data || {}
        // Same source as the Finance page (reconciliation): all-time net of refunds.
        next.collected = Number(recon.net_collected || 0)
        next.pendingCash = Number(recon.pending_cash_amount || 0)
        next.outstanding = rows(res.fees).reduce((sum, item) => sum + Number(item.balance || 0), 0)
      }

      setStats(next)
      setLoading(false)
    }

    load()

    return () => {
      active = false
    }
  }, [role])

  const heading = {
    OWNER: 'Owner Dashboard',
    BRANCH_MANAGER: 'Branch Manager Dashboard',
    COACH: 'Coach Dashboard',
    ACCOUNTANT: 'Accountant Dashboard',
    PLAYER: 'Player Dashboard',
    PARENT: 'Parent Dashboard',
  }[role] || 'Dashboard'

  const cards = {
    OWNER: [
      ['Branches', stats.branches, Building2, 'blue'],
      ['Total Players', stats.players, Users, 'emerald'],
      ['Coaches', stats.coaches, UserCheck, 'blue'],
      ['Teams', stats.teams, Trophy, 'emerald'],
      ['Pending Trials', stats.trials, ClipboardList, 'amber'],
      ['Collected (net, all time)', money(stats.collected), Wallet, 'emerald'],
      ['Pending Cash', money(stats.pendingCash), Clock, 'amber'],
      ['Training Sessions', stats.sessions, Calendar, 'blue'],
    ],
    BRANCH_MANAGER: [
      ['Branch Players', stats.players, Users, 'emerald'],
      ['Coaches', stats.coaches, UserCheck, 'blue'],
      ['Teams', stats.teams, Trophy, 'emerald'],
      ['Pending Trials', stats.trials, ClipboardList, 'amber'],
      ['Training Sessions', stats.sessions, Calendar, 'blue'],
      ['Matches', stats.matches, Trophy, 'emerald'],
    ],
    COACH: [
      ['My Players', stats.players, Users, 'emerald'],
      ['Training Sessions', stats.sessions, Calendar, 'blue'],
      ['Pending Trials', stats.trials, ClipboardList, 'amber'],
      ['Matches', stats.matches, Trophy, 'emerald'],
    ],
    ACCOUNTANT: [
      ['Players', stats.players, Users, 'emerald'],
      ['Collected (net, all time)', money(stats.collected), Wallet, 'emerald'],
      ['Pending Cash', money(stats.pendingCash), Clock, 'amber'],
      ['Outstanding Fees', money(stats.outstanding), ClipboardList, 'amber'],
    ],
    PLAYER: [
      ['My Player Records', stats.players, Users, 'emerald'],
      ['Training Sessions', stats.sessions, Calendar, 'blue'],
      ['Matches', stats.matches, Trophy, 'emerald'],
    ],
    PARENT: [
      ['Linked Player Records', stats.players, Users, 'emerald'],
      ['Training Sessions', stats.sessions, Calendar, 'blue'],
      ['Matches', stats.matches, Trophy, 'emerald'],
    ],
  }[role] || []

  return (
    <div>
      <div className="mb-6">
        <h2 className="text-xl font-bold text-white">{heading}</h2>
        <p className="mt-1 text-sm text-slate-400">
          Welcome, {user?.full_name || 'User'}
        </p>
      </div>

      {loading ? (
        <div className="glass rounded-xl p-6 text-sm text-slate-400">
          Loading dashboard statistics...
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {cards.map(([label, value, Icon, color]) => (
            <StatCard
              key={label}
              label={label}
              value={value}
              icon={Icon}
              color={color}
            />
          ))}
        </div>
      )}

      <div className="glass mt-8 rounded-xl p-6">
        <h3 className="font-semibold text-white">Quick Information</h3>
        <p className="mt-3 text-sm text-slate-400">
          {role === 'OWNER' &&
            'Manage academy branches, players, coaches, teams, trials and overall finances.'}
          {role === 'BRANCH_MANAGER' &&
            'Monitor your branch players, coaches, teams, training and trials.'}
          {role === 'COACH' &&
            'Manage your players, training sessions, trials and match activities.'}
          {role === 'ACCOUNTANT' &&
            'Monitor collected payments, pending cash and outstanding player fees.'}
          {role === 'PLAYER' &&
            'Check your player information, training schedule and match activities.'}
          {role === 'PARENT' &&
            'Keep track of linked player records, training sessions and matches.'}
        </p>
      </div>
    </div>
  )
}
