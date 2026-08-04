export type NodeType = 'Repository' | 'File' | 'Class' | 'Function' | 'Import'

export interface GraphNode {
  id: string
  type: NodeType
  label: string
  file_path: string | null
  degree: number
}

export interface GraphEdge {
  type: string
  source: string
  target: string
}

export interface FullGraphResponse {
  nodes: GraphNode[]
  edges: GraphEdge[]
  query_time_ms: number
}

export interface RepoInfo {
  fqn: string
  name: string
  url: string
}

export interface ReposResponse {
  repos: RepoInfo[]
  query_time_ms: number
}

export interface DependenciesResponse {
  file: string
  depends_on_files: string[]
  imports: string[]
  query_time_ms: number
}

export interface CallerInfo {
  fqn: string
  file_path: string
  line: number
}

export interface CallersResponse {
  function: string
  callers: CallerInfo[]
  query_time_ms: number
}

export interface HotspotNode {
  type: NodeType
  id: string
  file_path: string | null
  degree: number
}

export interface HotspotsResponse {
  hotspots: HotspotNode[]
  query_time_ms: number
}
