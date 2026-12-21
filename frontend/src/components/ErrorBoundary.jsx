import React from 'react'

/**
 * Catches render errors so one broken page never turns the whole dashboard black.
 * Give it a changing `resetKey` (e.g. the route path) to recover when the user navigates away.
 */
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    // eslint-disable-next-line no-console
    console.error('Page crashed:', error, info?.componentStack)
  }

  componentDidUpdate(prev) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) {
      this.setState({ error: null })
    }
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="mx-auto max-w-lg rounded-2xl border border-red-500/30 bg-red-500/10 p-6 text-center">
        <h2 className="text-lg font-semibold text-red-300">This page hit a problem</h2>
        <p className="mt-2 text-sm text-slate-300">
          Something unexpected happened while showing this page. Your data is safe. Try again, or open another section.
        </p>
        <p className="mt-2 break-words text-xs text-slate-500">{String(this.state.error?.message || this.state.error)}</p>
        <div className="mt-4 flex justify-center gap-3">
          <button
            type="button"
            onClick={() => this.setState({ error: null })}
            className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500"
          >
            Try again
          </button>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="rounded-xl border border-slate-600 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800"
          >
            Reload
          </button>
        </div>
      </div>
    )
  }
}
