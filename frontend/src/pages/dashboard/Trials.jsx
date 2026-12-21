import { notifyVerification } from '../../utils/verification'
import { useEffect, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import toast from 'react-hot-toast'
import { trialsApi } from '../../utils/api'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input from '../../components/ui/Input'
import { asList } from '../../utils/format'
import { getPasswordError, getEmailError } from '../../utils/validators'
import { useAuth } from '../../context/AuthContext'

export default function Trials() {
  const { hasRole } = useAuth()
  const [list, setList] = useState([])
  const [loading, setLoading] = useState(true)
  const [convertId, setConvertId] = useState(null)
  const [convertForm, setConvertForm] = useState({ email: '', password: '' })
  const [showConvertPassword, setShowConvertPassword] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await trialsApi.list({})
      setList(asList(data))
    } catch {
      toast.error('Failed to load trials')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const evaluate = async (id, status) => {
    try {
      await trialsApi.evaluate(id, { status })
      toast.success(`Marked ${status}`)
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed')
    }
  }

  const [taking, setTaking] = useState(false)
  const takeNext = async () => {
    setTaking(true)
    try {
      const { data } = await trialsApi.queueNext({})
      toast.success(`Next in queue: ${data?.application?.full_name || 'application'} is now under evaluation`)
      load()
    } catch (err) {
      const d = err.response?.data?.detail
      toast.error(typeof d === 'string' ? d : 'Could not take the next application')
    } finally {
      setTaking(false)
    }
  }

  const convert = async (id) => {
    const err = getEmailError(convertForm.email) || getPasswordError(convertForm.password)
    if (err) {
      toast.error(err)
      return
    }
    try {
      const { data: converted } = await trialsApi.convert(id, convertForm)
      notifyVerification(converted?.player, convertForm.email)
      toast.success('Converted to registered player')
      setConvertId(null)
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Convert failed')
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Trial Queue (first come, first served)</h2>
        {hasRole('OWNER', 'BRANCH_MANAGER', 'COACH') && (
          <Button loading={taking} onClick={takeNext}>Take next in queue</Button>
        )}
      </div>
      <p className="mb-4 text-xs text-slate-400">
        Flow: Pending → Under evaluation → Accepted → (manager) Convert to Player. An accepted trial is not a player yet; a Branch Manager or Owner creates the login by converting it.
      </p>
      {loading ? (
        <p className="text-slate-400">Loading…</p>
      ) : list.length === 0 ? (
        <Card className="text-center text-slate-400">No trial applications</Card>
      ) : (
        <div className="space-y-3">
          {asList(list).map((t) => (
            <Card key={t.application_id} hover={false}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-white">
                    {t.queue_position ? <span className="mr-2 rounded-md bg-amber-500/15 px-1.5 py-0.5 text-xs text-amber-400">#{t.queue_position} in queue</span> : null}
                    {t.full_name}
                  </p>
                  <p className="text-sm text-slate-400">
                    {t.branch_name} · {t.preferred_role} · {t.experience_level} · {t.phone}
                  </p>
                  <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs ${
                    t.status === 'PENDING' ? 'bg-amber-500/15 text-amber-400' :
                    t.status === 'ACCEPTED' ? 'bg-emerald-500/15 text-emerald-400' :
                    t.status === 'CONVERTED' ? 'bg-blue-500/15 text-blue-400' :
                    'bg-slate-500/15 text-slate-400'
                  }`}>{t.status}</span>
                  {t.status === 'ACCEPTED' && (
                    <p className="mt-1 text-xs text-emerald-300">
                      {hasRole('OWNER', 'BRANCH_MANAGER') ? 'Accepted — ready to convert into a player.' : 'Accepted — waiting for the Branch Manager to convert this into a player.'}
                    </p>
                  )}
                  {t.status === 'CONVERTED' && (
                    <p className="mt-1 text-xs text-blue-300">Now a registered player{t.converted_player_name ? `: ${t.converted_player_name}` : ''}.</p>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  {t.status === 'PENDING' || t.status === 'UNDER_EVALUATION' ? (
                    <>
                      <Button variant="primary" onClick={() => evaluate(t.application_id, 'ACCEPTED')}>Accept</Button>
                      <Button variant="danger" onClick={() => evaluate(t.application_id, 'REJECTED')}>Reject</Button>
                      <Button variant="outline" onClick={() => evaluate(t.application_id, 'WAITLISTED')}>Waitlist</Button>
                    </>
                  ) : null}
                  {t.status === 'ACCEPTED' && hasRole('OWNER', 'BRANCH_MANAGER') && (
                    <Button variant="gold" onClick={() => setConvertId(t.application_id)}>Convert to Player</Button>
                  )}
                </div>
              </div>
                            {convertId === t.application_id && (
                <div className="mt-4 grid gap-2 border-t border-white/5 pt-4 sm:grid-cols-3" autoComplete="off">
                  <Input
                    label="Email for login"
                    name="cams_convert_email"
                    value={convertForm.email}
                    onChange={(e) => setConvertForm({ ...convertForm, email: e.target.value })}
                    autoComplete="off"
                  />
                  <div className="relative">
                    <Input
                      label="Password"
                      name="cams_convert_password"
                      type={showConvertPassword ? 'text' : 'password'}
                      value={convertForm.password}
                      onChange={(e) => setConvertForm({ ...convertForm, password: e.target.value })}
                      autoComplete="new-password"
                      className="pr-10"
                    />
                    <button
                      type="button"
                      onClick={() => setShowConvertPassword((prev) => !prev)}
                      aria-label={showConvertPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-3 top-[34px] text-slate-400 hover:text-white"
                    >
                      {showConvertPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  <div className="flex items-end gap-2">
                    <Button onClick={() => convert(t.application_id)}>Confirm Convert</Button>
                    <Button variant="ghost" onClick={() => setConvertId(null)}>Cancel</Button>
                  </div>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
