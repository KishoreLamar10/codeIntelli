# Feature Landscape

**Domain:** Codebase Intelligence Platform (graph-native code analysis + AI-driven PR review)
**Researched:** 2026-06-29
**Confidence:** MEDIUM (cross-checked across Sourcegraph, CodeScene, GitHub Copilot, DeepSource/SonarQube, Nx, academic sources)

---

## Competitive Landscape Snapshot

Understanding what established tools do is the reference point for what is "expected" vs what is "impressive."

| Tool | Core Value Prop | What It Does Well | Gap This Project Can Fill |
|------|----------------|-------------------|--------------------------|
| **Sourcegraph** | Multi-repo exact code search at scale | Cross-repo go-to-definition, exhaustive regex/structural search, batch changes | Single-repo graph-native intelligence; Sourcegraph has no graph DB under the hood |
| **CodeScene** | Behavioral analysis from git history | Hotspot detection via change frequency + complexity, change coupling (co-evolved files) | CodeScene's graph is implicit (git log); this project makes the graph explicit and queryable |
| **GitHub Copilot Review** | AI PR review embedded in GitHub workflow | Agentic context gathering, multi-effort levels, ESLint/CodeQL integration | Copilot is a black box — this project exposes per-agent reasoning, structured risk score, SSE stream |
| **SonarQube / DeepSource** | Static analysis rule engine | 5,000+ rules, compliance reporting, CI gating | Rule engines are table stakes; graph traversal (callers, blast radius) is not |
| **Nx Graph** | Monorepo dependency visualization | Interactive project graph, focus view, folder grouping, proximity filter | Nx is build-system-scoped; this project operates on AST-level function/class call graphs |

---

## Table Stakes

Features users, recruiters, and technical interviewers **expect** to see. Missing any of these signals an incomplete project.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| GitHub repo ingestion | Every code analysis tool starts here | Medium | Clone + AST parse pipeline; tree-sitter or language-specific libs |
| Dependency graph view | Nx, Sourcegraph, and IDEs all have this | Medium | Must be interactive — static image is not acceptable |
| Go-to-definition / find-references equivalent | Fundamental code navigation primitive | Medium | Exposed as `/callers` and `/dependencies` API endpoints |
| Code search | Basic text or semantic search | Medium | Semantic search (pgvector) sets this apart from pure keyword |
| PR / diff analysis | GitHub Copilot has made AI PR review an expectation | High | Multi-agent with structured output exceeds this bar |
| Auth-protected API | Any production-grade service has this | Low | JWT with token-in-memory (not localStorage) is the secure pattern |
| Real-time progress for long jobs | UX expectation for async ingestion | Medium | SSE or WebSocket; polling is not acceptable in 2025 |
| Empty states with CTAs | Standard React UX convention | Low | No blank screens — icon + headline + CTA per PROJECT.md constraint |
| Documented API with example responses | Any serious backend has this | Low | README with real curl examples |
| Containerized local setup | Docker Compose is the hiring-demo standard | Medium | Single `docker compose up` — reviewers run this |

---

## Differentiators

