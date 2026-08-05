import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const [newPassword, setNewPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!token) {
      setError('Missing reset token.')
      return
    }
    setError(null)
    setSubmitting(true)
    try {
      const res = await fetch(`${API_BASE}/api/auth/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token, new_password: newPassword }),
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        setError(typeof data.detail === 'string' ? data.detail : 'Reset failed.')
        return
      }
      setDone(true)
    } catch {
      setError('Could not reach the server.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-bg text-slate-100 flex flex-col items-center justify-center p-8">
      <div className="w-full max-w-sm space-y-6">
        <h1 className="text-2xl font-bold tracking-tight text-center">
          Code<span className="text-indigo">Intelli</span>
        </h1>
        <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
          {done ? (
            <>
              <p className="text-sm text-emerald-400">
                Password updated. All existing sessions were signed out for safety.
              </p>
              <Link to="/" className="inline-block text-sm text-indigo hover:underline">
                Back to log in
              </Link>
            </>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-3">
              <div className="space-y-1">
                <label className="text-xs text-slate-400" htmlFor="new-password">
                  New password
                </label>
                <input
                  id="new-password"
                  type="password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-md bg-bg border border-border px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo"
                />
              </div>
              <button
                type="submit"
                disabled={submitting || !newPassword || !token}
                className="w-full rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-indigo/90"
              >
                {submitting ? 'Please wait…' : 'Reset password'}
              </button>
              {error && (
                <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
                  {error}
                </p>
              )}
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
