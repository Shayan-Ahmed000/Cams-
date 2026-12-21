import { lazy, Suspense } from 'react'
import { Routes, Route } from 'react-router-dom'

// Route-level code splitting: every page is its own chunk, loaded when first visited.
const Home = lazy(() => import('./pages/Home'))
const Login = lazy(() => import('./pages/Login'))
const Register = lazy(() => import('./pages/Register'))
const ResetPassword = lazy(() => import('./pages/ResetPassword'))
const TrialApply = lazy(() => import('./pages/TrialApply'))
const Programs = lazy(() => import('./pages/PublicPages').then((m) => ({ default: m.Programs })))
const CoachesPublic = lazy(() => import('./pages/PublicPages').then((m) => ({ default: m.CoachesPublic })))
const Grounds = lazy(() => import('./pages/PublicPages').then((m) => ({ default: m.Grounds })))
const Contact = lazy(() => import('./pages/PublicPages').then((m) => ({ default: m.Contact })))
const ForgotPassword = lazy(() => import('./pages/PublicPages').then((m) => ({ default: m.ForgotPassword })))
const DashboardLayout = lazy(() => import('./components/layout/DashboardLayout'))
const Overview = lazy(() => import('./pages/dashboard/Overview'))
const Players = lazy(() => import('./pages/dashboard/Players'))
const Trials = lazy(() => import('./pages/dashboard/Trials'))
const Matches = lazy(() => import('./pages/dashboard/Matches'))
const Finance = lazy(() => import('./pages/dashboard/Finance'))
const MyStatsPage = lazy(() => import('./pages/dashboard/SimpleModules').then((m) => ({ default: m.MyStatsPage })))
const CoachesPage = lazy(() => import('./pages/dashboard/CoachesPage'))
const StaffPage = lazy(() => import('./pages/dashboard/StaffPage'))
const TeamsPage = lazy(() => import('./pages/dashboard/TeamsPage'))
const BranchesPage = lazy(() => import('./pages/dashboard/BranchesPage'))
const TrainingPage = lazy(() => import('./pages/dashboard/TrainingPage'))
const BookingsPage = lazy(() => import('./pages/dashboard/BookingsPage'))
const InventoryPage = lazy(() => import('./pages/dashboard/InventoryPage'))
const MyFeesPage = lazy(() => import('./pages/dashboard/MyFeesPage'))
const DsaTools = lazy(() => import('./pages/dashboard/DsaTools'))

export function PageLoader() {
  return (
    <div role="status" aria-live="polite" className="flex min-h-[40vh] items-center justify-center text-sm text-slate-400">
      Loading...
    </div>
  )
}

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        {/* Public */}
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/programs" element={<Programs />} />
        <Route path="/coaches" element={<CoachesPublic />} />
        <Route path="/grounds" element={<Grounds />} />
        <Route path="/trials" element={<TrialApply />} />
        <Route path="/contact" element={<Contact />} />

        {/* Dashboard (auth required) */}
        <Route path="/dashboard" element={<DashboardLayout />}>
          <Route index element={<Overview />} />
          <Route path="branches" element={<BranchesPage />} />
          <Route path="players" element={<Players />} />
          <Route path="coaches" element={<CoachesPage />} />
          <Route path="staff" element={<StaffPage />} />
          <Route path="teams" element={<TeamsPage />} />
          <Route path="training" element={<TrainingPage />} />
          <Route path="trials" element={<Trials />} />
          <Route path="bookings" element={<BookingsPage />} />
          <Route path="matches" element={<Matches />} />
          <Route path="finance" element={<Finance />} />
          <Route path="inventory" element={<InventoryPage />} />
          <Route path="my-stats" element={<MyStatsPage />} />
          <Route path="my-fees" element={<MyFeesPage />} />
          <Route path="dsa" element={<DsaTools />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
