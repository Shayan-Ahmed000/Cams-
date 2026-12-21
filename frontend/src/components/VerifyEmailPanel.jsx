import { useState } from 'react'
import toast from 'react-hot-toast'
import { authApi } from '../utils/api'
import Input from './ui/Input'
import Button from './ui/Button'

// Email verification step: asks for the 6-digit code sent to the user's email.
export default function VerifyEmailPanel({ email, onVerified, onCancel }) {
  const [code, setCode] = useState('')
  const [preview, setPreview] = useState('')
  const [loading, setLoading] = useState(false)

  const send = async (silent = false) => {
    try {
      const { data } = await authApi.resendVerification(email)
      setPreview(data.dev_preview?.verification_code || '')
      if (!silent) toast.success(data.message || 'Verification code sent')
    } catch (err) {
      if (!silent) toast.error(err.response?.data?.detail || 'Could not send code')
    }
  }

  const submit = async (e) => {
    e.preventDefault()
    if (!/^\d{6}$/.test(code)) return toast.error('Enter the 6-digit code')
    setLoading(true)
    try {
      await authApi.verifyEmail(email, code)
      toast.success('Email verified')
      await onVerified()
    } catch (err) {
      const d = err.response?.data?.detail
      toast.error(typeof d === 'string' ? d : 'Verification failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-bold text-white">Verify your email</h1>
      <p className="mt-1 text-sm text-slate-400">Enter the 6-digit code sent to <span className="text-slate-200">{email}</span>. Didn't get one? Use “Resend code”.</p>
      {preview && (
        <div className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          Development code: <span className="font-mono text-base font-bold">{preview}</span>
          <p className="mt-1 text-amber-300/80">Email (SMTP) is not configured, so the code is shown here.</p>
        </div>
      )}
      <form onSubmit={submit} className="mt-5 space-y-4">
        <Input label="6-digit verification code" name="code" value={code} inputMode="numeric" autoComplete="one-time-code"
          onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} placeholder="123456" />
        <Button type="submit" loading={loading} className="w-full">Verify &amp; sign in</Button>
      </form>
      <div className="mt-4 flex justify-between text-sm">
        <button type="button" onClick={() => send(false)} className="text-emerald-400 hover:underline">Resend code</button>
        <button type="button" onClick={onCancel} className="text-slate-400 hover:underline">Back</button>
      </div>
    </div>
  )
}
