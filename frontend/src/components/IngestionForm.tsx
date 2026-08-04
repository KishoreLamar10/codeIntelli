import { useState } from 'react'

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function IngestionForm({
  token,
  onJobStarted,
}: {
  token: string
  onJobStarted: (jobId: string) => void
}) {
  const [url, setUrl] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      const res = await fetch(`${API_BASE}/api/ingest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ github_url: url }),
      })
      const data = await res.json()
      if (!res.ok) {
        setError(typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`)
        return
      }
      onJobStarted(data.job_id)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="flex gap-2">
        <input
          type="text"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://github.com/owner/repo"
          className="flex-1 rounded-md bg-bg border border-border px-3 py-2 text-sm font-mono text-slate-200 placeholder:text-slate-600 focus:outline-none focus:ring-1 focus:ring-indigo"
        />
        <button
          type="submit"
          disabled={submitting || !url}
          className="rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-indigo/90"
        >
          {submitting ? 'Submitting…' : 'Ingest'}
        </button>
      </div>
      {error && (
        <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
          {error}
        </p>
      )}
    </form>
  )
}
