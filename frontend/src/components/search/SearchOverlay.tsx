import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { CodeSnippet } from './CodeSnippet'
import { authedJson } from '../../hooks/useAuthedFetch'
import { useSearch } from '../../hooks/useSearch'
import { useAuth } from '../../context/AuthContext'
import type { RepoInfo } from '../../types/graph'

export function SearchOverlay({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { token } = useAuth()
  const [query, setQuery] = useState('')
  const [repo, setRepo] = useState<string | null>(null)
  const [repos, setRepos] = useState<RepoInfo[]>([])
  const inputRef = useRef<HTMLInputElement>(null)
  const { response, loading, error, search, clear } = useSearch(token)

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        onOpenChange(!open)
      }
      if (e.key === 'Escape') {
        onOpenChange(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open, onOpenChange])

  useEffect(() => {
    if (open && token) {
      authedJson<{ repos: RepoInfo[] }>('/api/graph/repos', token)
        .then((data) => setRepos(data.repos))
        .catch(() => setRepos([]))
      setTimeout(() => inputRef.current?.focus(), 50)
    }
  }, [open, token])

  useEffect(() => {
    if (!open) return
    const timeout = setTimeout(() => {
      if (query.trim()) search(query, repo)
      else clear()
    }, 300)
    return () => clearTimeout(timeout)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, repo, open])

  const repoName = repos.find((r) => r.fqn === repo)?.name

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 bg-black/60 z-40 flex items-start justify-center pt-24"
          onClick={() => onOpenChange(false)}
        >
          <motion.div
            initial={{ y: -20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: -20, opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-2xl bg-surface border border-border rounded-lg shadow-2xl overflow-hidden"
          >
            <div className="flex items-center gap-2 p-3 border-b border-border">
              <span className="text-slate-500">⌘K</span>
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search functions, classes… (natural language)"
                className="flex-1 bg-transparent text-sm text-slate-200 placeholder:text-slate-600 focus:outline-none"
              />
              <select
                value={repo ?? ''}
                onChange={(e) => setRepo(e.target.value || null)}
                className="bg-bg border border-border rounded text-xs text-slate-300 px-2 py-1 focus:outline-none"
              >
                <option value="">All repos</option>
                {repos.map((r) => (
                  <option key={r.fqn} value={r.fqn}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="max-h-[60vh] overflow-y-auto p-3 space-y-3">
              {loading && (
                <div className="flex items-center gap-2 text-slate-500 text-xs py-4 justify-center">
                  <div className="h-3 w-3 rounded-full border-2 border-cyan border-t-transparent animate-spin" />
                  Searching…
                </div>
              )}

              {error && (
                <p className="text-xs font-mono text-rose-400 bg-bg rounded p-2 break-all border border-rose-900/50">
                  {error}
                </p>
              )}

              {!loading && !error && response && response.results.length === 0 && (
                <div className="py-8 text-center space-y-1">
                  <p className="text-sm text-slate-400">
                    No matches found for &ldquo;{response.query}&rdquo;
                    {repoName ? ` in ${repoName}` : ''}
                  </p>
                  <p className="text-xs text-slate-600">Try a different phrase, or ingest more repositories.</p>
                </div>
              )}

              {!loading &&
                response &&
                response.results.map((r) => (
                  <div key={r.fqn} className="rounded-md border border-border bg-bg/50 p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="text-xs font-mono text-slate-400 truncate">
                        {r.file_path} <span className="text-slate-600">›</span>{' '}
                        <span className="text-slate-200">{r.name}</span>
                      </div>
                      <span className="text-[10px] text-cyan font-mono">
                        {(r.relevance_score * 1000).toFixed(1)}
                      </span>
                    </div>
                    <CodeSnippet code={r.snippet} language={r.language} />
                  </div>
                ))}

              {!loading && !error && !response && (
                <p className="text-xs text-slate-600 text-center py-8">
                  Type to search across ingested repositories.
                </p>
              )}
            </div>

            {response && (
              <div className="px-3 py-2 border-t border-border text-[10px] text-slate-600 font-mono">
                {response.results.length} result(s) · {response.query_time_ms}ms
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
