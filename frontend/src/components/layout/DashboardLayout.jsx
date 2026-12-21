import { Suspense, useEffect, useState } from 'react'
import { NavLink, Outlet, Navigate, useLocation } from 'react-router-dom'
import { branchesApi } from '../../utils/api'
import ErrorBoundary from '../ErrorBoundary'
import NotificationBell from '../NotificationBell'
import { useAuth } from '../../context/AuthContext'
import {
  LayoutDashboard, Users, UserPlus, Calendar, ClipboardList,
  Trophy, Wallet, Package, MapPin, LogOut, Building2, Target, Network
} from 'lucide-react'

const NAV = {
  OWNER: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
    { to: '/dashboard/branches', icon: Building2, label: 'Branches' },
    { to: '/dashboard/players', icon: Users, label: 'Players' },
    { to: '/dashboard/coaches', icon: UserPlus, label: 'Coaches' },
    { to: '/dashboard/staff', icon: Users, label: 'Staff' },
    { to: '/dashboard/teams', icon: Target, label: 'Teams' },
    { to: '/dashboard/training', icon: Calendar, label: 'Training' },
    { to: '/dashboard/trials', icon: ClipboardList, label: 'Trials' },
    { to: '/dashboard/bookings', icon: MapPin, label: 'Bookings' },
    { to: '/dashboard/matches', icon: Trophy, label: 'Matches' },
    { to: '/dashboard/finance', icon: Wallet, label: 'Finance' },
    { to: '/dashboard/inventory', icon: Package, label: 'Inventory' },
    { to: '/dashboard/dsa', icon: Network, label: 'DSA tools' },
  ],
  BRANCH_MANAGER: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
    { to: '/dashboard/players', icon: Users, label: 'Players' },
    { to: '/dashboard/coaches', icon: UserPlus, label: 'Coaches' },
    { to: '/dashboard/staff', icon: Users, label: 'Staff' },
    { to: '/dashboard/teams', icon: Target, label: 'Teams' },
    { to: '/dashboard/training', icon: Calendar, label: 'Training' },
    { to: '/dashboard/trials', icon: ClipboardList, label: 'Trials' },
    { to: '/dashboard/bookings', icon: MapPin, label: 'Bookings' },
    { to: '/dashboard/matches', icon: Trophy, label: 'Matches' },
    { to: '/dashboard/finance', icon: Wallet, label: 'Finance' },
    { to: '/dashboard/inventory', icon: Package, label: 'Inventory' },
    { to: '/dashboard/dsa', icon: Network, label: 'DSA tools' },
  ],
  COACH: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
    { to: '/dashboard/players', icon: Users, label: 'Players' },
    { to: '/dashboard/training', icon: Calendar, label: 'Training' },
    { to: '/dashboard/trials', icon: ClipboardList, label: 'Trials' },
    { to: '/dashboard/bookings', icon: MapPin, label: 'Bookings' },
    { to: '/dashboard/matches', icon: Trophy, label: 'Matches' },
    { to: '/dashboard/dsa', icon: Network, label: 'DSA tools' },
  ],
  ACCOUNTANT: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
    { to: '/dashboard/finance', icon: Wallet, label: 'Finance' },
    { to: '/dashboard/inventory', icon: Package, label: 'Inventory' },
    { to: '/dashboard/players', icon: Users, label: 'Players' },
  ],
  PLAYER: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'My Dashboard' },
    { to: '/dashboard/matches', icon: Trophy, label: 'Matches' },
    { to: '/dashboard/my-stats', icon: Trophy, label: 'My Stats' },
    { to: '/dashboard/my-fees', icon: Wallet, label: 'My Fees' },
    { to: '/dashboard/training', icon: Calendar, label: 'Schedule' },
  ],
  PARENT: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
    { to: '/dashboard/matches', icon: Trophy, label: 'Matches' },
    { to: '/dashboard/my-fees', icon: Wallet, label: 'Fees' },
    { to: '/dashboard/training', icon: Calendar, label: 'Schedule' },
  ],
}

