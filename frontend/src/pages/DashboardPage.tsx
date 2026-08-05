import { useEffect, useState } from 'react'
import { GitHubLinkCard } from '../components/GitHubLinkCard'
import { IngestionForm } from '../components/IngestionForm'
import { IngestionProgress } from '../components/IngestionProgress'
import { useAuth } from '../context/AuthContext'

interface HealthResponse {
  status: string
  postgres: boolean
  neo4j: boolean
  redis: boolean
}

type HealthState =
  | { phase: 'checking' }
  | { phase: 'healthy'; data: HealthResponse }
  | { phase: 'error'; message: string }

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

function ServiceBadge({ name, healthy }: { name: string; healthy: boolean }) {
  return (
    <div className="flex items-center gap-2 px-3 py-2 rounded-md bg-surface border border-border">
      <span
        className={`h-2 w-2 rounded-full flex-shrink-0 ${healthy ? 'bg-emerald-400' : 'bg-rose-500'}`}
        aria-hidden="true"
      />
      <span className="text-sm font-mono text-slate-300">{name}</span>
      <span className={`ml-auto text-xs font-medium ${healthy ? 'text-emerald-400' : 'text-rose-400'}`}>
        {healthy ? 'up' : 'down'}
      </span>
    </div>
  )
}

export function DashboardPage() {
  const { token } = useAuth()
  const [health, setHealth] = useState<HealthState>({ phase: 'checking' })
  const [jobId, setJobId] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function probe() {
      try {
        const res = await fetch(`${API_BASE}/health`)
        if (!res.ok) {
          const text = await res.text()
          if (!cancelled) setHealth({ phase: 'error', message: `HTTP ${res.status}: ${text}` })
          return
        }
        const data: HealthResponse = await res.json()
        if (!cancelled) setHealth({ phase: 'healthy', data })
      } catch (err) {
        if (!cancelled) {
          setHealth({ phase: 'error', message: err instanceof Error ? err.message : String(err) })
        }
      }
    }

    probe()
    return () => {
      cancelled = true
    }
  }, [])

  if (!token) return null

  return (
    <div className="max-w-lg space-y-6">
      <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">Backend Health</h2>

        {health.phase === 'checking' && (
          <div className="flex items-center gap-3 text-slate-400">
            <div className="h-4 w-4 rounded-full border-2 border-cyan border-t-transparent animate-spin" />
            <span className="text-sm">Checking services&hellip;</span>
          </div>
        )}

        {health.phase === 'healthy' && (
          <div className="space-y-2">
            <div className="flex items-center gap-2 mb-3">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              <span className="text-sm font-medium text-emerald-400">All services healthy</span>
            </div>
            <ServiceBadge name="postgres" healthy={health.data.postgres} />
            <ServiceBadge name="neo4j" healthy={health.data.neo4j} />
            <ServiceBadge name="redis" healthy={health.data.redis} />
          </div>
        )}

        {health.phase === 'error' && (
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-rose-500" />
              <span className="text-sm font-medium text-rose-400">Backend unreachable</span>
            </div>
            <p className="text-xs font-mono text-slate-500 bg-bg rounded p-2 break-all">{health.message}</p>
          </div>
        )}
      </div>

      <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">Ingest a Repository</h2>
        <IngestionForm token={token} onJobStarted={setJobId} />
        <IngestionProgress jobId={jobId} token={token} />
      </div>

      <GitHubLinkCard token={token} />

      <p className="text-xs text-slate-600">
        API: <span className="font-mono">{API_BASE}/health</span>
      </p>
    </div>
  )
}
