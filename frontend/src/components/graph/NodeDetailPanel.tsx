import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { authedJson } from '../../hooks/useAuthedFetch'
import type {
  CallersResponse,
  DependenciesResponse,
  GraphNode,
} from '../../types/graph'
import { NODE_COLORS } from './ForceGraph'

interface NodeDetailPanelProps {
  node: GraphNode | null
  token: string
  repo: string
  functionCountByFile: Record<string, number>
  onClose: () => void
}

export function NodeDetailPanel({ node, token, repo, functionCountByFile, onClose }: NodeDetailPanelProps) {
  const [deps, setDeps] = useState<DependenciesResponse | null>(null)
  const [callers, setCallers] = useState<CallersResponse | null>(null)
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setDeps(null)
    setCallers(null)
    setError(null)
    if (!node) return

    let cancelled = false
    setLoading(true)

    async function load() {
      try {
        if (node!.type === 'File') {
          const data = await authedJson<DependenciesResponse>(
            `/api/graph/dependencies?file=${encodeURIComponent(node!.label)}&repo=${encodeURIComponent(repo)}`,
            token,
          )
          if (!cancelled) setDeps(data)
        } else if (node!.type === 'Function') {
          const data = await authedJson<CallersResponse>(
            `/api/graph/callers?function=${encodeURIComponent(node!.id)}&repo=${encodeURIComponent(repo)}`,
            token,
          )
          if (!cancelled) setCallers(data)
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [node, token, repo])

  return (
    <AnimatePresence>
      {node && (
        <motion.div
          initial={{ x: 320, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: 320, opacity: 0 }}
          transition={{ duration: 0.3, ease: 'easeOut' }}
          className="fixed right-0 top-0 h-full w-80 bg-surface border-l border-border p-5 space-y-4 overflow-y-auto z-20"
        >
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-2">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: NODE_COLORS[node.type] }}
              />
              <span className="text-xs uppercase tracking-wider text-slate-500">{node.type}</span>
            </div>
            <button onClick={onClose} className="text-slate-500 hover:text-slate-200 text-sm">
              ✕
            </button>
          </div>

          <h3 className="text-sm font-mono text-slate-100 break-all">{node.label}</h3>

          {node.file_path && (
            <p className="text-xs font-mono text-slate-500 break-all">{node.file_path}</p>
          )}

          <div className="text-xs text-slate-400">
            Connections: <span className="text-slate-200 font-mono">{node.degree}</span>
          </div>

          {loading && (
            <div className="flex items-center gap-2 text-slate-500 text-xs">
              <div className="h-3 w-3 rounded-full border-2 border-cyan border-t-transparent animate-spin" />
              Loading real metadata…
            </div>
          )}

          {error && <p className="text-xs text-rose-400 font-mono break-all">{error}</p>}

          {node.type === 'File' && deps && (
            <div className="space-y-3">
              <div>
                <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                  Functions defined
                </h4>
                <p className="text-sm text-slate-200 font-mono">
                  {functionCountByFile[node.label] ?? 0}
                </p>
              </div>
              <div>
                <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                  Depends on ({deps.depends_on_files.length})
                </h4>
                {deps.depends_on_files.length === 0 ? (
                  <p className="text-xs text-slate-600">No outgoing calls to other files.</p>
                ) : (
                  <ul className="space-y-1">
                    {deps.depends_on_files.map((f) => (
                      <li key={f} className="text-xs font-mono text-slate-400 truncate">
                        {f}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                  Imports ({deps.imports.length})
                </h4>
                <ul className="space-y-1">
                  {deps.imports.map((imp) => (
                    <li key={imp} className="text-xs font-mono text-slate-400 truncate">
                      {imp}
                    </li>
                  ))}
                </ul>
              </div>
              <p className="text-[10px] text-slate-600">query_time_ms: {deps.query_time_ms}</p>
            </div>
          )}

          {node.type === 'Function' && callers && (
            <div className="space-y-2">
              <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                Callers ({callers.callers.length})
              </h4>
              {callers.callers.length === 0 ? (
                <p className="text-xs text-slate-600">No known callers in the ingested graph.</p>
              ) : (
                <ul className="space-y-1">
                  {callers.callers.map((c) => (
                    <li key={c.fqn} className="text-xs font-mono text-slate-400 truncate">
                      {c.fqn} <span className="text-slate-600">:{c.line}</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="text-[10px] text-slate-600">query_time_ms: {callers.query_time_ms}</p>
            </div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  )
}
