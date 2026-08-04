import { useIngestionProgress } from '../hooks/useIngestionProgress'

const STEP_LABELS: Record<string, string> = {
  queued: 'Queued',
  cloning: 'Cloning repository',
  parsing: 'Parsing AST',
  graphing: 'Writing graph',
  embedding: 'Generating embeddings',
  complete: 'Complete',
  failed: 'Failed',
}

export function IngestionProgress({ jobId, token }: { jobId: string | null; token: string | null }) {
  const progress = useIngestionProgress(jobId, token)

  if (!jobId) {
    return (
      <div className="flex flex-col items-center gap-2 py-8 text-center">
        <div className="h-10 w-10 rounded-full border border-border flex items-center justify-center text-slate-500">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-5 w-5">
            <path d="M12 4v16m8-8H4" strokeLinecap="round" />
          </svg>
        </div>
        <p className="text-sm font-medium text-slate-300">No ingestion running</p>
        <p className="text-xs text-slate-500">Paste a GitHub URL above and click Ingest to start.</p>
      </div>
    )
  }

  if (!progress) {
    return (
      <div className="flex items-center gap-3 text-slate-400 py-4">
        <div className="h-4 w-4 rounded-full border-2 border-cyan border-t-transparent animate-spin" />
        <span className="text-sm">Waiting for worker to pick up job…</span>
      </div>
    )
  }

  if (progress.step === 'failed') {
    return (
      <div className="space-y-2 py-2">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-rose-500" />
          <span className="text-sm font-medium text-rose-400">Ingestion failed</span>
        </div>
        <p className="text-xs font-mono text-slate-500 bg-bg rounded p-2 break-all">
          {progress.error ?? 'Unknown error'}
        </p>
      </div>
    )
  }

  const pct =
    progress.files_total && progress.files_total > 0
      ? Math.min(100, Math.round(((progress.files_done ?? 0) / progress.files_total) * 100))
      : 0

  if (progress.step === 'complete') {
    return (
      <div className="space-y-2 py-2">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-emerald-400" />
          <span className="text-sm font-medium text-emerald-400">Ingestion complete</span>
        </div>
        <p className="text-xs text-slate-400">
          {progress.files_done ?? 0} files · {progress.elapsed_ms != null ? `${(progress.elapsed_ms / 1000).toFixed(1)}s` : ''}
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-2 py-2">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium text-slate-300">{STEP_LABELS[progress.step] ?? progress.step}</span>
        <span className="text-xs text-slate-500 font-mono">
          {progress.files_done ?? 0}
          {progress.files_total ? ` / ${progress.files_total}` : ''}
        </span>
      </div>
      <div className="h-2 rounded-full bg-bg border border-border overflow-hidden">
        <div className="h-full bg-cyan transition-all" style={{ width: `${pct}%` }} />
      </div>
      {progress.current_file && (
        <p className="text-xs font-mono text-slate-500 truncate">{progress.current_file}</p>
      )}
    </div>
  )
}
