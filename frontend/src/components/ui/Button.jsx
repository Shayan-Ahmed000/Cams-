import { motion } from 'framer-motion'

const variants = {
  primary: 'bg-gradient-to-r from-emerald-500 to-emerald-600 text-white shadow-glow hover:from-emerald-400 hover:to-emerald-500',
  gold: 'bg-gradient-to-r from-amber-400 to-amber-500 text-slate-900 shadow-glow-gold',
  outline: 'border border-slate-600 text-slate-200 hover:border-emerald-500 hover:text-emerald-400',
  danger: 'bg-red-600 hover:bg-red-500 text-white',
  ghost: 'text-slate-300 hover:bg-slate-800',
}

export default function Button({
  children,
  variant = 'primary',
  loading = false,
  disabled = false,
  className = '',
  type = 'button',
  onClick,
  ...rest
}) {
  return (
    <motion.button
      type={type}
      whileHover={{ scale: disabled || loading ? 1 : 1.02 }}
      whileTap={{ scale: disabled || loading ? 1 : 0.98 }}
      disabled={disabled || loading}
      onClick={onClick}
      className={`btn-shine inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition disabled:opacity-50 disabled:cursor-not-allowed ${variants[variant] || variants.primary} ${className}`}
      {...rest}
    >
      {loading && (
        <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
        </svg>
      )}
      {children}
    </motion.button>
  )
}
