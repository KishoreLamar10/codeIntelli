import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function AuthPanel() {
  const { login, register, error } = useAuth()
  const [mode, setMode] = useState<'login' | 'register' | 'forgot'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)
  const [forgotSent, setForgotSent] = useState(false)

  async function handleForgotSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLocalError(null)
    setSubmitting(true)
    try {
      await fetch(`${API_BASE}/api/auth/forgot-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      })
      // Always shown, whether or not the email is registered — the API
      // itself never reveals that, so the UI shouldn't either.
      setForgotSent(true)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLocalError(null)
    setSubmitting(true)
    try {
      if (mode === 'login') {
        await login(email, password)
      } else {
        await register(email, password)
      }
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  const displayedError = localError ?? error

  return (
    <div className="w-full max-w-sm space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight">
          Code<span className="text-indigo">Intelli</span>
        </h1>
        <p className="text-sm text-slate-400">Codebase Intelligence Platform</p>
      </header>

      <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
        <div className="flex gap-2 text-sm">
          <button
            type="button"
            onClick={() => setMode('login')}
            className={`px-3 py-1.5 rounded-md font-medium ${mode === 'login' ? 'bg-indigo text-white' : 'text-slate-400'}`}
          >
            Log in
          </button>
          <button
            type="button"
            onClick={() => setMode('register')}
            className={`px-3 py-1.5 rounded-md font-medium ${mode === 'register' ? 'bg-indigo text-white' : 'text-slate-400'}`}
          >
            Register
          </button>
        </div>

        {mode === 'forgot' ? (
          forgotSent ? (
            <p className="text-sm text-emerald-400">
              If that email is registered, a reset link is on its way.
            </p>
          ) : (
            <form onSubmit={handleForgotSubmit} className="space-y-3">
              <div className="space-y-1">
                <label className="text-xs text-slate-400" htmlFor="forgot-email">
                  Email
                </label>
                <input
                  id="forgot-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-md bg-bg border border-border px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo"
                />
              </div>
              <button
                type="submit"
                disabled={submitting || !email}
                className="w-full rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-indigo/90"
              >
                {submitting ? 'Please wait…' : 'Send reset link'}
              </button>
            </form>
          )
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="space-y-1">
              <label className="text-xs text-slate-400" htmlFor="email">
                Email
              </label>
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-md bg-bg border border-border px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400" htmlFor="password">
                Password
              </label>
              <input
                id="password"
                type="password"
                required
                minLength={mode === 'register' ? 8 : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-md bg-bg border border-border px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo"
              />
            </div>

            <button
              type="submit"
              disabled={submitting || !email || !password}
              className="w-full rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-indigo/90"
            >
              {submitting ? 'Please wait…' : mode === 'login' ? 'Log in' : 'Create account'}
            </button>

            {mode === 'login' && (
              <button
                type="button"
                onClick={() => {
                  setLocalError(null)
                  setForgotSent(false)
                  setMode('forgot')
                }}
                className="w-full text-xs text-slate-400 hover:text-indigo hover:underline"
              >
                Forgot password?
              </button>
            )}

            {displayedError && (
              <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
                {displayedError}
              </p>
            )}
          </form>
        )}
      </div>

      <div className="flex justify-center gap-4">
        <Link to="/terms" className="text-xs text-slate-500 hover:text-indigo hover:underline">
          Terms
        </Link>
        <Link to="/privacy" className="text-xs text-slate-500 hover:text-indigo hover:underline">
          Privacy
        </Link>
      </div>
    </div>
  )
}
