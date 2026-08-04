export interface SearchResult {
  fqn: string
  name: string
  file_path: string
  snippet: string
  language: string
  relevance_score: number
  similarity: number
}

export interface SearchResponse {
  query: string
  repo: string | null
  results: SearchResult[]
  query_time_ms: number
}
