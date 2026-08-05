import { useState } from 'react'
import { useAuth } from '../context/AuthContext'

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function GitHubLinkCard({ token }: { token: string }) {
  const { user } = useAuth()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleConnect() {
    setError(null)
    setSubmitting(true)
    try {
      const res = await fetch(`${API_BASE}/api/auth/github/login`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      const data = await res.json()
      if (!res.ok) {
        setError(
          res.status === 501
            ? 'GitHub linking is not configured on this deployment.'
            : (data.detail ?? `HTTP ${res.status}`),
        )
        return
      }
      window.location.href = data.redirect_url
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleUnlink() {
    setError(null)
    setSubmitting(true)
    try {
      const res = await fetch(`${API_BASE}/api/auth/github`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        setError(data.detail ?? `HTTP ${res.status}`)
        return
      }
      window.location.reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="rounded-lg border border-border bg-surface p-5 space-y-3">
      <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">GitHub Account</h2>
      {user?.github_linked ? (
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            <span className="text-sm text-emerald-400">Connected — private repos can be ingested</span>
          </div>
          <button
            type="button"
            onClick={handleUnlink}
            disabled={submitting}
            className="text-xs text-slate-400 hover:text-rose-400 disabled:opacity-40"
          >
            Unlink
          </button>
        </div>
      ) : (
        <>
          <p className="text-sm text-slate-400">
            Connect your GitHub account to ingest your own private repositories, instead of only
            public ones.
          </p>
          <button
            type="button"
            onClick={handleConnect}
            disabled={submitting}
            className="rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-indigo/90"
          >
            {submitting ? 'Please wait…' : 'Connect GitHub'}
          </button>
        </>
      )}
      {error && (
        <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
          {error}
        </p>
      )}
    </div>
  )
}
