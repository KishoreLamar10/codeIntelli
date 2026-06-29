import { useEffect, useState } from 'react'

interface ServiceHealth {
  postgres: boolean
  neo4j: boolean
  redis: boolean
}

interface HealthResponse {
  status: string
  services: ServiceHealth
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

export default function App() {
  const [health, setHealth] = useState<HealthState>({ phase: 'checking' })

  useEffect(() => {
    let cancelled = false

    async function probe() {
      try {
        const res = await fetch(`${API_BASE}/health`)
        if (!res.ok) {
          const text = await res.text()
          if (!cancelled) {
            setHealth({ phase: 'error', message: `HTTP ${res.status}: ${text}` })
          }
          return
        }
        const data: HealthResponse = await res.json()
        if (!cancelled) {
          setHealth({ phase: 'healthy', data })
        }
      } catch (err) {
        if (!cancelled) {
          setHealth({
            phase: 'error',
            message: err instanceof Error ? err.message : String(err),
          })
        }
      }
    }

    probe()
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="min-h-screen bg-bg text-slate-100 flex flex-col items-center justify-center p-8">
      <div className="w-full max-w-md space-y-6">
        <header className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight">
            Code<span className="text-indigo">Intelli</span>
          </h1>
          <p className="text-sm text-slate-400">Codebase Intelligence Platform</p>
        </header>

        <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">
            Backend Health
          </h2>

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
              <ServiceBadge name="postgres" healthy={health.data.services.postgres} />
              <ServiceBadge name="neo4j" healthy={health.data.services.neo4j} />
              <ServiceBadge name="redis" healthy={health.data.services.redis} />
            </div>
          )}

          {health.phase === 'error' && (
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-rose-500" />
                <span className="text-sm font-medium text-rose-400">Backend unreachable</span>
              </div>
              <p className="text-xs font-mono text-slate-500 bg-bg rounded p-2 break-all">
                {health.message}
              </p>
            </div>
          )}
        </div>

        <p className="text-xs text-slate-600 text-center">
          API: <span className="font-mono">{API_BASE}/health</span>
        </p>
      </div>
    </div>
  )
}
