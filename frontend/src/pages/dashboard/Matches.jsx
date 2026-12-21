import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { scoringApi, teamsApi, bookingsApi } from '../../utils/api'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { useAuth } from '../../context/AuthContext'
import { asList, todayISO } from '../../utils/format'

const RUNS = [0, 1, 2, 3, 4, 6]
const EXTRAS = ['NONE', 'WIDE', 'NO_BALL', 'BYE', 'LEG_BYE']
const WICKETS = ['BOWLED', 'CAUGHT', 'LBW', 'RUN_OUT', 'STUMPED', 'HIT_WICKET', 'OBSTRUCTING', 'HANDLED_BALL', 'TIMED_OUT', 'RETIRED_OUT']
const STRIKER_ONLY = ['BOWLED', 'CAUGHT', 'LBW', 'STUMPED', 'HIT_WICKET']
const NEEDS_FIELDER = ['CAUGHT', 'RUN_OUT', 'STUMPED']
const FORMAT_OVERS = { T10: 10, T20: 20, ODI: 50 }
const LIVE = ['INNINGS1', 'INNINGS2']

// Turn a FastAPI error (string detail or 422 array) into readable text
const errText = (err, fallback) => {
  const d = err?.response?.data?.detail
  if (!d) return err?.response ? fallback : 'Network error, is the server running?'
  if (typeof d === 'string') return d
  if (Array.isArray(d)) {
    return d.map((e) => {
      const field = Array.isArray(e.loc) ? e.loc.filter((p) => p !== 'body').join('.') : ''
      return field ? `${field}: ${e.msg}` : e.msg
    }).join('; ')
  }
  return fallback
}

const ballsOf = (overs) => {
  const o = Number(overs) || 0
  return Math.floor(o) * 6 + Math.round((o % 1) * 10)
}

const emptyBall = {
  runs_off_bat: 0, extras_type: 'NONE', extras_runs: 0,
  is_wicket: false, wicket_type: '', dismissed_player_id: '', fielder_id: '',
}

const today = () => todayISO()