export default function DashboardLayout() {
  const { user, loading, logout } = useAuth()
  const location = useLocation()
  const [branches, setBranches] = useState([])

  useEffect(() => {
    if (!user?.branch_id) return
    branchesApi.list().then((r) => setBranches(r.data || [])).catch(() => {})
  }, [user?.branch_id])

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cams-deep">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-emerald-500 border-t-transparent" />
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace />

  const items = NAV[user.role] || NAV.PLAYER
  // Role route guard: a role may only open pages listed in its own navigation
  const path = location.pathname.replace(/\/+$/, '') || '/dashboard'
  if (!items.some((item) => item.to === path)) return <Navigate to="/dashboard" replace />

  return (
    <div className="flex min-h-screen bg-cams-deep">
      <aside className="dashboard-sidebar fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r border-white/5 bg-slate-950/90 backdrop-blur lg:flex">
        <div className="dashboard-brand flex items-center gap-2 border-b border-white/5 px-4 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-400 to-emerald-600 text-sm font-bold text-white">
            SC
          </div>
          <div>
            <p className="text-sm font-bold text-white">CAMS</p>
            <p className="text-[10px] text-slate-400">{user.role.replace('_', ' ')}</p>
          </div>
        </div>
        <nav aria-label="Main navigation" className="flex-1 space-y-0.5 overflow-y-auto p-3">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/dashboard'}
              className={({ isActive }) =>
                `dashboard-nav-link flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'dashboard-nav-active bg-emerald-500/15 text-emerald-400'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-white'
                }`
              }
            >
              <item.icon className="h-4 w-4" />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="dashboard-sidebar-footer border-t border-white/5 p-3">
          <p className="truncate px-3 text-xs text-slate-400">{user.full_name}</p>
          <p className="truncate px-3 text-[10px] text-slate-500">{user.email}</p>
          <button
            onClick={logout}
            className="mt-2 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-slate-400 hover:bg-slate-800 hover:text-red-400"
          >
            <LogOut className="h-4 w-4" /> Logout
          </button>
        </div>
      </aside>

      <main className="min-w-0 flex-1 lg:ml-60">
        <div className="dashboard-topbar relative z-30 flex items-center justify-between gap-3 border-b border-white/5 bg-slate-950/50 px-4 py-3 lg:px-8">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold text-white">
              Welcome, {user.full_name?.split(' ')[0]}
            </h1>
            <p className="text-xs text-slate-400">
              {user.role.replace('_', ' ')}
              {user.branch_id
                ? ` \u00B7 ${user.branch_name || branches.find((b) => b.branch_id === user.branch_id)?.name || `Branch #${user.branch_id}`}`
                : (user.role === 'OWNER' ? ' \u00B7 All Branches' : ' \u00B7 Unassigned Branch')}
            </p>
          </div>
          <NotificationBell />
        </div>
        <nav aria-label="Mobile navigation" className="dashboard-mobile-nav flex gap-1 overflow-x-auto border-b border-white/5 bg-slate-950/70 px-3 py-2 lg:hidden">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/dashboard'}
              className={({ isActive }) =>
                `flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  isActive ? 'bg-emerald-500/15 text-emerald-400' : 'text-slate-400'
                }`
              }
            >
              <item.icon className="h-3.5 w-3.5" />
              {item.label}
            </NavLink>
          ))}
          <button onClick={logout} className="flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs text-slate-400">
            <LogOut className="h-3.5 w-3.5" /> Logout
          </button>
        </nav>
        <div className="dashboard-content p-4 lg:p-8">
          <ErrorBoundary resetKey={location.pathname}>
            <Suspense fallback={<div role="status" className="py-10 text-center text-sm text-slate-400">Loading...</div>}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </div>
      </main>
    </div>
  )
}
