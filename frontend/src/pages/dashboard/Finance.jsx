import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import toast from 'react-hot-toast'
import { financeApi, playersApi } from '../../utils/api'
import Card, { StatCard } from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { useAuth } from '../../context/AuthContext'
import { Wallet, Clock, X, TrendingUp } from 'lucide-react'
import { formatMoney as money, asList, formatDateTime, todayDate } from '../../utils/format'
import { getPositiveNumberError } from '../../utils/validators'

const isoDate = (d) => {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

// Period presets drive BOTH the totals and the payments table, so the numbers always agree.
function periodRange(key, custom) {
  const today = todayDate()                      // Karachi calendar day, not the browser's
  if (key === 'month') return { from: isoDate(new Date(today.getFullYear(), today.getMonth(), 1)), to: isoDate(today) }
  if (key === '30d') { const f = new Date(today); f.setDate(f.getDate() - 29); return { from: isoDate(f), to: isoDate(today) } }
  if (key === 'all') return { from: '2000-01-01', to: isoDate(today) }
  return { from: custom.from, to: custom.to }
}
const errMsg = (err, fallback = 'Failed') => {
  const d = err.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x) => x.msg).join(', ')
  return fallback
}

function Modal({ title, onClose, children }) {
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onClose}>
      <div className="glass max-h-[90vh] w-full max-w-md overflow-y-auto p-5" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-semibold text-white">{title}</h3>
          <button type="button" aria-label="Close" onClick={onClose} className="text-slate-400 hover:text-white"><X className="h-5 w-5" /></button>
        </div>
        {children}
      </div>
    </div>,
    document.body
  )
}