Features that make this platform **portfolio-worthy** rather than another code indexer. These create talking points in interviews because they demonstrate architectural depth that most CRUD apps don't touch.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Neo4j property graph as the core data model** | Cypher queries express dependency traversals naturally; no ORM impedance mismatch | Medium | The graph IS the codebase — this is the central architectural claim |
| **Graph proximity re-ranking for semantic search** | Pure vector search finds semantically similar code; graph re-ranking boosts results that are structurally close (same module, same call chain) | High | Hybrid score: `0.7 * cosine_similarity + 0.3 * graph_distance_weight` — this is research-level, not commodity |
| **Hotspot analysis endpoint** | Identifies functions/files that are both complex AND frequently changed — CodeScene charges enterprise pricing for this | Medium | Requires combining AST complexity metric with git commit frequency; needs git log parsing in ingestion |
| **Orphan detection** (`/orphans` endpoint) | Finds files/functions unreachable from any entry point — dead code that static analysis misses | Medium | Graph reachability query: nodes with in-degree zero excluding known entry points |
| **Blast radius API** | "What breaks if I change this function?" — traverses caller graph N levels deep | Medium | Parameterized Cypher traversal with depth limit; returns risk-weighted node list |
| **Multi-agent PR review with explicit per-agent findings** | Security Agent + Dependency Impact Agent + Code Quality Agent each produce structured findings; Synthesis Agent combines into risk score 0–100 | High | GitHub Copilot does similar but as black box; showing reasoning is the differentiator |
| **SSE streaming of agent reasoning steps** | Terminal-style log panel showing agents "thinking" in real time | High | Demonstrates async FastAPI + LangGraph integration; visually compelling for demos |
| **Structured risk score with per-agent attribution** | `{ risk_score: 73, security: { severity: "high", findings: [...] }, dependency_impact: {...} }` | Medium | Forces agent output to be schema-validated — interviewers can probe the structure |
| **`query_time_ms` on every API response** | Demonstrates performance awareness; resume bullet: "P95 graph query < 80ms" | Low | Redis cache hit vs miss timing; instrument via middleware |
| **Ingestion pipeline metrics** | "Ingested 1,247 files in 4.2s, 8,341 AST nodes extracted" — real numbers from real data | Low | Stored in PostgreSQL job table; displayed in UI |

---

## Anti-Features

Scope creep to explicitly avoid. Each of these is tempting but would take the project off its core thesis.

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| **Multi-repo / cross-repo analysis** | Sourcegraph's entire moat; requires distributed indexing and query federation | Stay single-repo; document the extension point in README |
| **IDE plugin (VS Code extension)** | Separate product, separate release cycle, separate test matrix | Expose REST API — IDEs can call it; demonstrates the same capability |
| **CI/CD pipeline integration** | Requires webhook setup, GitHub App registration, org-level permissions | Manual PR URL input is sufficient for portfolio demo |
| **Static analysis rule engine** | SonarQube has 5,000+ rules built over 15 years — do not replicate | Graph-based structural analysis is the differentiation, not lint rules |
| **Language Server Protocol (LSP)** | Extremely complex protocol; separate multi-year project | AST-parsed graph achieves the same insights without LSP overhead |
| **Real-time collaborative editing** | Already in PROJECT.md out-of-scope; adds operational complexity | Out of scope |
| **OAuth / social login** | Adds third-party dependency; out of scope per PROJECT.md | JWT email/password is sufficient and shows auth architecture |
| **Batch changes across repos** | Sourcegraph enterprise feature; unrelated to intelligence core | Out of scope |
| **License compliance scanning** | Different domain (legal/compliance); distracts from intelligence thesis | Out of scope |
| **Mobile-first responsive design** | Web-first to 768px per PROJECT.md; graph visualizations don't work well on mobile anyway | Responsive to 768px only |
| **Streaming AI code completions** | GitHub Copilot's domain; competes on their home turf | PR review is the AI use case — completions are a different product |

---

## Feature Dependencies

```
Docker Compose (services up)
  └─► GitHub Ingestion Pipeline
        ├─► AST Parsing (tree-sitter / language libs)
        │     └─► Neo4j Property Graph Population
        │           ├─► Graph Query API (/dependencies, /callers, /orphans, /hotspots)
        │           │     ├─► D3.js Graph Visualizer (reads from Graph Query API)
        │           │     └─► Blast Radius endpoint
        │           └─► LangGraph PR Review Pipeline
        │                 ├─► Security Agent (reads AST + graph)
        │                 ├─► Dependency Impact Agent (reads call graph)
        │                 └─► Code Quality Agent (reads complexity + hotspots)
        │                       └─► Synthesis Agent → Risk Score 0-100
        └─► Embeddings Generation (function/class → pgvector)
              └─► Semantic Code Search (vector + graph proximity re-ranking)

JWT Auth (cross-cutting, all routes)
Redis (cross-cutting: query cache + SSE pub/sub)
PostgreSQL (cross-cutting: job state + user table)
```

