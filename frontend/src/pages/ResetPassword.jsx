import { useState } from 'react'
import { Link, useSearchParams, useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import Navbar from '../components/layout/Navbar'
import Input from '../components/ui/Input'
import Button from '../components/ui/Button'
import { authApi } from '../utils/api'

export default function ResetPassword() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [token, setToken] = useState(params.get('token') || '')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [loading, setLoading] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    if (password !== confirm) return toast.error('Passwords do not match')
    setLoading(true)
    try {
      const { data } = await authApi.resetPassword(token, password)
      toast.success(data.message)
      navigate('/login')
    } catch (error) { toast.error(error.response?.data?.detail || 'Password reset failed') }
    finally { setLoading(false) }
  }
  return <div className="min-h-screen bg-cams-deep"><Navbar/><div className="mx-auto max-w-md px-4 py-16"><div className="glass p-8">
    <h1 className="text-2xl font-bold text-white">Set a new password</h1>
    <form onSubmit={submit} className="mt-6 space-y-4">
      <Input label="Reset token" value={token} onChange={(e) => setToken(e.target.value)} required />
      <Input label="New password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} required autoComplete="new-password" />
      <Input label="Confirm new password" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} minLength={8} required autoComplete="new-password" />
      <Button type="submit" loading={loading} className="w-full">Reset Password</Button>
    </form>
    <p className="mt-5 text-center text-sm"><Link to="/login" className="text-emerald-400">Back to login</Link></p>
  </div></div></div>
}
