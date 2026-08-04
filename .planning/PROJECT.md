# Codebase Intelligence Platform

## What This Is

A production-grade portfolio project that ingests GitHub repositories, models their structure as a Neo4j property graph, and exposes that intelligence through a React/TypeScript frontend with D3.js graph visualization, a LangGraph multi-agent PR review pipeline, and semantic code search powered by pgvector. Every number shown is real — no mocked responses, no placeholder text, no fake metrics anywhere.

## Core Value

Real codebase intelligence: the graph IS the codebase, every agent operates on real diffs, every metric is computed from actual data.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] GitHub repo ingestion pipeline: clone → AST parse (Python/JS/TS/Java) → Neo4j property graph
- [ ] Neo4j graph models: Repository, File, Class, Function, Import nodes + CONTAINS, CALLS, IMPORTS, DEPENDS_ON, EXTENDS relationships
- [ ] Background ingestion job with real-time progress (PostgreSQL state, Redis pub/sub, SSE to frontend)
- [ ] Graph query API: /dependencies, /callers, /hotspots, /orphans — all Redis-cached with 5-min TTL + query_time_ms in response
- [ ] D3.js force-directed graph visualizer: real data, node sizing by degree, color by type, click panel, search filter, hotspot toggle
- [ ] LangGraph 3-agent PR review pipeline: Security Agent + Dependency Impact Agent + Code Quality Agent
- [ ] Synthesis Agent producing risk score 0–100 with per-agent findings and Claude-generated fix suggestions
- [ ] SSE streaming of agent reasoning steps to frontend terminal-style log panel
- [ ] Semantic code search: function/class embeddings in pgvector, hybrid vector + graph proximity re-ranking
- [ ] JWT auth: register/login, all routes protected, token in memory (not localStorage)
- [ ] Dark design system: bg #0A0A0F, accent #6366F1, Inter + JetBrains Mono, 8px grid
- [ ] Docker Compose: Neo4j + PostgreSQL + Redis + FastAPI + React — single `docker compose up`
- [ ] Pytest suite: 50+ tests covering graph ingestion, API endpoints, agent output schema validation
- [ ] README with ASCII architecture diagram, setup steps, real example API calls

### Out of Scope

- Real-time collaborative editing — not the focus, adds significant complexity
- Mobile app — web-first, responsive to 768px only
- OAuth / social login — JWT email/password sufficient for portfolio demo
- Multi-tenant / team workspaces — single-user for portfolio scope
- Deployment to production cloud — Docker Compose local demo is the target

## Context

This is a portfolio project intended to demonstrate senior-level engineering across full-stack, graph databases, and agentic AI systems. Every feature must work end-to-end with real data. The build order is explicit and must be followed: each phase must work before moving to the next.

**Tech stack (mandated):**
- Frontend: React + TypeScript + Tailwind CSS + D3.js + Framer Motion
- Backend: FastAPI (Python)
- Graph DB: Neo4j (core data store)
- Relational DB: PostgreSQL (metadata, users, jobs)
- Cache: Redis (query cache, job status pub/sub)
- AI/Agents: LangGraph + Google Gemini (free tier; swapped from Claude 2026-08-04, see Key Decisions)
- Auth: JWT-based
- Infra: Docker Compose

**Instrumented metrics (resume bullets):**
- Ingestion time per repo size (file count + ms)
- Graph query response time ms (every API response)
- PR review pipeline end-to-end time
- Search relevance log (query + top result)

## Constraints

- **No placeholders**: Empty states must show real empty state UI with icon + headline + CTA — never blank space or fake data
- **Real data only**: Every number in the UI comes from a real computation or real API response
- **AST parsing only**: Python/JS/TS/Java parsing uses proper AST libs — no regex shortcuts
- **Neo4j queries**: All Cypher queries parameterized — no string concatenation
- **Auth**: JWT token stored in memory, not localStorage — refreshes via /api/auth/me on page load
- **Testing**: Minimum 50 Pytest tests, no mocks on core logic
- **Build order**: Docker Compose → Ingestion → Graph API → Auth → D3 Visualizer → LangGraph Agents → Semantic Search → Tests → README

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| LangGraph for agent orchestration | Native support for parallel agent spawning, SSE streaming, retry/timeout handling | — Pending |
| Neo4j as primary code structure store | Graph DB maps naturally to code relationships; Cypher expressiveness for dependency queries | — Pending |
| pgvector in PostgreSQL for embeddings | Avoids additional vector DB service; PostgreSQL already in stack for metadata | — Pending |
| ~~claude-sonnet-4-6 for all AI calls~~ Gemini for PR review agents (2026-08-04) | Superseded: user opted for Gemini's free tier over Claude API spend for the Phase 5 agents; LangGraph is provider-agnostic so this is a contained swap. voyage-code-3 embeddings unaffected. | Confirmed |
| Docker Compose for infra | Single-command startup for portfolio demos and local dev | — Pending |
| D3.js force-directed graph | Most flexible for dynamic graph layouts; no abstraction hiding graph behavior | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-06-29 after initialization*
