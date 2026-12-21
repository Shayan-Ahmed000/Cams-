import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Eye, EyeOff } from 'lucide-react'
import toast from 'react-hot-toast'
import { useAuth } from '../context/AuthContext'
import Input from '../components/ui/Input'
import Button from '../components/ui/Button'
import Navbar from '../components/layout/Navbar'
import GoogleSignInButton from '../components/GoogleSignInButton'
import VerifyEmailPanel from '../components/VerifyEmailPanel'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [needsVerify, setNeedsVerify] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!email || !password) {
      toast.error('Email and password required')
      return
    }
    setLoading(true)
    try {
      const user = await login(email, password)
      toast.success(`Welcome, ${user.full_name}`)
      navigate('/dashboard')
    } catch (err) {
      const msg = err.response?.data?.detail || 'Invalid email or password'
      if (err.response?.status === 403 && typeof msg === 'string' && /verify your email/i.test(msg)) {
        setNeedsVerify(true)
        return
      }
      toast.error(typeof msg === 'string' ? msg : 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-cams-deep">
      <Navbar />
      <div className="mx-auto flex max-w-md flex-col items-center px-4 py-16">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass w-full p-8"
        >
          {needsVerify ? (
            <VerifyEmailPanel
              email={email}
              onCancel={() => setNeedsVerify(false)}
              onVerified={async () => {
                const user = await login(email, password)
                toast.success(`Welcome, ${user.full_name}`)
                navigate('/dashboard')
              }}
            />
          ) : (<>
          <h1 className="text-2xl font-bold text-white">Sign in to CAMS</h1>
          <p className="mt-1 text-sm text-slate-400">Cricket Academy Management System</p>

          <form onSubmit={handleSubmit} autoComplete="off" className="mt-6 space-y-4">
            <Input
              label="Email"
              name="cams_login_email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Enter your email"
              autoComplete="off"
            />
            <div className="relative">
              <Input
                label="Password"
                name="cams_login_password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                autoComplete="new-password"
                className="pr-10"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                className="absolute right-3 top-[34px] text-slate-400 hover:text-white"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            <div className="flex justify-end">
              <Link to="/forgot-password" className="text-xs text-emerald-400 hover:underline">
                Forgot password?
              </Link>
            </div>
            <Button type="submit" loading={loading} className="w-full">
              Sign In
            </Button>
          </form>

          <div className="my-5 flex items-center gap-3"><div className="h-px flex-1 bg-slate-700"/><span className="text-xs text-slate-500">OR</span><div className="h-px flex-1 bg-slate-700"/></div>
          <GoogleSignInButton />
          <p className="mt-6 text-center text-sm text-slate-400">
            New to CAMS? <Link to="/register" className="text-emerald-400 hover:underline">Create an account</Link>
          </p>
          </>)}
        </motion.div>
      </div>
    </div>
  )
}
