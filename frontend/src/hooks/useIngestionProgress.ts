import { useEffect, useState } from 'react'
import { fetchEventSource } from '@microsoft/fetch-event-source'

export type IngestionStep = 'queued' | 'cloning' | 'parsing' | 'graphing' | 'embedding' | 'complete' | 'failed'

export interface ProgressEvent {
  step: IngestionStep
  files_done?: number
  files_total?: number
  current_file?: string
  elapsed_ms?: number
  error?: string
}

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function useIngestionProgress(jobId: string | null, token: string | null): ProgressEvent | null {
  const [progress, setProgress] = useState<ProgressEvent | null>(null)

  useEffect(() => {
    if (!jobId || !token) {
      setProgress(null)
      return
    }

    setProgress(null)
    const controller = new AbortController()

    fetchEventSource(`${API_BASE}/api/ingest/${jobId}/progress`, {
      signal: controller.signal,
      openWhenHidden: true,
      headers: { Authorization: `Bearer ${token}` },
      async onopen() {
        // no-op: default behavior treats any 2xx as open
      },
      onmessage(ev) {
        try {
          const parsed: ProgressEvent = JSON.parse(ev.data)
          setProgress(parsed)
          if (parsed.step === 'complete' || parsed.step === 'failed') {
            controller.abort()
          }
        } catch {
          // ignore malformed events
        }
      },
      onerror(err) {
        // let fetchEventSource stop retrying; surface nothing fake
        controller.abort()
        throw err
      },
    }).catch(() => {
      // swallow abort-driven rejection
    })

    return () => {
      controller.abort()
    }
  }, [jobId, token])

  return progress
}
