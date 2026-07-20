---
phase: 2
slug: ingestion-pipeline
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-07-20
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest-asyncio |
| **Config file** | backend/pytest.ini (Wave 0 installs) |
| **Quick run command** | `pytest backend/tests/test_ingestion.py -x -q` |
| **Full suite command** | `pytest backend/tests/ -q` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest backend/tests/test_ingestion.py -x -q`
- **After every plan wave:** Run `pytest backend/tests/ -q`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | INGEST-01 | T-02-01 | Job record created, status=queued | unit | `pytest backend/tests/test_ingestion.py::test_job_created -x` | ❌ W0 | ⬜ pending |
| 02-01-02 | 01 | 1 | INGEST-02 | T-02-02 | Repo clones to temp dir, cleaned up on error | integration | `pytest backend/tests/test_ingestion.py::test_clone -x` | ❌ W0 | ⬜ pending |
| 02-02-01 | 02 | 1 | INGEST-03 | — | AST parses Python file without has_error | unit | `pytest backend/tests/test_parser.py::test_python_parse -x` | ❌ W0 | ⬜ pending |
| 02-02-02 | 02 | 1 | INGEST-04 | — | FQN assigned to every Function/Class node | unit | `pytest backend/tests/test_parser.py::test_fqn_assigned -x` | ❌ W0 | ⬜ pending |
| 02-03-01 | 03 | 2 | INGEST-05 | T-02-03 | MERGE creates unique nodes; re-ingest is idempotent | integration | `pytest backend/tests/test_graph.py::test_idempotent -x` | ❌ W0 | ⬜ pending |
| 02-03-02 | 03 | 2 | INGEST-06 | — | CALLS relationship exists for cross-file call | integration | `pytest backend/tests/test_graph.py::test_calls_relationship -x` | ❌ W0 | ⬜ pending |
| 02-04-01 | 04 | 2 | INGEST-07 | — | Embedding shape is (1024,) for voyage-code-3 | unit | `pytest backend/tests/test_embeddings.py -x` | ❌ W0 | ⬜ pending |
| 02-05-01 | 05 | 3 | INGEST-09 | T-02-04 | SSE events stream; connection closes on complete | integration | `pytest backend/tests/test_sse.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `backend/tests/test_ingestion.py` — stubs for INGEST-01, INGEST-02
- [ ] `backend/tests/test_parser.py` — stubs for INGEST-03, INGEST-04
- [ ] `backend/tests/test_graph.py` — stubs for INGEST-05, INGEST-06
- [ ] `backend/tests/test_embeddings.py` — stubs for INGEST-07
- [ ] `backend/tests/test_sse.py` — stubs for INGEST-09
- [ ] `backend/tests/conftest.py` — shared fixtures (async_session, neo4j_driver, redis)
- [ ] `backend/pytest.ini` or `pyproject.toml [tool.pytest.ini_options]` — asyncio_mode=auto

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Progress bar updates live in browser | INGEST-09, INGEST-10 | Requires Docker stack + browser | Start stack, ingest a real repo, watch progress bar update |
| Ingestion time logged to stdout | INGEST-11 | Requires real repo clone | `docker compose logs worker` after ingestion shows elapsed_ms |
| GitHub token auth on private repos | INGEST-02 | Requires real GitHub token | Set GITHUB_TOKEN in .env, ingest private repo |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
