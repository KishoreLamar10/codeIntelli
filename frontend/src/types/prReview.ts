export type Severity = 'critical' | 'warning' | 'info'

export interface Finding {
  severity: Severity
  title: string
  description: string
  file_path: string
  fix_suggestion: string
}

export type PRReviewEvent =
  | { type: 'status'; message: string }
  | { type: 'agent_started'; agent: string }
  | { type: 'agent_completed'; agent: string; summary: string; findings: Finding[] }
  | {
      type: 'synthesis'
      risk_score: number
      per_agent_contribution: Record<string, number>
      total_findings: number
      elapsed_ms: number
    }
  | { type: 'error'; message: string }
