import { useEffect, useRef } from 'react'
import type { PRReviewEvent } from '../../types/prReview'

const AGENT_COLORS: Record<string, string> = {
  security: '#EF4444',
  dependency_impact: '#6366F1',
  code_quality: '#06B6D4',
}

function lineFor(event: PRReviewEvent): { text: string; color: string } {
  switch (event.type) {
    case 'status':
      return { text: `$ ${event.message}`, color: '#94A3B8' }
    case 'agent_started':
      return {
        text: `[${event.agent}] analyzing…`,
        color: AGENT_COLORS[event.agent] ?? '#94A3B8',
      }
    case 'agent_completed':
      return {
        text: `[${event.agent}] done — ${event.findings.length} finding(s): ${event.summary}`,
        color: AGENT_COLORS[event.agent] ?? '#94A3B8',
      }
    case 'synthesis':
      return {
        text: `[synthesis] risk_score=${event.risk_score} total_findings=${event.total_findings} elapsed_ms=${event.elapsed_ms}`,
        color: '#E2E8F0',
      }
    case 'error':
      return { text: `! ${event.message}`, color: '#EF4444' }
  }
}

export function TerminalLog({ events }: { events: PRReviewEvent[] }) {
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight })
  }, [events])

  if (events.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-bg p-4 font-mono text-xs text-slate-600">
        No review running. Submit a PR URL above.
      </div>
    )
  }

  return (
    <div
      ref={scrollRef}
      className="rounded-lg border border-border bg-bg p-4 font-mono text-xs h-64 overflow-y-auto space-y-1"
    >
      {events.map((event, i) => {
        const { text, color } = lineFor(event)
        return (
          <div key={i} style={{ color }} className="whitespace-pre-wrap break-all">
            {text}
          </div>
        )
      })}
    </div>
  )
}
