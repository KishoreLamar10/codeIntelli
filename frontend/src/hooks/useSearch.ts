import { useCallback, useState } from 'react'
import { authedFetch } from './useAuthedFetch'
import type { SearchResponse } from '../types/search'

export function useSearch(token: string | null) {
  const [response, setResponse] = useState<SearchResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const search = useCallback(
    async (query: string, repo: string | null) => {
      if (!token || !query.trim()) {
        setResponse(null)
        return
      }
      setLoading(true)
      setError(null)
      try {
        const res = await authedFetch('/api/search', token, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query, repo }),
        })
        if (!res.ok) {
          const body = await res.json().catch(() => ({}))
          throw new Error(typeof body.detail === 'string' ? body.detail : `HTTP ${res.status}`)
        }
        const data: SearchResponse = await res.json()
        setResponse(data)
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
        setResponse(null)
      } finally {
        setLoading(false)
      }
    },
    [token],
  )

  const clear = useCallback(() => {
    setResponse(null)
    setError(null)
  }, [])

  return { response, loading, error, search, clear }
}
