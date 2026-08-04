import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ForceGraph, NODE_COLORS } from '../components/graph/ForceGraph'
import { NodeDetailPanel } from '../components/graph/NodeDetailPanel'
import { authedJson } from '../hooks/useAuthedFetch'
import { useAuth } from '../context/AuthContext'
import type { FullGraphResponse, GraphNode, HotspotsResponse, RepoInfo } from '../types/graph'

const LEGEND_ITEMS: { type: keyof typeof NODE_COLORS; label: string }[] = [
  { type: 'File', label: 'File' },
  { type: 'Function', label: 'Function' },
  { type: 'Class', label: 'Class' },
  { type: 'Import', label: 'Import' },
]

export function GraphPage() {
  const { token } = useAuth()
  const [repos, setRepos] = useState<RepoInfo[] | null>(null)
  const [selectedRepo, setSelectedRepo] = useState<string | null>(null)
  const [graph, setGraph] = useState<FullGraphResponse | null>(null)
  const [loadingGraph, setLoadingGraph] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [hotspotIds, setHotspotIds] = useState<Set<string>>(new Set())
  const [hotspotsOn, setHotspotsOn] = useState(false)
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null)

  const containerRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ width: 800, height: 600 })

  useEffect(() => {
    if (!token) return
    authedJson<{ repos: RepoInfo[] }>('/api/graph/repos', token)
      .then((data) => {
        setRepos(data.repos)
        if (data.repos.length > 0) setSelectedRepo(data.repos[0].fqn)
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [token])

  useEffect(() => {
    if (!token || !selectedRepo) return
    setLoadingGraph(true)
    setError(null)
    setSelectedNode(null)
    authedJson<FullGraphResponse>(`/api/graph/full?repo=${encodeURIComponent(selectedRepo)}`, token)
      .then(setGraph)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoadingGraph(false))
  }, [token, selectedRepo])

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0]
      if (entry) {
        setSize({ width: entry.contentRect.width, height: Math.max(400, entry.contentRect.height) })
      }
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  async function toggleHotspots() {
    if (hotspotsOn) {
      setHotspotsOn(false)
      setHotspotIds(new Set())
      return
    }
    if (!token || !selectedRepo) return
    try {
      const data = await authedJson<HotspotsResponse>(
        `/api/graph/hotspots?repo=${encodeURIComponent(selectedRepo)}`,
        token,
      )
      setHotspotIds(new Set(data.hotspots.map((h) => h.id)))
      setHotspotsOn(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  const functionCountByFile = useMemo(() => {
    const counts: Record<string, number> = {}
    if (!graph) return counts
    for (const n of graph.nodes) {
      if (n.type === 'Function' && n.file_path) {
        counts[n.file_path] = (counts[n.file_path] ?? 0) + 1
      }
    }
    return counts
  }, [graph])

  if (!token) return null

  if (repos !== null && repos.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center gap-3 py-24 text-center max-w-md mx-auto">
        <div className="h-12 w-12 rounded-full border border-border flex items-center justify-center text-slate-500">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-6 w-6">
            <circle cx="6" cy="6" r="2.5" />
            <circle cx="18" cy="6" r="2.5" />
            <circle cx="12" cy="18" r="2.5" />
            <path d="M8 7.5l3 8M16 7.5l-3 8" strokeLinecap="round" />
          </svg>
        </div>
        <p className="text-sm font-medium text-slate-300">No repositories ingested yet</p>
        <p className="text-xs text-slate-500">
          Ingest a repository from the dashboard to see its real dependency graph here.
        </p>
        <Link
          to="/"
          className="mt-2 rounded-md bg-indigo px-4 py-2 text-sm font-medium text-white hover:bg-indigo/90"
        >
          Go to Dashboard
        </Link>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full gap-4">
      <div className="flex items-center gap-3 flex-wrap">
        <select
          value={selectedRepo ?? ''}
          onChange={(e) => setSelectedRepo(e.target.value)}
          className="rounded-md bg-surface border border-border px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo"
        >
          {repos?.map((r) => (
            <option key={r.fqn} value={r.fqn}>
              {r.name}
            </option>
          ))}
        </select>

        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search nodes…"
          className="rounded-md bg-surface border border-border px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none focus:ring-1 focus:ring-indigo min-w-[200px]"
        />

        <button
          onClick={toggleHotspots}
          className={`rounded-md px-3 py-2 text-sm font-medium border ${
            hotspotsOn
              ? 'bg-amber-500/20 border-amber-500 text-amber-400'
              : 'bg-surface border-border text-slate-400 hover:text-slate-200'
          }`}
        >
          Hotspots
        </button>

        {graph && (
          <span className="text-xs text-slate-500 ml-auto font-mono">
            {graph.nodes.length} nodes · {graph.edges.length} edges · {graph.query_time_ms}ms
          </span>
        )}
      </div>

      <div className="flex gap-3 text-xs text-slate-400">
        {LEGEND_ITEMS.map((item) => (
          <div key={item.type} className="flex items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: NODE_COLORS[item.type] }}
            />
            {item.label}
          </div>
        ))}
      </div>

      <div
        ref={containerRef}
        className="flex-1 rounded-lg border border-border bg-bg relative overflow-hidden min-h-[400px]"
      >
        {loadingGraph && (
          <div className="absolute inset-0 flex items-center justify-center">
            <div className="h-6 w-6 rounded-full border-2 border-cyan border-t-transparent animate-spin" />
          </div>
        )}
        {error && (
          <div className="absolute inset-0 flex items-center justify-center p-4">
            <p className="text-xs font-mono text-rose-400 bg-surface rounded p-3 border border-rose-900/50 break-all">
              {error}
            </p>
          </div>
        )}
        {!loadingGraph && !error && graph && graph.nodes.length === 0 && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-center">
            <p className="text-sm text-slate-400">This repository has no parsed symbols yet.</p>
          </div>
        )}
        {!loadingGraph && !error && graph && graph.nodes.length > 0 && (
          <ForceGraph
            nodes={graph.nodes}
            edges={graph.edges}
            width={size.width}
            height={size.height}
            searchQuery={search}
            hotspotIds={hotspotIds}
            selectedId={selectedNode?.id ?? null}
            onNodeClick={setSelectedNode}
          />
        )}
      </div>

      {token && selectedRepo && (
        <NodeDetailPanel
          node={selectedNode}
          token={token}
          repo={selectedRepo}
          functionCountByFile={functionCountByFile}
          onClose={() => setSelectedNode(null)}
        />
      )}
    </div>
  )
}
