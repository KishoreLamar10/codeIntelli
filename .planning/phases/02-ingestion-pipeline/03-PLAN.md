---
phase: 02-ingestion-pipeline
plan: 03
type: execute
wave: 2
depends_on: ["02-02"]
files_modified:
  - backend/app/services/graph_writer.py
  - backend/tests/test_graph.py
autonomous: true
requirements: [INGEST-04, INGEST-05, INGEST-07]

must_haves:
  truths:
    - "Unique constraints on fqn exist for Repository, File, Class, Function, and Import labels before the first node write"
    - "write_repository_graph MERGEs nodes for all five labels keyed by fqn and sets their properties"
    - "CONTAINS, DEFINES, CALLS, IMPORTS, and EXTENDS relationships are created from the parsed output and resolved call edges"
    - "Re-ingesting the same repository is idempotent — node counts do not grow on a second run"
    - "All node and relationship writes use parameterized UNWIND batches of 500 records per transaction"
  artifacts:
    - backend/app/services/graph_writer.py
    - backend/tests/test_graph.py
  key_links:
    - "Consumes the ParsedFile list, fqn map, and call edges from parse_repository (Plan 02)"
    - "Invoked by ingest_repo during the graphing stage (Plan 01) with ctx neo4j_driver"
    - "Uses execute_write (never the removed write_transaction) per neo4j 6.x compatibility"
---

<objective>
Persist the parsed codebase as a Neo4j property graph: create the fqn uniqueness constraints, MERGE the Repository/File/Class/Function/Import nodes, and MERGE the CONTAINS/DEFINES/CALLS/IMPORTS/EXTENDS relationships — all through parameterized UNWIND batches of 500 records per managed write transaction.

Purpose: This is the graph that IS the codebase. Every later phase (graph query API, D3 visualizer, dependency-impact agent, search proximity) reads what this writer produces. Idempotent MERGE plus fqn constraints make re-ingestion safe.
Output: `write_repository_graph(driver, repo_url, parsed_files, call_edges)` populates Neo4j with unique-keyed nodes and typed relationships.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/phases/02-ingestion-pipeline/02-RESEARCH.md
@.claude/CLAUDE.md
@backend/app/db/neo4j.py
@backend/app/services/ast_parser.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: GraphWriter — constraints + UNWIND-batched node MERGE for all five labels</name>
  <files>backend/app/services/graph_writer.py, backend/tests/test_graph.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md, backend/app/db/neo4j.py, backend/app/services/ast_parser.py</read_first>
  <action>
    In `backend/app/services/graph_writer.py` define `BATCH_SIZE = 500` and `class GraphWriter` taking an async neo4j driver in `__init__`.

    Define `async def setup_constraints(self)`: open `self.driver.session(database="neo4j")` and run, one per label, `CREATE CONSTRAINT IF NOT EXISTS FOR (n:Repository) REQUIRE n.fqn IS UNIQUE` and the equivalents for File, Class, Function, Import. This runs before any MERGE so the fqn uniqueness that makes MERGE idempotent is enforced (INGEST-04 / INGEST-07 index-before-write).

    Define one fixed MERGE query constant per label (module-level strings) so the label is never interpolated from data — e.g. a Function query of the form `UNWIND $rows AS row MERGE (n:Function {fqn: row.fqn}) SET n += row.props`. Provide the analogous constants for Repository, File, Class, and Import. Node property maps per research: Repository {url, name, ingested_at}; File {path, language, line_count}; Class {name, file_path, line, language}; Function {name, file_path, line, language, is_method}; Import {name, imported_from}. Cypher is always parameterized — values pass through `$rows`, never string-concatenated (project constraint; threat T-02-CYPHER).

    Define `async def _write_batch(self, query: str, rows: list[dict])`: chunk `rows` into slices of BATCH_SIZE and, per chunk, `await session.execute_write(lambda tx, b=chunk: tx.run(query, rows=b))`. Use `execute_write` only — the removed `write_transaction` method must not be called (research Pitfall 3 / neo4j 6.x).

    Define `def _build_node_rows(repo_url, parsed_files) -> dict[str, list[dict]]`: transform the ParsedFile list into `{fqn, props}` row lists keyed by label. Derive the Repository fqn from the repo_url (`github.com/{owner}/{repo}`), File fqn as `{repo_fqn}::{relative_path}`, and reuse each symbol's own fqn for Class/Function; build Import rows from `ParsedFile.imports`.

    Create `backend/tests/test_graph.py` (async, integration — uses the `neo4j_driver` fixture from conftest and requires the Neo4j container up). Add `test_constraints_created` (after setup_constraints, querying `SHOW CONSTRAINTS` lists all five labels) and `test_nodes_merged` (after writing a small ParsedFile fixture, the graph contains the expected Function/Class/File/Repository nodes with fqn set). Each test cleans the database first with `MATCH (n) DETACH DELETE n`.
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_graph.py::test_nodes_merged -x -q --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_graph.py -x -q -k "constraints or nodes"` passes against a running Neo4j
    - After setup_constraints, `SHOW CONSTRAINTS` includes fqn-uniqueness on all five labels
    - Node MERGE queries pass values only through the `$rows` parameter (label names are fixed constants, not built from parsed data)
    - `_write_batch` chunks at BATCH_SIZE == 500 and calls `execute_write` (not write_transaction)
  </acceptance_criteria>
  <done>GraphWriter creates fqn constraints and MERGEs all five node labels through parameterized UNWIND batches of 500.</done>
</task>

<task type="auto">
  <name>Task 2: Relationships + write_repository_graph orchestration + idempotency proof</name>
  <files>backend/app/services/graph_writer.py, backend/tests/test_graph.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md, backend/app/services/ast_parser.py</read_first>
  <action>
    Add relationship MERGE query constants (module-level, fixed relationship types) to `backend/app/services/graph_writer.py`, each matching endpoints by fqn and MERGE-ing the edge: CONTAINS (Repository -> File), DEFINES (File -> Class and File -> Function), CALLS (Function -> Function, carrying a `resolved_via` property), IMPORTS (File -> Import), and EXTENDS (Class -> Class from a class's base-class fqn when present). Every relationship query is parameterized via `$rows` and matches nodes on their unique fqn.

    Define `def _build_relationship_rows(repo_url, parsed_files, call_edges) -> dict[str, list[dict]]`: CONTAINS from repo_fqn to each file fqn; DEFINES from each file fqn to each symbol fqn it defines; CALLS from each `(caller_fqn, callee_fqn)` in `call_edges`; IMPORTS from file fqn to each import fqn; EXTENDS from class fqn to base-class fqn where the parser captured a base.

    Define `async def write_repository_graph(driver, repo_url: str, parsed_files: list, call_edges: list) -> dict` as the module-level entry point ingest_repo calls: construct a `GraphWriter`, `await setup_constraints()`, build node rows and `_write_batch` each label, then build relationship rows and `_write_batch` each relationship type. Return a summary dict of counts `{nodes_written, relationships_written}` (used for progress/logging).

    Add integration tests to `backend/tests/test_graph.py`: `test_relationships_present` (after a write with a cross-file call edge, a CALLS relationship exists between the two Function nodes, and CONTAINS/DEFINES exist) and `test_idempotent_reingest` (call write_repository_graph twice with the same fixture; assert the total node count is identical after the second run — MERGE + fqn constraint make re-ingestion non-duplicating, INGEST-04/INGEST-05). Clean the database at the start of each test.
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_graph.py -x -q --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_graph.py -x -q` passes all node, relationship, and idempotency tests
    - A cross-file call in the fixture produces a CALLS relationship between the two Function nodes
    - Running write_repository_graph twice leaves the node count unchanged (idempotent)
    - CONTAINS, DEFINES, and IMPORTS relationships are present after a write
  </acceptance_criteria>
  <done>write_repository_graph writes the full node + relationship graph idempotently and returns write counts.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| parsed symbol data -> Cypher | Function/class/file names extracted from untrusted repo content are written into Neo4j |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-02-CYPHER | Tampering | GraphWriter MERGE queries | high | mitigate | All values pass through parameterized `$rows`; node labels and relationship types are fixed module-level constants, never interpolated from parsed data — no string concatenation (project constraint) |
