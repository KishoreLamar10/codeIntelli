const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export async function authedFetch(path: string, token: string, init?: RequestInit): Promise<Response> {
  return fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(init?.headers ?? {}), Authorization: `Bearer ${token}` },
  })
}

export async function authedJson<T>(path: string, token: string): Promise<T> {
  const res = await authedFetch(path, token)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `HTTP ${res.status}`)
  }
  return res.json()
}
