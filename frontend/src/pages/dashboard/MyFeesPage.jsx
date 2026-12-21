import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { financeApi } from '../../utils/api'
import { useAuth } from '../../context/AuthContext'
import { X } from 'lucide-react'
import { formatDateTime } from '../../utils/format'

const money = (v) => `Rs. ${Number(v || 0).toLocaleString()}`
const errMsg = (err, fb = 'Failed') => {
  const d = err.response?.data?.detail
  return typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join(', ') : fb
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

export default function MyFeesPage() {
  const { hasRole } = useAuth()
  const canPay = hasRole('PLAYER', 'PARENT')
  const [fees, setFees] = useState([])
  const [payments, setPayments] = useState([])
  const [payFee, setPayFee] = useState(null)
  const [form, setForm] = useState({ method: 'EASYPAISA', mobile: '', amount: '' })
  const [checkout, setCheckout] = useState(null)
  const [receipt, setReceipt] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = () => {
    financeApi.playerFees({}).then((r) => setFees(r.data)).catch(() => {})
    financeApi.payments({}).then((r) => setPayments(r.data)).catch(() => {})
  }
  useEffect(() => { load() }, [])

  const openPay = (f) => {
    setPayFee(f)
    setCheckout(null)
    setForm({ method: 'EASYPAISA', mobile: '', amount: String(f.balance) })
  }
  const closePay = () => { setPayFee(null); setCheckout(null) }

  const initiate = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const { data } = await financeApi.onlinePayment({
        player_id: payFee.player_id,
        player_fee_id: payFee.player_fee_id,
        amount: form.amount,
        payment_method: form.method,
        customer_mobile: form.mobile,
      })
      setCheckout(data)
      load()
    } catch (err) {
      toast.error(errMsg(err))
    } finally {
      setBusy(false)
    }
  }

  const simulate = async () => {
    setBusy(true)
    try {
      const c = checkout.checkout
      await financeApi.simulateSandbox({ transaction_ref: c.transaction_ref, status: 'SUCCESS' })
      toast.success('Payment successful (sandbox)')
      closePay()
      load()
    } catch (err) {
      toast.error(errMsg(err))
    } finally {
      setBusy(false)
    }
  }

  const viewReceipt = async (id) => {
    try {
      const { data } = await financeApi.receipt(id)
      setReceipt(data)
    } catch (err) {
      toast.error(errMsg(err, 'No receipt'))
    }
  }

  return (
    <div>
      <h2 className="mb-6 text-xl font-bold text-white">Fees</h2>
      {fees.length === 0 ? <Card className="text-slate-400">No fees</Card> : fees.map((f) => (
        <Card key={f.player_fee_id} className="mb-2" hover={false}>
          <div className="flex justify-between gap-3">
            <div>
              <p className="text-white">{f.fee_name || f.player_name}</p>
              <p className="text-sm text-slate-400">Due {f.due_date}</p>
              {Number(f.amount_paid) > 0 && <p className="text-xs text-slate-500">Paid {money(f.amount_paid)}</p>}
            </div>
            <div className="text-right">
              <p className="font-bold text-white">{money(f.amount_due)}</p>
              <p className={`text-xs ${f.status === 'PAID' ? 'text-emerald-400' : f.status === 'OVERDUE' ? 'text-red-400' : 'text-amber-400'}`}>{f.status}</p>
              {canPay && ['PENDING', 'PARTIAL', 'OVERDUE'].includes(f.status) && Number(f.balance) > 0 && (
                <Button className="mt-2 !px-3 !py-1 text-xs" onClick={() => openPay(f)}>Pay Online</Button>
              )}
            </div>
          </div>
        </Card>
      ))}

      <h3 className="mb-3 mt-8 text-lg font-semibold text-white">Payment History</h3>
      {payments.length === 0 ? <Card className="text-slate-400">No payments</Card> : payments.map((p) => (
        <Card key={p.payment_id} className="mb-2" hover={false}>
          <div className="flex justify-between gap-3">
            <div className="min-w-0">
              <p className="text-white">{money(p.amount)} · {p.payment_method}</p>
              <p className="break-all font-mono text-xs text-slate-500">{p.transaction_ref}</p>
            </div>
            <div className="shrink-0 text-right">
              <p className={`text-xs ${p.payment_status === 'PAID' ? 'text-emerald-400' : p.payment_status === 'PENDING' ? 'text-amber-400' : 'text-slate-400'}`}>{p.payment_status}</p>
              {p.payment_status === 'PAID' && (
                <Button variant="outline" className="mt-2 !px-2 !py-1 text-xs" onClick={() => viewReceipt(p.payment_id)}>Receipt</Button>
              )}
            </div>
          </div>
        </Card>
      ))}

      {payFee && (
        <Modal title="Pay Online" onClose={closePay}>
          {!checkout ? (
            <form onSubmit={initiate} className="space-y-3">
              <p className="text-sm text-slate-400">{payFee.fee_name} · balance {money(payFee.balance)}</p>
              <Select label="Provider" value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })}>
                <option value="EASYPAISA">Easypaisa</option>
                <option value="JAZZCASH">JazzCash</option>
              </Select>
              <Input label="Mobile number" inputMode="tel" minLength={11} maxLength={15} placeholder="03001234567" value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })} required />
              <Input label="Amount (Rs.)" type="number" min="1" step="0.01" max={payFee.balance} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
              <div className="flex justify-end gap-2 pt-1">
                <Button variant="ghost" onClick={closePay}>Cancel</Button>
                <Button type="submit" loading={busy}>Continue</Button>
              </div>
            </form>
          ) : (
            <div className="space-y-3 text-sm">
              <p className="rounded-xl bg-amber-500/10 px-3 py-2 text-xs text-amber-400">Sandbox mode: no real money moves.</p>
              <div>
                <p className="text-slate-400">Transaction ref</p>
                <p className="break-all font-mono text-white">{checkout.checkout.transaction_ref}</p>
              </div>
              <p className="text-slate-300">{money(checkout.checkout.amount)} via {checkout.checkout.payment_method}</p>
              <div className="flex justify-end gap-2 pt-1">
                <Button variant="ghost" onClick={closePay}>Later</Button>
                <Button loading={busy} onClick={simulate}>Simulate success</Button>
              </div>
            </div>
          )}
        </Modal>
      )}

      {receipt && (
        <Modal title="Receipt" onClose={() => setReceipt(null)}>
          <div className="space-y-3 text-sm">
            <div className="text-center">
              <p className="font-semibold text-white">{receipt.academy_name}</p>
              {receipt.branch_name && <p className="text-xs text-slate-400">{receipt.branch_name}</p>}
              <p className="mt-1 break-all font-mono text-xs text-emerald-400">{receipt.receipt_number}</p>
            </div>
            <dl className="divide-y divide-white/5 rounded-xl border border-white/5">
              {[
                ['Player', receipt.player_name],
                ['For', receipt.fee_description || 'General payment'],
                ['Method', receipt.payment_method],
                ['Paid at', formatDateTime(receipt.paid_at)],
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
              <Button onClick={() => setReceipt(null)}>Close</Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}
