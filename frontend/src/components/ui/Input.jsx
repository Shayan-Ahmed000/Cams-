import { useId } from 'react'

export default function Input({
  label,
  error,
  className = '',
  id,
  ...props
}) {
  const autoId = useId()
  const inputId = id || props.name || autoId   // always associate the label with its control
  return (
    <div className={`space-y-1.5 ${className}`}>
      {label && (
        <label htmlFor={inputId} className="block text-sm font-medium text-slate-300">
          {label}
        </label>
      )}
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        className={`w-full rounded-xl border bg-slate-900/60 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 outline-none transition focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 ${
          error ? 'border-red-500' : 'border-slate-700'
        }`}
        {...props}
      />
      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  )
}

export function Select({ label, error, children, className = '', id, ...props }) {
  const autoId = useId()
  const inputId = id || props.name || autoId   // always associate the label with its control
  return (
    <div className={`space-y-1.5 ${className}`}>
      {label && (
        <label htmlFor={inputId} className="block text-sm font-medium text-slate-300">
          {label}
        </label>
      )}
      <select
        id={inputId}
        aria-invalid={error ? true : undefined}
        className={`w-full rounded-xl border bg-slate-900/60 px-3.5 py-2.5 text-sm text-slate-100 outline-none transition focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500 ${
          error ? 'border-red-500' : 'border-slate-700'
        }`}
        {...props}
      >
        {children}
      </select>
      {error && <p className="text-xs text-red-400">{error}</p>}
    </div>
  )
}
