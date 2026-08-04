import { useState } from 'react'
import type { PRReviewEvent, Severity } from '../../types/prReview'

const SEVERITY_COLORS: Record<Severity, string> = {
  critical: '#EF4444',
  warning: '#F59E0B',
  info: '#10B981',
}

const AGENT_LABELS: Record<string, string> = {
  security: 'Security',
  dependency_impact: 'Dependency Impact',
  code_quality: 'Code Quality',
}

function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className="text-[10px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded"
      style={{ color: SEVERITY_COLORS[severity], backgroundColor: `${SEVERITY_COLORS[severity]}20` }}
    >
      {severity}
    </span>
  )
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      onClick={() => {
        navigator.clipboard.writeText(text)
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      }}
      className="text-[10px] text-slate-500 hover:text-slate-300 underline underline-offset-2"
    >
      {copied ? 'Copied' : 'Copy fix'}
    </button>
  )
}

export function FindingsList({ agentEvents }: { agentEvents: Extract<PRReviewEvent, { type: 'agent_completed' }>[] }) {
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})

  if (agentEvents.length === 0) return null

  return (
    <div className="space-y-3">
      {agentEvents.map((ev) => {
        const isCollapsed = collapsed[ev.agent]
        return (
          <div key={ev.agent} className="rounded-lg border border-border bg-surface p-4 space-y-2">
            <button
              onClick={() => setCollapsed((c) => ({ ...c, [ev.agent]: !c[ev.agent] }))}
              className="flex items-center justify-between w-full text-left"
            >
              <span className="text-sm font-semibold text-slate-200">
                {AGENT_LABELS[ev.agent] ?? ev.agent}{' '}
                <span className="text-slate-500 font-normal">({ev.findings.length})</span>
              </span>
              <span className="text-slate-500 text-xs">{isCollapsed ? '▸' : '▾'}</span>
            </button>
            <p className="text-xs text-slate-400">{ev.summary}</p>

            {!isCollapsed && ev.findings.length > 0 && (
              <div className="space-y-2 pt-1">
                {ev.findings.map((f, i) => (
                  <div key={i} className="rounded-md bg-bg border border-border p-3 space-y-1">
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={f.severity} />
                      <span className="text-xs font-medium text-slate-200">{f.title}</span>
                    </div>
                    <p className="text-xs text-slate-400">{f.description}</p>
                    <p className="text-[11px] font-mono text-slate-600">{f.file_path}</p>
                    <div className="flex items-center justify-between gap-2 pt-1">
                      <p className="text-xs text-slate-500">{f.fix_suggestion}</p>
                      <CopyButton text={f.fix_suggestion} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