export default function Matches() {
  const { hasRole } = useAuth()
  const isStaff = hasRole('OWNER', 'BRANCH_MANAGER', 'COACH')
  const [matches, setMatches] = useState([])
  const [active, setActive] = useState(null)
  const [scorecard, setScorecard] = useState(null)
  const [rosters, setRosters] = useState({})
  const [ball, setBall] = useState(emptyBall)
  const [pick, setPick] = useState({ striker: '', non: '', bowler: '' })
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)

  // schedule form
  const [teams, setTeams] = useState([])
  const [grounds, setGrounds] = useState([])
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ team1_id: '', team2_id: '', match_date: today(), format: 'T20', overs_limit: '', ground_id: '' })
  const [saving, setSaving] = useState(false)
  const [toss, setToss] = useState({ toss_winner_id: '', toss_decision: 'BAT' })

  const loadMatches = async () => {
    try {
      const { data } = await scoringApi.matches({})
      setMatches(asList(data))
    } catch (err) {
      toast.error(errText(err, 'Failed to load matches'))
    }
  }

  useEffect(() => { loadMatches() }, [])

  useEffect(() => {
    if (!isStaff) return
    teamsApi.list({}).then(({ data }) => setTeams(asList(data))).catch((e) => toast.error(errText(e, 'Failed to load teams')))
    bookingsApi.grounds({}).then(({ data }) => setGrounds(asList(data))).catch(() => {})
  }, [isStaff])

  const status = scorecard?.status || active?.status
  const innings = asList(scorecard?.innings)
  const cur = [...innings].reverse().find((i) => !i.is_completed) || null
  const live = LIVE.includes(status) && !!cur

  const nameOf = useMemo(() => {
    const map = {}
    Object.values(rosters).flat().forEach((r) => { map[r.player_id] = r.full_name })
    return (id) => map[id] || `#${id}`
  }, [rosters])

  const teamName = (id) => (id === active?.team1_id ? active.team1_name : id === active?.team2_id ? active.team2_name : `Team ${id}`)
  const batRoster = cur ? rosters[cur.batting_team_id] || [] : []
  const bowlRoster = cur ? rosters[cur.bowling_team_id] || [] : []

  // Prefill pickers from the last recorded ball when they belong to the current innings
  const syncPickers = (sc, rs) => {
    const inn = [...(sc.innings || [])].reverse().find((i) => !i.is_completed)
    if (!inn) { setPick({ striker: '', non: '', bowler: '' }); return }
    const bat = (rs[inn.batting_team_id] || []).map((r) => r.player_id)
    const bowl = (rs[inn.bowling_team_id] || []).map((r) => r.player_id)
    const ok = (id, list) => (list.includes(id) ? String(id) : '')
    setPick({
      striker: ok(sc.current_striker, bat),
      non: ok(sc.current_non_striker, bat),
      bowler: ok(sc.current_bowler, bowl),
    })
  }

  const refresh = async (m) => {
    const [sc, mm] = await Promise.all([scoringApi.scorecard(m.match_id), scoringApi.getMatch(m.match_id)])
    setScorecard(sc.data)
    setActive(mm.data)
    setMatches((list) => list.map((x) => (x.match_id === mm.data.match_id ? { ...x, ...mm.data } : x)))
    return sc.data
  }

  const openMatch = async (m) => {
    setActive(m)
    setScorecard(null)
    setBall(emptyBall)
    setHistory([])
    setToss({ toss_winner_id: '', toss_decision: 'BAT' })
    let rs = {}
    if (isStaff) {
      try {
        const [a, b] = await Promise.all([teamsApi.roster(m.team1_id), teamsApi.roster(m.team2_id)])
        rs = { [m.team1_id]: a.data, [m.team2_id]: b.data }
        setRosters(rs)
      } catch (err) {
        setRosters({})
        toast.error(errText(err, 'Failed to load team rosters'))
      }
    }
    try {
      const { data } = await scoringApi.scorecard(m.match_id)
      setScorecard(data)
      syncPickers(data, rs)
    } catch (err) {
      setScorecard(null)
      toast.error(errText(err, 'Failed to load scorecard'))
    }
  }

  const submitMatch = async (e) => {
    e.preventDefault()
    const t1 = teams.find((t) => t.team_id === Number(form.team1_id))
    if (!form.team1_id || !form.team2_id) return toast.error('Pick both teams')
    if (form.team1_id === form.team2_id) return toast.error('Teams must be different')
    if (!form.match_date) return toast.error('Pick a match date')
    const overs = form.overs_limit === '' ? null : Number(form.overs_limit)
    if (overs !== null && (!Number.isInteger(overs) || overs < 1 || overs > 50)) return toast.error('Overs must be a whole number from 1 to 50')
    setSaving(true)
    try {
      const { data } = await scoringApi.createMatch({
        branch_id: t1.branch_id,
        team1_id: Number(form.team1_id),
        team2_id: Number(form.team2_id),
        match_date: form.match_date,
        format: form.format,
        overs_limit: overs,
        ground_id: form.ground_id ? Number(form.ground_id) : null,
      })
      toast.success('Match scheduled')
      setShowForm(false)
      setForm({ ...form, team1_id: '', team2_id: '', overs_limit: '', ground_id: '' })
      await loadMatches()
      openMatch(data)
    } catch (err) {
      toast.error(errText(err, 'Failed to schedule match'))
    } finally {
      setSaving(false)
    }
  }

  const doToss = async () => {
    if (!toss.toss_winner_id) return toast.error('Select the toss winner')
    setLoading(true)
    try {
      await scoringApi.toss(active.match_id, { toss_winner_id: Number(toss.toss_winner_id), toss_decision: toss.toss_decision })
      toast.success('Toss recorded, innings 1 started')
      await refresh(active)
      setPick({ striker: '', non: '', bowler: '' })
      setHistory([])
    } catch (err) {
      toast.error(errText(err, 'Failed to record toss'))
    } finally {
      setLoading(false)
    }
  }

  const setExtra = (x) => {
    setBall({
      ...ball,
      extras_type: x,
      extras_runs: x === 'NONE' ? 0 : 1,
      runs_off_bat: ['WIDE', 'BYE', 'LEG_BYE'].includes(x) ? 0 : ball.runs_off_bat,
    })
  }

  const recordBall = async () => {
    if (!active || !live) return
    if (!pick.striker || !pick.non || !pick.bowler) return toast.error('Choose striker, non-striker and bowler')
    if (pick.striker === pick.non) return toast.error('Striker and non-striker must be different')
    const payload = {
      bowler_id: Number(pick.bowler),
      striker_id: Number(pick.striker),
      non_striker_id: Number(pick.non),
      runs_off_bat: Number(ball.runs_off_bat),
      extras_type: ball.extras_type,
      extras_runs: ball.extras_type === 'NONE' ? 0 : Number(ball.extras_runs) || 0,
      is_wicket: ball.is_wicket,
    }
    if (ball.is_wicket) {
      if (!ball.wicket_type) return toast.error('Choose how the batter got out')
      const outId = STRIKER_ONLY.includes(ball.wicket_type) ? pick.striker : (ball.dismissed_player_id || pick.striker)
      if (![pick.striker, pick.non].includes(String(outId))) return toast.error('The batter out must be the striker or non-striker')
      payload.wicket_type = ball.wicket_type
      payload.dismissed_player_id = Number(outId)
      if (NEEDS_FIELDER.includes(ball.wicket_type) && ball.fielder_id) payload.fielder_id = Number(ball.fielder_id)
    }
    setLoading(true)
    try {
      const { data } = await scoringApi.delivery(active.match_id, payload)
      toast.success(`${data.innings_score} (${data.overs} ov)`)
      const prevInningsId = cur.innings_id
      const sc = await refresh(active)
      const nowCur = [...(sc.innings || [])].reverse().find((i) => !i.is_completed)
      if (!nowCur || nowCur.innings_id !== prevInningsId) {
        // innings or match ended: reset pickers for the new side
        setPick({ striker: '', non: '', bowler: '' })
        setHistory([])
      } else {
        setHistory([...history, { ...pick }])
        // client-side suggestion only: swap ends on odd runs / end of over, clear dismissed batter
        const ran = payload.runs_off_bat +
          (['BYE', 'LEG_BYE'].includes(payload.extras_type) ? payload.extras_runs
            : ['WIDE', 'NO_BALL'].includes(payload.extras_type) ? Math.max(payload.extras_runs - 1, 0) : 0)
        let s = pick.striker
        let n = pick.non
        let b = pick.bowler
        if (ran % 2 === 1) [s, n] = [n, s]
        const legal = !['WIDE', 'NO_BALL'].includes(payload.extras_type)
        if (legal && Number.isInteger(Number(data.overs)) && Number(data.overs) > 0) { [s, n] = [n, s]; b = '' }
        if (payload.is_wicket) {
          const out = String(payload.dismissed_player_id)
          if (s === out) s = ''
          else if (n === out) n = ''
        }
        setPick({ striker: s, non: n, bowler: b })
      }
      setBall(emptyBall)
      if (['COMPLETED'].includes(sc.status)) toast(sc.result_summary || 'Match completed', { icon: '🏁' })
    } catch (err) {
      toast.error(errText(err, 'Failed to record'))
    } finally {
      setLoading(false)
    }
  }

  const undo = async () => {
    if (!active) return
    setLoading(true)
    try {
      const { data } = await scoringApi.undo(active.match_id, 'Live undo')
      toast.success(data.message)
      const sc = await refresh(active)
      const prev = history[history.length - 1]
      if (prev) {
        setPick(prev)
        setHistory(history.slice(0, -1))
      } else {
        syncPickers(sc, rosters)
      }
      setBall(emptyBall)
    } catch (err) {
      toast.error(errText(err, 'Nothing to undo'))
    } finally {
      setLoading(false)
    }
  }

  const f = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const team1 = teams.find((t) => t.team_id === Number(form.team1_id))
  const team2Options = team1 ? teams.filter((t) => t.branch_id === team1.branch_id && t.team_id !== team1.team_id) : []
  const groundOptions = team1 ? grounds.filter((g) => g.branch_id === team1.branch_id) : []

  const first = innings.find((i) => i.innings_number === 1)
  const target = cur?.innings_number === 2 && first ? first.total_runs + 1 : null
  const ballsLeft = cur && active ? Math.max(active.overs_limit * 6 - ballsOf(cur.total_overs), 0) : 0

  const bat = scorecard?.batting || {}
  const bowl = scorecard?.bowling || {}

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Matches & Live Scoring</h2>
        {isStaff && (
          <Button variant={showForm ? 'outline' : 'primary'} onClick={() => setShowForm(!showForm)}>
            {showForm ? 'Close' : 'Schedule Match'}
          </Button>
        )}
      </div>

      {isStaff && showForm && (
        <Card hover={false} className="mb-6">
          <form onSubmit={submitMatch}>
            <h3 className="mb-3 font-semibold text-white">Schedule Match</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              <Select name="m_team_1" label="Team 1" value={form.team1_id} onChange={(e) => setForm({ ...form, team1_id: e.target.value, team2_id: '', ground_id: '' })}>
                <option value="">Select team</option>
                {teams.map((t) => <option key={t.team_id} value={t.team_id}>{t.name} ({t.branch_name})</option>)}
              </Select>
              <Select name="m_team_2" label="Team 2" value={form.team2_id} onChange={f('team2_id')} disabled={!form.team1_id}>
                <option value="">{form.team1_id ? 'Select team' : 'Pick Team 1 first'}</option>
                {team2Options.map((t) => <option key={t.team_id} value={t.team_id}>{t.name}</option>)}
              </Select>
              <Input name="m_match_date" label="Match date" type="date" min={today()} value={form.match_date} onChange={f('match_date')} />
              <Select name="m_format" label="Format" value={form.format} onChange={f('format')}>
                <option value="T10">T10</option>
                <option value="T20">T20</option>
                <option value="ODI">ODI</option>
              </Select>
              <Input name="m_overs_limit" label={`Overs limit (default ${FORMAT_OVERS[form.format]})`} type="number" min="1" max="50" placeholder={String(FORMAT_OVERS[form.format])} value={form.overs_limit} onChange={f('overs_limit')} />
              <Select name="m_ground_optional" label="Ground (optional)" value={form.ground_id} onChange={f('ground_id')}>
                <option value="">No ground</option>
                {groundOptions.map((g) => <option key={g.ground_id} value={g.ground_id}>{g.name}</option>)}
              </Select>
            </div>
            <div className="mt-4 flex gap-2">
              <Button type="submit" loading={saving}>Schedule</Button>
              <Button variant="outline" onClick={() => setShowForm(false)}>Cancel</Button>
            </div>
          </form>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <h3 className="text-sm font-medium text-slate-400">Match List</h3>
          {matches.length === 0 && <Card className="text-slate-400">No matches yet.{isStaff ? ' Use Schedule Match to create one.' : ''}</Card>}
          {matches.map((m) => (
            <Card key={m.match_id} className={`cursor-pointer ${active?.match_id === m.match_id ? 'ring-1 ring-emerald-500' : ''}`} onClick={() => openMatch(m)}>
              <p className="font-semibold text-white">{m.team1_name} vs {m.team2_name}</p>
              <p className="text-sm text-slate-400">{m.format} · {m.match_date} · {m.status}</p>
              {m.result_summary && <p className="text-sm text-emerald-400">{m.result_summary}</p>}
            </Card>
          ))}
        </div>

        {active && (
          <div className="min-w-0 space-y-4">
            <Card>
              <h3 className="font-semibold text-white">
                {active.team1_name} vs {active.team2_name}
              </h3>
              <p className="text-sm text-slate-400">
                {active.format} · {active.overs_limit} overs · Status: {status}
              </p>
              {active.toss_winner_id && (
                <p className="text-sm text-slate-400">
                  Toss: {teamName(active.toss_winner_id)} chose to {active.toss_decision === 'BAT' ? 'bat' : 'bowl'}
                </p>
              )}
              {innings.map((inn) => (
                <p key={inn.innings_id} className="mt-1 text-sm text-slate-300">
                  Innings {inn.innings_number} ({teamName(inn.batting_team_id)}): {inn.total_runs}/{inn.total_wickets} ({inn.total_overs} ov)
                  {inn.extras ? ` · extras ${inn.extras}` : ''}
                </p>
              ))}
              {live && target && (
                <p className="mt-2 text-sm font-medium text-sky-400">
                  Target {target} · need {Math.max(target - cur.total_runs, 0)} from {ballsLeft} ball{ballsLeft === 1 ? '' : 's'}
                </p>
              )}
              {status === 'COMPLETED' && (
                <p className="mt-2 font-medium text-amber-400">
                  {active.winner_id ? `${teamName(active.winner_id)}: ` : ''}{scorecard?.result_summary || active.result_summary || 'Match completed'}
                </p>
              )}
            </Card>

            {isStaff && status === 'SCHEDULED' && (
              <Card>
                <h3 className="mb-3 font-semibold text-white">Toss</h3>
                <div className="grid gap-2 sm:grid-cols-2">
                  <Select name="m_toss_winner" label="Toss winner" value={toss.toss_winner_id} onChange={(e) => setToss({ ...toss, toss_winner_id: e.target.value })}>
                    <option value="">Select team</option>
                    <option value={active.team1_id}>{active.team1_name}</option>
                    <option value={active.team2_id}>{active.team2_name}</option>
                  </Select>
                  <Select name="m_elected_to" label="Elected to" value={toss.toss_decision} onChange={(e) => setToss({ ...toss, toss_decision: e.target.value })}>
                    <option value="BAT">Bat</option>
                    <option value="BOWL">Bowl</option>
                  </Select>
                </div>
                <div className="mt-4">
                  <Button loading={loading} onClick={doToss}>Record Toss &amp; Start</Button>
                </div>
              </Card>
            )}

            {isStaff && (
              <Card hover={false} className={live ? '' : 'opacity-60'}>
                <h3 className="mb-1 font-semibold text-white">Record Delivery</h3>
                {!live ? (
                  <p className="text-sm text-slate-400">
                    {status === 'COMPLETED' ? 'Match is completed.' : status === 'SCHEDULED' ? 'Record the toss to start scoring.' : 'Match is not live.'}
                  </p>
                ) : (
                  <>
                    <p className="mb-3 text-sm text-slate-400">
                      {teamName(cur.batting_team_id)} batting: {cur.total_runs}/{cur.total_wickets} ({cur.total_overs} ov)
                    </p>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <Select name="m_striker" label="Striker" value={pick.striker} onChange={(e) => setPick({ ...pick, striker: e.target.value })}>
                        <option value="">Select</option>
                        {batRoster.map((r) => <option key={r.player_id} value={r.player_id} disabled={String(r.player_id) === pick.non}>{r.full_name}</option>)}
                      </Select>
                      <Select name="m_non_striker" label="Non-striker" value={pick.non} onChange={(e) => setPick({ ...pick, non: e.target.value })}>
                        <option value="">Select</option>
                        {batRoster.map((r) => <option key={r.player_id} value={r.player_id} disabled={String(r.player_id) === pick.striker}>{r.full_name}</option>)}
                      </Select>
                      <Select name="m_bowler" label="Bowler" value={pick.bowler} onChange={(e) => setPick({ ...pick, bowler: e.target.value })}>
                        <option value="">Select</option>
                        {bowlRoster.map((r) => <option key={r.player_id} value={r.player_id}>{r.full_name}</option>)}
                      </Select>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">Ends and bowler are suggested after each ball; adjust if needed.</p>

                    <p className="mt-3 text-xs text-slate-400">Runs off bat</p>
                    <div className="mt-1 flex flex-wrap gap-2">
                      {RUNS.map((r) => {
                        const blocked = ['WIDE', 'BYE', 'LEG_BYE'].includes(ball.extras_type) && r > 0
                        return (
                          <button
                            key={r}
                            type="button"
                            disabled={blocked}
                            onClick={() => setBall({ ...ball, runs_off_bat: r })}
                            className={`h-10 w-10 rounded-lg font-bold disabled:opacity-30 ${ball.runs_off_bat === r ? 'bg-emerald-500 text-white' : 'bg-slate-800 text-slate-300'}`}
                          >
                            {r}
                          </button>
                        )
                      })}
                    </div>
                    <p className="mt-3 text-xs text-slate-400">Extras</p>
                    <div className="mt-1 flex flex-wrap items-center gap-2">
                      {EXTRAS.map((x) => (
                        <button
                          key={x}
                          type="button"
                          onClick={() => setExtra(x)}
                          className={`rounded-lg px-3 py-1.5 text-xs font-medium ${ball.extras_type === x ? 'bg-amber-500 text-slate-900' : 'bg-slate-800 text-slate-300'}`}
                        >
                          {x}
                        </button>
                      ))}
                      {ball.extras_type !== 'NONE' && (
                        <input
                          type="number" min="1" max="7" aria-label="Extra runs"
                          value={ball.extras_runs}
                          onChange={(e) => setBall({ ...ball, extras_runs: e.target.value })}
                          className="w-16 rounded-lg border border-slate-700 bg-slate-900/60 px-2 py-1.5 text-sm text-slate-100"
                        />
                      )}
                    </div>
                    <label className="mt-3 flex items-center gap-2 text-sm text-slate-300">
                      <input type="checkbox" checked={ball.is_wicket} onChange={(e) => setBall({ ...ball, is_wicket: e.target.checked })} />
                      Wicket
                    </label>
                    {ball.is_wicket && (
                      <div className="mt-2 grid gap-2 sm:grid-cols-3">
                        <Select name="m_how_out" label="How out" value={ball.wicket_type} onChange={(e) => setBall({ ...ball, wicket_type: e.target.value, dismissed_player_id: '' })} required>
                          <option value="">Select how out</option>
                          {WICKETS.map((w) => <option key={w} value={w}>{w.replace('_', ' ')}</option>)}
                        </Select>
                        <Select name="m_batter_out" label="Batter out" value={ball.dismissed_player_id || pick.striker} onChange={(e) => setBall({ ...ball, dismissed_player_id: e.target.value })} disabled={STRIKER_ONLY.includes(ball.wicket_type)}>
                          {(STRIKER_ONLY.includes(ball.wicket_type) ? [pick.striker] : [pick.striker, pick.non]).filter(Boolean).map((id) => <option key={id} value={id}>{nameOf(Number(id))}</option>)}
                        </Select>
                        {NEEDS_FIELDER.includes(ball.wicket_type) && (
                          <Select name="m_fielder" label="Fielder" value={ball.fielder_id} onChange={(e) => setBall({ ...ball, fielder_id: e.target.value })}>
                            <option value="">None</option>
                            {bowlRoster.map((r) => <option key={r.player_id} value={r.player_id}>{r.full_name}</option>)}
                          </Select>
                        )}
                      </div>
                    )}
                    <div className="mt-4 flex gap-2">
                      <Button loading={loading} onClick={recordBall}>Record Ball</Button>
                      <Button variant="outline" disabled={loading} onClick={undo}>Undo Last</Button>
                    </div>
                  </>
                )}
                {!live && status === 'COMPLETED' && (
                  <div className="mt-3">
                    <Button variant="outline" disabled={loading} onClick={undo}>Undo Last</Button>
                  </div>
                )}
              </Card>
            )}

            {innings.length > 0 && Object.keys(rosters).length > 0 && innings.map((inn) => {
              const bats = (rosters[inn.batting_team_id] || []).filter((r) => bat[r.player_id])
              const bowls = (rosters[inn.bowling_team_id] || []).filter((r) => bowl[r.player_id])
              if (!bats.length && !bowls.length) return null
              return (
                <Card key={`sc${inn.innings_id}`} hover={false}>
                  <h4 className="mb-2 text-sm font-semibold text-white">Innings {inn.innings_number} summary</h4>
                  <div className="space-y-0.5 text-sm text-slate-300">
                    {bats.map((r) => (
                      <p key={r.player_id} className="flex justify-between gap-2">
                        <span className="truncate">{r.full_name}</span>
                        <span className="shrink-0">{bat[r.player_id].runs} ({bat[r.player_id].balls}) · {bat[r.player_id].fours || 0}x4 {bat[r.player_id].sixes || 0}x6</span>
                      </p>
                    ))}
                  </div>
                  {bowls.length > 0 && <p className="mt-2 text-xs text-slate-400">Bowling</p>}
                  <div className="space-y-0.5 text-sm text-slate-300">
                    {bowls.map((r) => (
                      <p key={r.player_id} className="flex justify-between gap-2">
                        <span className="truncate">{r.full_name}</span>
                        <span className="shrink-0">{bowl[r.player_id].runs_conceded} runs · {bowl[r.player_id].balls} balls</span>
                      </p>
                    ))}
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
