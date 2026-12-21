import { motion } from 'framer-motion'

export default function Card({ children, className = '', hover = true, ...props }) {
  return (
    <motion.div
      initial={{ opacity: 0.6, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      className={`glass p-5 ${hover ? 'transition hover:shadow-glow' : ''} ${className}`}
      {...props}
    >
      {children}
    </motion.div>
  )
}

export function StatCard({ label, value, sub, icon: Icon, color = 'emerald' }) {
  const colors = {
    emerald: 'from-emerald-500/20 to-emerald-600/5 text-emerald-400',
    amber: 'from-amber-500/20 to-amber-600/5 text-amber-400',
    blue: 'from-blue-500/20 to-blue-600/5 text-blue-400',
    red: 'from-red-500/20 to-red-600/5 text-red-400',
  }
  return (
    <Card className={`bg-gradient-to-br ${colors[color] || colors.emerald}`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">{label}</p>
          <p className="mt-1 text-2xl font-bold text-white">{value}</p>
          {sub && <p className="mt-0.5 text-xs text-slate-400">{sub}</p>}
        </div>
        {Icon && <Icon className="h-8 w-8 opacity-60" />}
      </div>
    </Card>
  )
}