Critical path: Docker Compose → Ingestion → Graph API → everything else. The D3 visualizer and semantic search cannot be demonstrated without a populated Neo4j graph.

---

## Infrastructure Flag: Embedding Model

**The project uses pgvector for semantic search but the PROJECT.md does not specify an embedding model.** Generating embeddings for functions/classes requires a model API call. Options:

1. **Claude API** — Anthropic does not currently expose a dedicated embedding model endpoint; claude-sonnet-4-6 cannot produce vector embeddings directly.
2. **OpenAI `text-embedding-3-small`** — 1536-dim, cheap, widely used for code embeddings.
3. **`sentence-transformers/all-MiniLM-L6-v2`** — Local model, no API cost, 384-dim, runs in Docker.

**Recommendation:** Use `sentence-transformers` locally (add to FastAPI container) to keep the stack self-contained for the Docker Compose demo. This avoids an additional paid API dependency and keeps `docker compose up` fully offline-capable.

This is a **required infrastructure decision** before implementing semantic search. Flag for the STACK.md / architecture phase.

---

## MVP Recommendation

For a phased build, prioritize in this order:

**Must ship (core thesis):**
1. Ingestion pipeline — without this nothing else works
2. Graph Query API (`/dependencies`, `/callers`, `/orphans`, `/hotspots`) — the structural intelligence layer
3. D3.js graph visualizer — makes the graph tangible for demos
4. Multi-agent PR review with SSE streaming — the AI showcase
5. Semantic search with graph re-ranking — the technical differentiator

**Ship after core works:**
6. Instrumented metrics (query_time_ms, ingestion perf) — low effort, high resume value
7. Blast radius endpoint — extends the graph API
8. Structured risk score attribution — extends PR review

**Defer if time is short:**
- Git churn analysis for hotspots (requires git log parsing in ingestion — adds complexity to the ingestion pipeline beyond AST)
- Change coupling visualization (co-evolved files — CodeScene-style; requires git history analysis)

---

## Sources

- [Sourcegraph Code Intelligence platform](https://sourcegraph.com/blog/code-search-to-code-intelligence) — MEDIUM confidence (cross-checked with Wikipedia)
- [Sourcegraph cross-repository navigation](https://sourcegraph.com/blog/cross-repository-code-navigation) — MEDIUM confidence
- [CodeScene behavioral code analysis](https://codescene.com/product/behavioral-code-analysis) — MEDIUM confidence (cross-checked with docs)
- [CodeScene hotspot and technical debt management](https://codescene.io/docs/guides/technical/augmented-analysis.html) — MEDIUM confidence
- [GitHub Copilot code review features (October 2025)](https://github.blog/changelog/2025-10-28-new-public-preview-features-in-copilot-code-review-ai-reviews-that-see-the-full-picture/) — MEDIUM confidence
- [GitHub Copilot code review depth and efficiency (June 2026)](https://github.blog/changelog/2026-06-25-copilot-code-review-analysis-depth-and-efficiency-updates/) — MEDIUM confidence
- [DeepSource vs SonarQube comparison](https://deepsource.com/resources/sonarqube-alternatives) — LOW confidence (vendor source)
- [JCodeMunch call graph and orphan detection](https://github.com/jgravelle/jcodemunch-mcp) — MEDIUM confidence (open-source, verifiable)
- [Nx dependency graph features](https://nx.dev/docs/features/explore-graph) — MEDIUM confidence (official docs)
- [Semantic code search with graph proximity (Sourcegraph)](https://sourcegraph.com/blog/semantic-code-search-what-it-is-and-how-it-works) — MEDIUM confidence
- [LogicLens: Semantic Code Graph for multi-repo systems](https://arxiv.org/html/2601.10773v1) — MEDIUM confidence (academic)
