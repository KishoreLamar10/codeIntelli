import { useCallback, useRef, useState } from 'react'
import type { PRReviewEvent } from '../types/prReview'

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

/**
 * Raw fetch + ReadableStream (not EventSource, not @microsoft/fetch-event-source):
 * this endpoint is POST with a JSON body and an Authorization header, neither of
 * which native EventSource supports.
 */
export function usePRReview(token: string | null) {
  const [events, setEvents] = useState<PRReviewEvent[]>([])
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const start = useCallback(
    async (prUrl: string) => {
      if (!token) return
      setEvents([])
      setError(null)
      setRunning(true)

      const controller = new AbortController()
      abortRef.current = controller

      try {
        const res = await fetch(`${API_BASE}/api/pr-review`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
          body: JSON.stringify({ pr_url: prUrl }),
          signal: controller.signal,
        })

        if (!res.ok || !res.body) {
          const body = await res.json().catch(() => ({}))
          throw new Error(typeof body.detail === 'string' ? body.detail : `HTTP ${res.status}`)
        }

        const reader = res.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''

        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })

          const chunks = buffer.split('\n\n')
          buffer = chunks.pop() ?? ''

          for (const chunk of chunks) {
            const dataLine = chunk.split('\n').find((line) => line.startsWith('data:'))
            if (!dataLine) continue
            const raw = dataLine.slice(5).trim()
            if (!raw) continue
            try {
              const parsed: PRReviewEvent = JSON.parse(raw)
              setEvents((prev) => [...prev, parsed])
              if (parsed.type === 'error') setError(parsed.message)
            } catch {
              // ignore malformed chunk
            }
          }
        }
      } catch (err) {
        if (!(err instanceof DOMException && err.name === 'AbortError')) {
          setError(err instanceof Error ? err.message : String(err))
        }
      } finally {
        setRunning(false)
      }
    },
    [token],
  )

  const stop = useCallback(() => {
    abortRef.current?.abort()
  }, [])

  return { events, running, error, start, stop }
}