export default function Finance() {
  const { hasRole } = useAuth()
  const [payments, setPayments] = useState([])
  const [fees, setFees] = useState([])
  const [tab, setTab] = useState('payments')
  const isStaff = hasRole('OWNER', 'BRANCH_MANAGER', 'ACCOUNTANT')
  const canDecide = hasRole('OWNER', 'BRANCH_MANAGER')
  const [refunds, setRefunds] = useState([])
  const [orders, setOrders] = useState([])
  const [recon, setRecon] = useState(null)
  const [players, setPlayers] = useState([])
  const [structures, setStructures] = useState([])
  const [modal, setModal] = useState(null) // 'fee' | 'cash' | 'refund' | 'receipt'
  const [receipt, setReceipt] = useState(null)
  const [refundFor, setRefundFor] = useState(null)
  const [form, setForm] = useState({})
  const [saving, setSaving] = useState(false)
  const [period, setPeriod] = useState('month')
  const [custom, setCustom] = useState({ from: '', to: '' })
  const range = periodRange(period, custom)
  const rangeOk = !!range.from && !!range.to && range.from <= range.to

  const load = async () => {
    if (!rangeOk) return
    try {
      const [p, f] = await Promise.all([
        financeApi.payments({ from_date: range.from, to_date: range.to }),
        financeApi.playerFees({}),
      ])
      setPayments(asList(p.data))
      setFees(asList(f.data))
    } catch {
      toast.error('Failed to load finance data')
    }
    if (isStaff) {
      financeApi.refunds({}).then((r) => setRefunds(asList(r.data))).catch(() => {})
      financeApi.orders({}).then((r) => setOrders(asList(r.data))).catch(() => {})
      financeApi.reconciliation({ from_date: range.from, to_date: range.to }).then((r) => setRecon(r.data || null)).catch(() => setRecon(null))
    }
  }

  const openForm = async (kind, init = {}) => {
    setForm(init)
    setModal(kind)
    if (kind === 'fee' || kind === 'cash') {
      try {
        if (players.length === 0) {
          const { data } = await playersApi.list({ page_size: 100 })
          setPlayers(asList(data))
        }
        if (kind === 'fee' && structures.length === 0) {
          const { data } = await financeApi.feeStructures({})
          setStructures(asList(data))
        }
      } catch {
        toast.error('Failed to load form options')
      }
    }
  }
  const closeModal = () => { setModal(null); setReceipt(null); setRefundFor(null) }

  const submit = async (e, fn, okMsg) => {
    e.preventDefault()
    setSaving(true)
    try {
      await fn()
      toast.success(okMsg)
      closeModal()
      load()
    } catch (err) {
      toast.error(errMsg(err))
    } finally {
      setSaving(false)
    }
  }

  const guard = (e, err) => {
    if (err) { e.preventDefault(); toast.error(err); return true }
    return false
  }

  const submitFee = (e) => submit(e, () => financeApi.assignFee({
    player_id: Number(form.player_id), fee_structure_id: Number(form.fee_structure_id), due_date: form.due_date,
  }), 'Fee assigned')

  const submitCash = (e) => {
    if (guard(e, getPositiveNumberError(form.amount, 'Amount'))) return
    return submit(e, () => financeApi.cashPayment({
    player_id: Number(form.player_id),
    player_fee_id: form.player_fee_id ? Number(form.player_fee_id) : undefined,
    amount: form.amount,
  }), 'Cash payment recorded — pending confirmation')
  }

  const submitRefund = (e) => {
    const err = getPositiveNumberError(form.amount, 'Refund amount')
      || (Number(form.amount) > Number(refundFor?.amount || 0) ? 'Refund cannot be more than the payment.' : null)
    if (guard(e, err)) return
    return submit(e, () => financeApi.requestRefund({
      payment_id: refundFor.payment_id, amount: form.amount, reason: (form.reason || '').trim(),
    }), 'Refund requested')
  }

  const refundAction = async (id, action) => {
    try {
      await financeApi.refundAction(id, { action })
      toast.success(action === 'APPROVE' ? 'Refund approved' : 'Refund rejected')
      load()
    } catch (err) {
      toast.error(errMsg(err))
    }
  }

  const collectCod = async (id) => {
    try {
      await financeApi.collectCod(id, {})
      toast.success('COD collected — order delivered')
      load()
    } catch (err) {
      toast.error(errMsg(err))
    }
  }

  useEffect(() => { load() }, [period, custom.from, custom.to])

  const confirmCash = async (id) => {
    try {
      await financeApi.confirmCash(id, {})
      toast.success('Cash confirmed — receipt available')
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed')
    }
  }

  const viewReceipt = async (id) => {
    try {
      const { data } = await financeApi.receipt(id)
      setReceipt(data)
      setModal('receipt')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No receipt')
    }
  }

  const pendingCash = payments.filter((p) => p.payment_method === 'CASH' && p.payment_status === 'PENDING')
  const paidTotal = payments.filter((p) => p.payment_status === 'PAID').reduce((s, p) => s + Number(p.amount || 0), 0)

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Finance</h2>
        {isStaff && (
          <div className="flex flex-wrap gap-2">
            <Button className="!px-3 !py-2" onClick={() => openForm('fee')}>Assign Fee</Button>
            <Button variant="outline" className="!px-3 !py-2" onClick={() => openForm('cash')}>Record Cash Payment</Button>
          </div>
        )}
      </div>
      <div className="mb-4 flex flex-wrap items-end gap-2">
        {[['month', 'This month'], ['30d', 'Last 30 days'], ['all', 'All time'], ['custom', 'Custom']].map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setPeriod(k)}
            className={`rounded-xl px-3 py-1.5 text-sm font-medium ${period === k ? 'bg-emerald-500/15 text-emerald-400' : 'text-slate-400 hover:text-white'}`}
          >
            {label}
          </button>
        ))}
        {period === 'custom' && (
          <>
            <Input label="From" type="date" max={custom.to || undefined} value={custom.from} onChange={(e) => setCustom({ ...custom, from: e.target.value })} />
            <Input label="To" type="date" min={custom.from || undefined} value={custom.to} onChange={(e) => setCustom({ ...custom, to: e.target.value })} />
          </>
        )}
        {!rangeOk && <p className="text-xs text-amber-400">Choose a valid From and To date.</p>}
      </div>
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard
          label={isStaff && recon ? 'Collected (gross)' : 'Total paid'}
          value={money(isStaff && recon ? recon.gross_collected : paidTotal)}
          sub={`${range.from === '2000-01-01' ? 'All time' : `${range.from} to ${range.to}`}`}
          icon={Wallet}
          color="emerald"
        />
        {isStaff && recon && (
          <StatCard label="Net after refunds" value={money(recon.net_collected)} sub={`Refunds ${money(recon.total_refunds)}`} icon={TrendingUp} color="blue" />
        )}
        <StatCard label="Pending Cash" value={isStaff && recon ? recon.pending_cash_count : pendingCash.length} sub={isStaff && recon ? `${money(recon.pending_cash_amount)} awaiting confirmation` : 'Awaiting confirmation'} icon={Clock} color="amber" />
      </div>

      {isStaff && recon && (
        <Card hover={false} className="mb-6">
          <p className="mb-3 text-xs font-medium uppercase tracking-wide text-slate-400">
            Reconciliation · {recon.from_date} to {recon.to_date}
          </p>
          <p className="mb-3 text-sm text-slate-300">
            Cash + Easypaisa + JazzCash + COD = <span className="font-semibold text-white">{money(recon.gross_collected)}</span>
            {' '}− Refunds <span className="font-semibold text-red-400">{money(recon.total_refunds)}</span>
            {' '}= Net <span className="font-semibold text-emerald-400">{money(recon.net_collected)}</span>
          </p>
          <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3 lg:grid-cols-7">
            {[
              ['Cash', recon.total_cash_confirmed],
              ['Easypaisa', recon.total_easypaisa],
              ['JazzCash', recon.total_jazzcash],
              ['COD', recon.total_cod_collected],
              ['Gross', recon.gross_collected],
              ['Refunds', recon.total_refunds],
              ['Net', recon.net_collected],
            ].map(([k, v]) => (
              <div key={k}>
                <p className="text-xs text-slate-500">{k}</p>
                <p className={`font-semibold ${k === 'Net' ? 'text-emerald-400' : k === 'Refunds' ? 'text-red-400' : 'text-white'}`}>{money(v)}</p>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-slate-400">
            Pending cash: {recon.pending_cash_count} ({money(recon.pending_cash_amount)})
          </p>
        </Card>
      )}

      <div className="mb-4 flex flex-wrap gap-2">
        {['payments', 'fees', ...(isStaff ? ['refunds', 'orders'] : [])].map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`rounded-xl px-4 py-2 text-sm font-medium capitalize ${tab === t ? 'bg-emerald-500/15 text-emerald-400' : 'text-slate-400 hover:text-white'}`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'payments' && (
        <div className="w-0 min-w-full overflow-x-auto rounded-xl border border-white/5">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 text-slate-400">
              <tr>
                <th className="px-4 py-3">Player</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">For</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Ref</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {payments.map((p) => (
                <tr key={p.payment_id} className="border-t border-white/5">
                  <td className="px-4 py-3 text-white">{p.player_name}</td>
                  <td className="px-4 py-3 text-slate-300">{money(p.amount)}</td>
                  <td className="px-4 py-3 text-slate-400">{p.linked_to || '—'}</td>
                  <td className="px-4 py-3 text-slate-400">{p.payment_method}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs ${
                      p.payment_status === 'PAID' ? 'bg-emerald-500/15 text-emerald-400' :
                      p.payment_status === 'PENDING' ? 'bg-amber-500/15 text-amber-400' :
                      'bg-slate-500/15 text-slate-400'
                    }`}>{p.payment_status}</span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">{p.transaction_ref}</td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1">
                      {p.payment_method === 'CASH' && p.payment_status === 'PENDING' && hasRole('OWNER', 'BRANCH_MANAGER', 'ACCOUNTANT') && (
                        <Button className="!px-2 !py-1 text-xs" onClick={() => confirmCash(p.payment_id)}>Confirm</Button>
                      )}
                      {p.payment_status === 'PAID' && (
                        <Button variant="outline" className="!px-2 !py-1 text-xs" onClick={() => viewReceipt(p.payment_id)}>Receipt</Button>
                      )}
                      {p.payment_status === 'PAID' && isStaff && (
                        <Button variant="outline" className="!px-2 !py-1 text-xs" onClick={() => { setRefundFor(p); openForm('refund', { amount: String(p.amount), reason: '' }) }}>Refund</Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {payments.length === 0 && <p className="p-4 text-center text-slate-400">No payments in this period</p>}
        </div>
      )}

      {tab === 'fees' && (
        <div className="w-0 min-w-full overflow-x-auto rounded-xl border border-white/5">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 text-slate-400">
              <tr>
                <th className="px-4 py-3">Player</th>
                <th className="px-4 py-3">Fee</th>
                <th className="px-4 py-3">Due</th>
                <th className="px-4 py-3">Paid</th>
                <th className="px-4 py-3">Balance</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {fees.map((f) => (
                <tr key={f.player_fee_id} className="border-t border-white/5">
                  <td className="px-4 py-3 text-white">{f.player_name}</td>
                  <td className="px-4 py-3 text-slate-300">{f.fee_name}</td>
                  <td className="px-4 py-3 text-slate-400">{money(f.amount_due)}</td>
                  <td className="px-4 py-3 text-slate-400">{money(f.amount_paid)}</td>
                  <td className="px-4 py-3 text-slate-300">{money(f.balance)}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs ${
                      f.status === 'PAID' ? 'bg-emerald-500/15 text-emerald-400' :
                      f.status === 'OVERDUE' ? 'bg-red-500/15 text-red-400' :
                      'bg-amber-500/15 text-amber-400'
                    }`}>{f.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'refunds' && isStaff && (
        <div className="w-0 min-w-full overflow-x-auto rounded-xl border border-white/5">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 text-slate-400">
              <tr>
                <th className="px-4 py-3">Player</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Requested by</th>
                <th className="px-4 py-3">Status</th>
                {canDecide && <th className="px-4 py-3">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {refunds.map((r) => (
                <tr key={r.refund_id} className="border-t border-white/5">
                  <td className="px-4 py-3 text-white">{r.player_name}</td>
                  <td className="px-4 py-3 text-slate-300">{money(r.amount)}</td>
                  <td className="px-4 py-3 text-slate-400">{r.reason}</td>
                  <td className="px-4 py-3 text-slate-400">{r.requester_name}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs ${
                      r.status === 'PROCESSED' ? 'bg-emerald-500/15 text-emerald-400' :
                      r.status === 'REQUESTED' ? 'bg-amber-500/15 text-amber-400' :
                      'bg-red-500/15 text-red-400'
                    }`}>{r.status}</span>
                  </td>
                  {canDecide && (
                    <td className="px-4 py-3">
                      {r.status === 'REQUESTED' && (
                        <div className="flex gap-1">
                          <Button className="!px-2 !py-1 text-xs" onClick={() => refundAction(r.refund_id, 'APPROVE')}>Approve</Button>
                          <Button variant="danger" className="!px-2 !py-1 text-xs" onClick={() => refundAction(r.refund_id, 'REJECT')}>Reject</Button>
                        </div>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          {refunds.length === 0 && <p className="p-4 text-center text-slate-400">No refunds</p>}
        </div>
      )}

      {tab === 'orders' && isStaff && (
        <div className="w-0 min-w-full overflow-x-auto rounded-xl border border-white/5">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 text-slate-400">
              <tr>
                <th className="px-4 py-3">Order</th>
                <th className="px-4 py-3">Player</th>
                <th className="px-4 py-3">Items</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.order_id} className="border-t border-white/5">
                  <td className="px-4 py-3 text-slate-300">#{o.order_id}</td>
                  <td className="px-4 py-3 text-white">{o.player_name}</td>
                  <td className="px-4 py-3 text-slate-400">{(o.items || []).map((i) => `${i.name} x${i.quantity}`).join(', ')}</td>
                  <td className="px-4 py-3 text-slate-300">{money(o.total_amount)}</td>
                  <td className="px-4 py-3 text-slate-400">{o.payment_method}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-0.5 text-xs ${
                      o.payment_status === 'PAID' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-amber-500/15 text-amber-400'
                    }`}>{o.order_status} · {o.payment_status}</span>
                  </td>
                  <td className="px-4 py-3">
                    {o.payment_method === 'COD' && o.payment_status === 'PENDING' && !['DELIVERED', 'CANCELLED'].includes(o.order_status) && (
                      <Button className="!px-2 !py-1 text-xs" onClick={() => collectCod(o.order_id)}>Collect COD</Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {orders.length === 0 && <p className="p-4 text-center text-slate-400">No orders</p>}
        </div>
      )}

      {modal === 'receipt' && receipt && (
        <Modal title="Receipt" onClose={closeModal}>
          <div className="space-y-3 text-sm">
            <div className="text-center">
              <p className="font-semibold text-white">{receipt.academy_name}</p>
              {receipt.branch_name && <p className="text-xs text-slate-400">{receipt.branch_name}</p>}
              <p className="mt-1 font-mono text-xs text-emerald-400 break-all">{receipt.receipt_number}</p>
            </div>
            <dl className="divide-y divide-white/5 rounded-xl border border-white/5">
              {[
                ['Player', receipt.player_name],
                ['For', receipt.fee_description || 'General payment'],
                ['Method', receipt.payment_method],
                ['Status', receipt.payment_status],
                ['Paid at', formatDateTime(receipt.paid_at)],
                ['Confirmed by', receipt.confirmed_by_name || '—'],
                ['Reference', receipt.transaction_ref],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 px-3 py-2">
                  <dt className="text-slate-400">{k}</dt>
                  <dd className="break-all text-right text-slate-200">{v}</dd>
                </div>
              ))}
            </dl>
            <div className="flex items-center justify-between rounded-xl bg-emerald-500/10 px-3 py-3">
              <span className="text-slate-300">Amount</span>
              <span className="text-lg font-bold text-emerald-400">{money(receipt.amount)}</span>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => window.print()}>Print</Button>
              <Button onClick={closeModal}>Close</Button>
            </div>
          </div>
        </Modal>
      )}

      {modal === 'fee' && (
        <Modal title="Assign Fee" onClose={closeModal}>
          <form onSubmit={submitFee} className="space-y-3">
            <Select label="Player" value={form.player_id || ''} onChange={(e) => setForm({ ...form, player_id: e.target.value, fee_structure_id: '' })} required>
              <option value="">Select player</option>
              {players.map((p) => <option key={p.player_id} value={p.player_id}>{p.full_name}</option>)}
            </Select>
            <Select label="Fee structure" value={form.fee_structure_id || ''} onChange={(e) => setForm({ ...form, fee_structure_id: e.target.value })} required>
              <option value="">Select fee</option>
              {structures
                .filter((fs) => {
                  const pl = players.find((p) => String(p.player_id) === String(form.player_id))
                  return !pl || !pl.branch_id || fs.branch_id === pl.branch_id
                })
                .map((fs) => <option key={fs.fee_structure_id} value={fs.fee_structure_id}>{fs.name} — {money(fs.amount)}</option>)}
            </Select>
            <Input label="Due date" type="date" value={form.due_date || ''} onChange={(e) => setForm({ ...form, due_date: e.target.value })} required />
            <div className="flex justify-end gap-2 pt-1">
              <Button variant="ghost" onClick={closeModal}>Cancel</Button>
              <Button type="submit" loading={saving}>Assign</Button>
            </div>
          </form>
        </Modal>
      )}

      {modal === 'cash' && (
        <Modal title="Record Cash Payment" onClose={closeModal}>
          <form onSubmit={submitCash} className="space-y-3">
            <Select label="Player" value={form.player_id || ''} onChange={(e) => setForm({ ...form, player_id: e.target.value, player_fee_id: '', amount: '' })} required>
              <option value="">Select player</option>
              {players.map((p) => <option key={p.player_id} value={p.player_id}>{p.full_name}</option>)}
            </Select>
            <Select
              label="Fee"
              value={form.player_fee_id || ''}
              onChange={(e) => {
                const f = fees.find((x) => String(x.player_fee_id) === e.target.value)
                setForm({ ...form, player_fee_id: e.target.value, amount: f ? String(f.balance) : form.amount })
              }}
            >
              <option value="">No specific fee</option>
              {fees
                .filter((f) => String(f.player_id) === String(form.player_id) && !['PAID', 'WAIVED'].includes(f.status))
                .map((f) => <option key={f.player_fee_id} value={f.player_fee_id}>{f.fee_name} — balance {money(f.balance)}</option>)}
            </Select>
            <Input label="Amount (Rs.)" type="number" min="1" step="0.01" value={form.amount || ''} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
            <p className="text-xs text-slate-500">Stays pending until cash is confirmed.</p>
            <div className="flex justify-end gap-2 pt-1">
              <Button variant="ghost" onClick={closeModal}>Cancel</Button>
              <Button type="submit" loading={saving}>Record</Button>
            </div>
          </form>
        </Modal>
      )}

      {modal === 'refund' && refundFor && (
        <Modal title="Request Refund" onClose={closeModal}>
          <form onSubmit={submitRefund} className="space-y-3">
            <p className="text-sm text-slate-400">{refundFor.player_name} · {money(refundFor.amount)} · <span className="font-mono text-xs">{refundFor.transaction_ref}</span></p>
            <Input label="Amount (Rs.)" type="number" min="1" step="0.01" max={refundFor.amount} value={form.amount || ''} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
            <Input label="Reason" minLength={5} maxLength={500} value={form.reason || ''} onChange={(e) => setForm({ ...form, reason: e.target.value })} required />
            <div className="flex justify-end gap-2 pt-1">
              <Button variant="ghost" onClick={closeModal}>Cancel</Button>
              <Button type="submit" loading={saving}>Request</Button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
