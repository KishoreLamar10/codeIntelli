import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type Status = 'verifying' | 'success' | 'error'

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const [status, setStatus] = useState<Status>('verifying')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!token) {
      setStatus('error')
      setError('Missing verification token.')
      return
    }
    let cancelled = false
    async function verify() {
      try {
        const res = await fetch(`${API_BASE}/api/auth/verify?token=${encodeURIComponent(token!)}`)
        const data = await res.json()
        if (cancelled) return
        if (!res.ok) {
          setStatus('error')
          setError(typeof data.detail === 'string' ? data.detail : 'Verification failed.')
          return
        }
        setStatus('success')
      } catch {
        if (!cancelled) {
          setStatus('error')
          setError('Could not reach the server.')
        }
      }
    }
    verify()
    return () => {
      cancelled = true
    }
  }, [token])

  return (
    <div className="min-h-screen bg-bg text-slate-100 flex flex-col items-center justify-center p-8">
      <div className="w-full max-w-sm space-y-6 text-center">
        <h1 className="text-2xl font-bold tracking-tight">
          Code<span className="text-indigo">Intelli</span>
        </h1>
        <div className="rounded-lg border border-border bg-surface p-5 space-y-3">
          {status === 'verifying' && <p className="text-sm text-slate-400">Verifying your email…</p>}
          {status === 'success' && (
            <p className="text-sm text-emerald-400">Your email is verified. You can close this tab.</p>
          )}
          {status === 'error' && (
            <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
              {error}
            </p>
          )}
          <Link to="/" className="inline-block text-sm text-indigo hover:underline">
            Back to CodeIntelli
          </Link>
        </div>
      </div>
    </div>
  )
}
