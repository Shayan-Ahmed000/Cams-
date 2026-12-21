import { useState } from 'react'
import { motion } from 'framer-motion'
import toast from 'react-hot-toast'
import Navbar from '../components/layout/Navbar'
import Input, { Select } from '../components/ui/Input'
import Button from '../components/ui/Button'
import { trialsApi } from '../utils/api'
import {
  isValidPakistanMobile,
  getMobileError,
  getDobError,
  dobInputProps,
  mobileInputProps,
  calculateAge,
  getAgeGroup,
} from '../utils/validators'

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

const getEmailError = (value) => {
  const email = value.trim().toLowerCase()
  if (!email) return ''
  if (!/^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(email)) return 'Enter a valid email address, or leave this field blank.'
  const domain = email.split('@')[1]
  if (domain.endsWith('.dom')) return 'Check your email domain. Did you mean .com?'
  const commonTypos = new Set(['gmaksl.com','gmial.com','gmai.com','gmal.com','gamil.com','gmaill.com','yahooo.com','yaho.com','yhaoo.com','hotmial.com','hotmai.com','hotnail.com','outlok.com','outllook.com','iclould.com'])
  if (commonTypos.has(domain)) return 'Check the spelling of your email provider domain.'
  return ''
}

export default function TrialApply() {
  const [form, setForm] = useState({
    branch_id: '1',
    full_name: '',
    date_of_birth: '',
    phone: '',
    email: '',
    parent_name: '',
    parent_phone: '',
    preferred_role: 'BATSMAN',
    experience_level: 'BEGINNER',
    previous_academy: '',
  })
  const [errors, setErrors] = useState({})
  const [loading, setLoading] = useState(false)
  const [done, setDone] = useState(false)

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const updateName = (key) => (e) => {
    const name = e.target.value
      .replace(/[^A-Za-z\s]/g, '')
      .replace(/\s{2,}/g, ' ')
      .replace(/^\s+/, '')

    set(key, name)
    setErrors((old) => ({
      ...old,
      [key]: name ? getNameError(name) : '',
    }))
  }

  const updateMobile = (key) => (e) => {
    const phone = e.target.value.replace(/\D/g, '').slice(0, 11)
    set(key, phone)
    setErrors((old) => ({
      ...old,
      [key]: phone && !/^03\d{9}$/.test(phone)
        ? 'Enter a valid Pakistani mobile number: 03XXXXXXXXX (11 digits).'
        : '',
    }))
  }

  const validate = () => {
    const e = {}
    const fullNameError = getNameError(form.full_name)
    if (fullNameError) e.full_name = fullNameError

    if (form.parent_name.trim()) {
      const parentNameError = getNameError(form.parent_name)
      if (parentNameError) e.parent_name = parentNameError
    }
    const dobErr = getDobError(form.date_of_birth)
    if (dobErr) e.date_of_birth = dobErr
    const phoneErr = getMobileError(form.phone)
    if (phoneErr) e.phone = phoneErr

    if (getEmailError(form.email)) e.email = getEmailError(form.email)
    if (form.parent_phone && !/^03\d{9}$/.test(form.parent_phone)) {
      e.parent_phone = 'Enter a valid Pakistani mobile number: 03XXXXXXXXX (11 digits).'
    }
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!validate()) return
    setLoading(true)
    try {
      await trialsApi.apply({
        ...form,
        branch_id: Number(form.branch_id),
        email: form.email.trim() || null,
        parent_name: form.parent_name.trim() || null,
        parent_phone: form.parent_phone.trim() || null,
        previous_academy: form.previous_academy.trim() || null,
      })
      setDone(true)
      toast.success('Trial application submitted!')
    } catch (err) {
      const detail = err.response?.data?.detail
      const message = Array.isArray(detail)
        ? detail.map((item) => item.msg || JSON.stringify(item)).join('; ')
        : typeof detail === 'string'
          ? detail
          : detail?.message || err.response?.data?.message || err.message || 'Submission failed'
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  const age = form.date_of_birth ? calculateAge(form.date_of_birth) : null
  const ageGroup = age != null ? getAgeGroup(age) : null

  if (done) {
    return (
      <div className="min-h-screen bg-cams-deep">
        <Navbar />
        <div className="mx-auto max-w-md px-4 py-20 text-center">
          <div className="glass p-8">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-emerald-500/20 text-3xl">
              ✓
            </div>
            <h2 className="text-xl font-bold text-white">Application Received</h2>
            <p className="mt-2 text-slate-400">
              Our coaches will evaluate your trial in FIFO order and contact you on {form.phone}.
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-cams-deep">
      <Navbar />
      <div className="mx-auto max-w-xl px-4 py-12">
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="glass p-8">
          <h1 className="text-2xl font-bold text-white">Trial Application</h1>
          <p className="mt-1 text-sm text-slate-400">Apply for a free trial at an academy branch</p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <Select label="Branch" value={form.branch_id} onChange={(e) => set('branch_id', e.target.value)}>
              <option value="1">Gulshan-e-Iqbal</option>
              <option value="2">DHA Phase 6</option>
              <option value="3">North Nazimabad</option>
            </Select>
            <Input
              label="Full Name"
              value={form.full_name}
              onChange={updateName('full_name')}
              error={errors.full_name}
              required
              maxLength={120}
            />
            <Input
              label="Date of Birth"
              {...dobInputProps()}
              value={form.date_of_birth}
              onChange={(e) => set('date_of_birth', e.target.value)}
              error={errors.date_of_birth}
            />
            {age != null && (
              <p className="text-xs text-emerald-400">
                Age: {age} years {ageGroup && `\u00B7 ${ageGroup}`}
              </p>
            )}
            <Input
              label="Mobile (03XXXXXXXXX)"
              {...mobileInputProps()}
              value={form.phone}
              onChange={updateMobile('phone')}
              error={errors.phone}
            />
            <Input
              label="Email (optional)"
              type="email"
              value={form.email}
              onChange={(e) => {
                const value = e.target.value
                set('email', value)
                setErrors((old) => ({ ...old, email: getEmailError(value) }))
              }}
              onBlur={(e) => setErrors((old) => ({ ...old, email: getEmailError(e.target.value) }))}
              error={errors.email}
            />
            <Input
              label="Parent / Guardian Name (Optional)"
              value={form.parent_name}
              onChange={updateName('parent_name')}
              error={errors.parent_name}
              maxLength={120}
            />
            <Input
              label="Parent Mobile"
              {...mobileInputProps()}
              value={form.parent_phone}
              onChange={updateMobile('parent_phone')}
              error={errors.parent_phone}
            />
            <Select label="Preferred Role" value={form.preferred_role} onChange={(e) => set('preferred_role', e.target.value)}>
              <option value="BATSMAN">Batsman</option>
              <option value="BOWLER">Bowler</option>
              <option value="ALL_ROUNDER">All-rounder</option>
              <option value="WICKET_KEEPER">Wicket-keeper</option>
            </Select>
            <Select label="Experience" value={form.experience_level} onChange={(e) => set('experience_level', e.target.value)}>
              <option value="BEGINNER">Beginner</option>
              <option value="INTERMEDIATE">Intermediate</option>
              <option value="ADVANCED">Advanced</option>
            </Select>
            <Input label="Previous Academy (optional)" value={form.previous_academy} onChange={(e) => set('previous_academy', e.target.value)} />
            <Button type="submit" loading={loading} className="w-full">
              Submit Application
            </Button>
          </form>
        </motion.div>
      </div>
    </div>
  )
}

