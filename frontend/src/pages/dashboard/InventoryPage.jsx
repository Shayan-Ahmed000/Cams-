import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Input, { Select } from '../../components/ui/Input'
import { financeApi, branchesApi } from '../../utils/api'
import { formatMoney, asList } from '../../utils/format'
import { getPositiveNumberError } from '../../utils/validators'
import { useAuth } from '../../context/AuthContext'

const CATEGORIES = ['BAT', 'BALL', 'GLOVES', 'PADS', 'HELMET', 'KIT', 'APPAREL', 'OTHER']

export default function InventoryPage() {
  const { user, hasRole } = useAuth()
  const canAdd = hasRole('OWNER', 'BRANCH_MANAGER', 'ACCOUNTANT')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [branches, setBranches] = useState([])
  const [show, setShow] = useState(false)
  const [saving, setSaving] = useState(false)
  const blank = {
    name: '', category: 'BAT', sku: '', unit_price: '', stock_quantity: '0', reorder_level: '5',
    branch_id: user?.branch_id ? String(user.branch_id) : '',
  }
  const [form, setForm] = useState(blank)

  const load = () =>
    financeApi.inventory({})
      .then((r) => setItems(Array.isArray(r.data) ? r.data : r.data?.items || []))
      .catch(() => toast.error('Failed to load Inventory'))
      .finally(() => setLoading(false))

  useEffect(() => { load() }, [])

  useEffect(() => {
    if (!canAdd || user?.branch_id) return
    branchesApi.list().then((r) => {
      const list = asList(r.data)
      setBranches(list)
      setForm((f) => (f.branch_id ? f : { ...f, branch_id: list[0] ? String(list[0].branch_id) : '' }))
    }).catch(() => {})
  }, [])

  const submit = async (e) => {
    e.preventDefault()
    const bad = getPositiveNumberError(form.unit_price, 'Unit price')
      || (Number(form.stock_quantity || 0) < 0 || !Number.isInteger(Number(form.stock_quantity || 0)) ? 'Stock must be a whole number, 0 or more' : null)
      || (Number(form.reorder_level || 0) < 0 || !Number.isInteger(Number(form.reorder_level || 0)) ? 'Reorder level must be a whole number, 0 or more' : null)
      || (!/^[A-Za-z0-9 .,&'()/+-]+$/.test(form.name.trim()) || (form.name.match(/[A-Za-z]/g) || []).length < 2 ? 'Item name needs at least 2 letters and no symbols like @ # $ %' : null)
    if (bad) { toast.error(bad); return }
    setSaving(true)
    try {
      await financeApi.createItem({
        branch_id: Number(form.branch_id),
        name: form.name.trim(),
        category: form.category,
        sku: form.sku || undefined,
        unit_price: form.unit_price,
        stock_quantity: Number(form.stock_quantity || 0),
        reorder_level: Number(form.reorder_level || 0),
      })
      toast.success('Item added')
      setShow(false)
      setForm(blank)
      load()
    } catch (err) {
      const d = err.response?.data?.detail
      toast.error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join(', ') : 'Failed to add item')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-white">Inventory</h2>
        {canAdd && <Button className="!px-3 !py-2" onClick={() => setShow(!show)}>{show ? 'Close' : 'Add Item'}</Button>}
      </div>

      {canAdd && show && (
        <Card hover={false} className="mb-6">
          <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
            <Input label="Name" value={form.name} minLength={2} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            <Select label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </Select>
            <Input label="SKU (optional)" value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} />
            <Input label="Unit price (Rs.)" type="number" min="0.01" max="10000000" step="0.01" value={form.unit_price} onChange={(e) => setForm({ ...form, unit_price: e.target.value })} required />
            <Input label="Stock quantity" type="number" min="0" step="1" value={form.stock_quantity} onChange={(e) => setForm({ ...form, stock_quantity: e.target.value })} />
            <Input label="Reorder level" type="number" min="0" step="1" value={form.reorder_level} onChange={(e) => setForm({ ...form, reorder_level: e.target.value })} />
            {!user?.branch_id && (
              <Select label="Branch" value={form.branch_id} onChange={(e) => setForm({ ...form, branch_id: e.target.value })} required>
                <option value="">Select branch</option>
                {branches.map((b) => <option key={b.branch_id} value={b.branch_id}>{b.name}</option>)}
              </Select>
            )}
            <div className="flex items-end justify-end gap-2 sm:col-span-2">
              <Button variant="ghost" onClick={() => setShow(false)}>Cancel</Button>
              <Button type="submit" loading={saving}>Save Item</Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? <p className="text-slate-400">Loading…</p> : items.length === 0 ? (
        <Card className="text-center text-slate-400">No records</Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((i) => {
            const low = i.low_stock || Number(i.stock_quantity) <= Number(i.reorder_level)
            return (
              <Card key={i.item_id}>
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-white">{i.name}</p>
                  {low && <span className="shrink-0 rounded-full bg-red-500/15 px-2 py-0.5 text-xs text-red-400">Low stock</span>}
                </div>
                <p className="text-sm text-slate-400">{i.category} · Stock: {i.stock_quantity} · Reorder at {i.reorder_level}</p>
                <p className={`text-xs ${low ? 'text-red-400' : 'text-emerald-400'}`}>
                  {formatMoney(i.unit_price)} {low ? '· LOW STOCK' : ''}
                </p>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
