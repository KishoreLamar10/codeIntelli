import { useState } from 'react'
import { FindingsList } from '../components/pr-review/FindingsList'
import { RiskScore } from '../components/pr-review/RiskScore'
import { TerminalLog } from '../components/pr-review/TerminalLog'
import { useAuth } from '../context/AuthContext'
import { usePRReview } from '../hooks/usePRReview'
import type { PRReviewEvent } from '../types/prReview'

export function PRReviewPage() {
  const { token } = useAuth()
  const { events, running, error, start } = usePRReview(token)
  const [prUrl, setPrUrl] = useState('')

  const agentEvents = events.filter(
    (e): e is Extract<PRReviewEvent, { type: 'agent_completed' }> => e.type === 'agent_completed',
  )
  const synthesis = events.find((e): e is Extract<PRReviewEvent, { type: 'synthesis' }> => e.type === 'synthesis')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!prUrl || running) return
    await start(prUrl)
  }

  return (
    <div className="max-w-2xl space-y-6">
      <div className="rounded-lg border border-border bg-surface p-5 space-y-3">
        <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">Review a Pull Request</h2>
        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            type="text"
            value={prUrl}
            onChange={(e) => setPrUrl(e.target.value)}
            placeholder="https://github.com/owner/repo/pull/123"
            className="flex-1 rounded-md bg-bg border border-border px-3 py-2 text-sm font-mono text-slate-200 placeholder:text-slate-600 focus:outline-none focus:ring-1 focus:ring-indigo"
          />
          <button
            type="submit"
            disabled={running || !prUrl}
            className="rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-indigo/90"
          >
            {running ? 'Reviewing…' : 'Review'}
          </button>
        </form>
        {error && (
          <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
            {error}
          </p>
        )}
      </div>

      <div className="space-y-2">
        <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Live Agent Log</h3>
        <TerminalLog events={events} />
      </div>

      {synthesis && (
        <div className="rounded-lg border border-border bg-surface p-5">
          <RiskScore score={synthesis.risk_score} />
        </div>
      )}

      <FindingsList agentEvents={agentEvents} />
    </div>
  )
}
