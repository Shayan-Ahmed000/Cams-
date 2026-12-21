import Navbar from '../components/layout/Navbar'
import Card from '../components/ui/Card'
import { Link, useNavigate } from 'react-router-dom'
import { useState } from 'react'
import toast from 'react-hot-toast'
import Input from '../components/ui/Input'
import { authApi } from '../utils/api'
import Button from '../components/ui/Button'

function Shell({ title, children }) {
  return (
    <div className="min-h-screen bg-cams-deep">
      <Navbar />
      <div className="mx-auto max-w-5xl px-4 py-12">
        <h1 className="mb-6 text-3xl font-bold text-white">{title}</h1>
        {children}
      </div>
    </div>
  )
}

export function Programs() {
  return (
    <Shell title="Programs & Batches">
      <div className="grid gap-4 md:grid-cols-3">
        {[
          { t: 'Under-13', d: 'Foundation skills, fun drills, basic technique' },
          { t: 'Under-16', d: 'Competitive pathway, match practice, fitness' },
          { t: 'Under-19 / Senior', d: 'Elite performance, advanced tactics' },
        ].map((p) => (
          <Card key={p.t}>
            <h3 className="font-semibold text-white">{p.t}</h3>
            <p className="mt-2 text-sm text-slate-400">{p.d}</p>
          </Card>
        ))}
      </div>
      <div className="mt-8">
        <Link to="/trials"><Button>Apply for Trial</Button></Link>
      </div>
    </Shell>
  )
}

export function CoachesPublic() {
  return (
    <Shell title="Coaches Directory">
      <div className="grid gap-4 md:grid-cols-2">
        {[
          { n: 'Asif Iqbal', s: 'Batting & Mentoring', y: 12 },
          { n: 'Bilal Khan', s: 'Fast Bowling', y: 8 },
          { n: 'Hamza Shah', s: 'Spin & Fielding', y: 10 },
          { n: 'Saad Ali', s: 'Fitness & Strength', y: 6 },
        ].map((c) => (
          <Card key={c.n}>
            <h3 className="font-semibold text-white">{c.n}</h3>
            <p className="text-sm text-emerald-400">{c.s}</p>
            <p className="text-xs text-slate-400">{c.y} years experience · PCB certified</p>
          </Card>
        ))}
      </div>
    </Shell>
  )
}

export function Grounds() {
  return (
    <Shell title="Grounds & Facilities">
      <div className="grid gap-4 md:grid-cols-2">
        {[
          { n: 'Gulshan Main Oval', f: 'Grass · Floodlights · 500 capacity' },
          { n: 'Gulshan Net Complex', f: 'Astro turf + Matting nets' },
          { n: 'DHA Seaview Ground', f: 'Grass · Floodlights · Indoor nets' },
          { n: 'NNZ Central Ground', f: 'Grass · Floodlights · Practice nets' },
        ].map((g) => (
          <Card key={g.n}>
            <h3 className="font-semibold text-white">{g.n}</h3>
            <p className="text-sm text-slate-400">{g.f}</p>
          </Card>
        ))}
      </div>
    </Shell>
  )
}

export function Contact() {
  return (
    <Shell title="Contact Us">
      <Card>
        <p className="text-slate-300">Contact information will be announced soon.</p>
        
        <p className="mt-4 text-sm text-slate-400">
          Branches: Gulshan-e-Iqbal · DHA Phase 6 · North Nazimabad
        </p>
      </Card>
    </Shell>
  )
}

export function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [previewToken, setPreviewToken] = useState('')
  const navigate = useNavigate()
  const submit = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      const { data } = await authApi.forgotPassword(email)
      toast.success(data.message || 'If the account exists, reset instructions have been sent.')
      const token = data.dev_preview?.reset_token
      if (token) setPreviewToken(token)
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Could not request password reset')
    } finally { setLoading(false) }
  }
  return (
    <Shell title="Forgot Password">
      <Card>
        <p className="mb-5 text-sm text-slate-400">Enter the email address linked to your CAMS account. We will send a secure password reset link.</p>
        <form onSubmit={submit} className="max-w-md space-y-4">
          <Input label="Email address" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          <Button type="submit" loading={loading}>Send reset link</Button>
        </form>
        {previewToken && <div className="mt-5 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-100">
          SMTP is not configured. Development reset token: <code className="break-all">{previewToken}</code>
          <button type="button" onClick={() => navigate(`/reset-password?token=${encodeURIComponent(previewToken)}`)} className="mt-3 block text-emerald-300 underline">Continue to reset password</button>
        </div>}
        <Link to="/login" className="mt-5 inline-block text-emerald-400 hover:underline">Back to Login</Link>
      </Card>
    </Shell>
  )
}
