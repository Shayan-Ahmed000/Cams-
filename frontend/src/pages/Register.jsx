import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Eye, EyeOff } from 'lucide-react'
import toast from 'react-hot-toast'
import Navbar from '../components/layout/Navbar'
import Input, { Select } from '../components/ui/Input'
import Button from '../components/ui/Button'
import GoogleSignInButton from '../components/GoogleSignInButton'
import { authApi, branchesApi } from '../utils/api'
import { asList } from '../utils/format'
import { getPasswordError } from '../utils/validators'
import { getEmailError, getEmailSuggestion } from '../utils/emailValidation'

const getNameError = (value) => {
  const name = value.trim()
  if (!name) return 'Name is required.'
  if ((name.match(/[A-Za-z]/g) || []).length < 3) {
    return 'Name must contain at least 3 letters.'
  }
  if (!/^[A-Za-z]+(?: [A-Za-z]+)*$/.test(name)) {
    return 'Name must contain only letters and spaces.'
  }
  return ''
}

export default function Register() {
  const navigate = useNavigate()
  const [step, setStep] = useState('register')
  const fallbackBranches = [
    { branch_id: 1, name: 'Gulshan-e-Iqbal Branch' },
    { branch_id: 2, name: 'DHA Phase 6 Branch' },
    { branch_id: 3, name: 'North Nazimabad Branch' },
  ]
  const [branches, setBranches] = useState(fallbackBranches)
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', branch_id: '1', password: '', confirm: '' })
  const [code, setCode] = useState('')
  const [previewCode, setPreviewCode] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [phoneError, setPhoneError] = useState('')
  const [nameError, setNameError] = useState('')
  const [emailError, setEmailError] = useState('')
  const [emailSuggestion, setEmailSuggestion] = useState('')

  useEffect(() => {
    branchesApi.list().then(({ data }) => {
      const list = asList(data)
      if (list.length >= 3) setBranches(list)
      if (list.length) setForm((old) => (old.branch_id ? old : { ...old, branch_id: String(list[0].branch_id) }))
    }).catch(() => {})
  }, [])

  const update = (key) => (e) =>
    setForm((old) => ({ ...old, [key]: e.target.value }))

  const updateEmail = (e) => {
    const email = e.target.value
    const error = getEmailError(email)
    setForm((old) => ({ ...old, email }))
    setEmailError(error)
    setEmailSuggestion(error ? '' : getEmailSuggestion(email) || '')
  }

  const updateName = (e) => {
    const fullName = e.target.value
      .replace(/[^A-Za-z\s]/g, '')
      .replace(/\s{2,}/g, ' ')
      .replace(/^\s+/, '')

    setForm((old) => ({ ...old, full_name: fullName }))
    setNameError(fullName ? getNameError(fullName) : '')
  }

  const updatePhone = (e) => {
    const phone = e.target.value.replace(/\D/g, '').slice(0, 11)
    setForm((old) => ({ ...old, phone }))
    setPhoneError(
      phone && !/^03\d{9}$/.test(phone)
        ? 'Enter a valid Pakistani mobile number: 03XXXXXXXXX (11 digits).'
        : ''
    )
  }

  const showApiError = (error, fallback) => {
    const status = error.response?.status
    const detail = error.response?.data?.detail

    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg || JSON.stringify(item)).join(' | ')
      : typeof detail === 'string'
        ? detail
        : error.response?.data?.message || error.message || fallback

    console.error('CAMS API Error:', {
      status,
      response: error.response?.data,
      message: error.message,
    })

    toast.error(
      status ? `${fallback} (${status}): ${message}` : `${fallback}: ${message}`
    )
  }

  const submitRegistration = async (e) => {
    e.preventDefault()

    const emailValidationError = getEmailError(form.email, { required: true })
    setEmailError(emailValidationError)
    if (emailValidationError) return

    const validationError = getNameError(form.full_name)
    if (validationError) {
      setNameError(validationError)
      return
    }

    if (!/^03\d{9}$/.test(form.phone)) {
      setPhoneError('Enter a valid Pakistani mobile number: 03XXXXXXXXX (11 digits).')
      return
    }

    if (form.password !== form.confirm) {
      return toast.error('Passwords do not match')
    }

    const pwErr = getPasswordError(form.password)
    if (pwErr) {
      return toast.error(pwErr)
    }

    setLoading(true)

    try {
      const { data } = await authApi.register({
        full_name: form.full_name.trim(),
        email: form.email,
        phone: form.phone.trim(),
        branch_id: form.branch_id ? Number(form.branch_id) : null,
        password: form.password,
      })

      if (data.email_delivery === 'not_configured' && !data.dev_preview) {
        // No SMTP and not in debug mode: nothing was emailed, so don't ask for a code.
        toast(data.message, { duration: 12000, icon: '??' })
        navigate('/login', { state: { email: form.email } })
        return
      }
      setPreviewCode(data.dev_preview?.verification_code || '')
      setStep('verify')
      toast.success(data.message || 'Verification code sent')
    } catch (error) {
      showApiError(error, 'Signup failed')
    } finally {
      setLoading(false)
    }
  }

  const verify = async (e) => {
    e.preventDefault()
    setLoading(true)

    try {
      const { data } = await authApi.verifyEmail(form.email, code)
      toast.success(data.message || 'Email verified')
      navigate('/login', { state: { email: form.email } })
    } catch (error) {
      showApiError(error, 'Verification failed')
    } finally {
      setLoading(false)
    }
  }

  const resend = async () => {
    setLoading(true)

    try {
      const { data } = await authApi.resendVerification(form.email)
      setPreviewCode(data.dev_preview?.verification_code || '')
      toast.success(data.message || 'Verification code requested')
    } catch (error) {
      showApiError(error, 'Could not resend code')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-cams-deep">
      <Navbar />

      <div className="mx-auto flex max-w-md flex-col items-center px-4 py-12">
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass w-full p-8"
        >
          {step === 'register' ? (
            <>
              <h1 className="text-2xl font-bold text-white">
                Create your CAMS account
              </h1>

              <p className="mt-1 text-sm text-slate-400">
                Register as a player. Your account will be activated after email verification.
              </p>

              <form onSubmit={submitRegistration} noValidate autoComplete="off" className="mt-6 space-y-4">
                <Input
                  label="Full name"
                  value={form.full_name}
                  onChange={updateName}
                  error={nameError}
                  required
                  minLength={2}
                  maxLength={120}
                  pattern="[A-Za-z]+(?: [A-Za-z]+)*"
                  title="Use English letters and spaces only"
                  autoComplete="name"
                />

                <Input
                  label="Email"
                  type="email"
                  value={form.email}
                  onChange={updateEmail}
                  error={emailError}
                  required
                  name="cams_reg_email"
                  autoComplete="off"
                />
                {emailSuggestion && (
                  <p className="-mt-2 text-sm text-amber-300">
                    Did you mean{' '}
                    <button type="button" className="font-semibold underline" onClick={() => {
                      setForm((old) => ({ ...old, email: emailSuggestion }))
                      setEmailSuggestion('')
                      setEmailError('')
                    }}>
                      {emailSuggestion}
                    </button>
                    ?
                  </p>
                )}

                <Input
                  label="Phone"
                  value={form.phone}
                  onChange={updatePhone}
                  error={phoneError}
                  placeholder="03001234567"
                  type="tel"
                  required
                  minLength={11}
                  maxLength={11}
                  pattern="03[0-9]{9}"
                  inputMode="numeric"
                  title="Enter 11 digits starting with 03"
                />
                <Select
                  label="Preferred Branch"
                  value={form.branch_id}
                  onChange={update('branch_id')}
                >
                  {branches.map((b) => (
                    <option key={b.branch_id} value={b.branch_id}>
                      {b.name}
                    </option>
                  ))}
                </Select>


                <div className="relative">
                  <Input
                    label="Password (8+ characters, letters and numbers)"
                    name="cams_reg_password"
                    type={showPassword ? 'text' : 'password'}
                    value={form.password}
                    onChange={update('password')}
                    required
                    minLength={8}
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

                <div className="relative">
                  <Input
                    label="Confirm password"
                    name="cams_reg_confirm_password"
                    type={showConfirm ? 'text' : 'password'}
                    value={form.confirm}
                    onChange={update('confirm')}
                    required
                    minLength={8}
                    autoComplete="new-password"
                    className="pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirm((prev) => !prev)}
                    aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                    className="absolute right-3 top-[34px] text-slate-400 hover:text-white"
                  >
                    {showConfirm ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>

                <Button type="submit" loading={loading} className="w-full">
                  Create Account
                </Button>
              </form>

              <div className="my-5 flex items-center gap-3">
                <div className="h-px flex-1 bg-slate-700" />
                <span className="text-xs text-slate-500">OR</span>
                <div className="h-px flex-1 bg-slate-700" />
              </div>

              <GoogleSignInButton />

              <p className="mt-6 text-center text-sm text-slate-400">
                Already registered?{' '}
                <Link
                  to="/login"
                  className="text-emerald-400 hover:underline"
                >
                  Sign in
                </Link>
              </p>
            </>
          ) : (
            <>
              <h1 className="text-2xl font-bold text-white">
                Verify your email
              </h1>

              <p className="mt-2 text-sm text-slate-400">
                Enter the 6-digit code sent to{' '}
                <span className="text-white">{form.email}</span>.
              </p>

              {previewCode && (
                <div className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-200">
                  Development code:{' '}
                  <strong className="tracking-widest">{previewCode}</strong>
                  <br />
                  <span className="text-xs">
                    Configure SMTP to deliver this code by email.
                  </span>
                </div>
              )}

              <form onSubmit={verify} className="mt-6 space-y-4">
                <Input
                  label="6-digit verification code"
                  value={code}
                  onChange={(e) =>
                    setCode(e.target.value.replace(/\D/g, '').slice(0, 6))
                  }
                  required
                  minLength={6}
                  maxLength={6}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                />

                <Button type="submit" loading={loading} className="w-full">
                  Verify Email
                </Button>
              </form>

              <button
                type="button"
                onClick={resend}
                disabled={loading}
                className="mt-4 w-full text-sm text-emerald-400 hover:underline"
              >
                Resend verification code
              </button>
            </>
          )}
        </motion.div>
      </div>
    </div>
  )
}