| T-02-IDEM | Tampering | node MERGE + fqn constraint | medium | mitigate | Unique fqn constraints created before first write; MERGE makes re-ingestion idempotent, preventing duplicate/poisoned nodes |
| T-02-GRAPH-DOS | Denial of Service | _write_batch | low | mitigate | Writes chunked at 500 records per managed transaction; large graphs stream in bounded batches |
| T-02-SC | Tampering | neo4j driver dependency | high | mitigate | neo4j pin (>=5.28,<7) and audit handled in Plan 01; no install task here; execute_write-only avoids removed 6.x APIs |
</threat_model>

<verification>
- `cd backend && pytest tests/test_graph.py -x -q --tb=short` is green against a running Neo4j
- `python -c "from app.services.graph_writer import write_repository_graph, GraphWriter, BATCH_SIZE; assert BATCH_SIZE == 500"`
- Manual (Docker up): after ingesting a repo, Neo4j Browser shows Repository/File/Class/Function/Import nodes and CALLS/CONTAINS/DEFINES/IMPORTS edges
</verification>

<success_criteria>
- INGEST-04 (five node labels with fqn unique constraints), INGEST-05 (CONTAINS/CALLS/IMPORTS/DEPENDS_ON/EXTENDS/IMPLEMENTS relationship family), and INGEST-07 (constraints/indexes before first write; 500-record UNWIND batches) are demonstrated by passing integration tests
- Re-ingestion is proven idempotent; no HIGH threat left unmitigated
</success_criteria>

<artifacts_this_phase_produces>
New symbols created by this plan:
- `backend/app/services/graph_writer.py` — BATCH_SIZE, class GraphWriter, async def setup_constraints, async def _write_batch, def _build_node_rows, def _build_relationship_rows, async def write_repository_graph, and the fixed MERGE query constants
- `backend/tests/test_graph.py`
</artifacts_this_phase_produces>

<must_haves>
truths:
  - fqn uniqueness constraints exist for all five labels before any write
  - All five node labels are MERGEd with properties via parameterized UNWIND batches of 500
  - CONTAINS/DEFINES/CALLS/IMPORTS/EXTENDS relationships are created from parsed output and call edges
  - Re-ingesting the same repo does not duplicate nodes
artifacts:
  - backend/app/services/graph_writer.py
  - backend/tests/test_graph.py
</must_haves>

<output>
Create `.planning/phases/02-ingestion-pipeline/02-03-SUMMARY.md` when done. Record the node property schema per label, the relationship types and their endpoints, the fqn formats, and the write_repository_graph return contract.
</output>
