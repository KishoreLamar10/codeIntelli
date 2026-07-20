---
phase: 02-ingestion-pipeline
plan: 02
type: execute
wave: 1
depends_on: []
files_modified:
  - backend/app/services/__init__.py
  - backend/app/services/ast_parser.py
  - backend/tests/test_parser.py
autonomous: true
requirements: [INGEST-02, INGEST-03, INGEST-06]

must_haves:
  truths:
    - "ASTParser parses Python, JavaScript, JSX, TypeScript, TSX, and Java source via tree-sitter S-expression queries with zero regex-based extraction"
    - "Every extracted function and class symbol receives a fully-qualified name following the per-language convention"
    - "Files whose root node reports has_error are flagged and skipped, never crashing the run"
    - "parse_repository performs a two-pass walk: pass 1 collects a global fqn map, pass 2 resolves call targets to (caller_fqn, callee_fqn) edges and skips unresolvable calls"
  artifacts:
    - backend/app/services/ast_parser.py
    - backend/tests/test_parser.py
  key_links:
    - "TypeScript uses language_typescript() for .ts and language_tsx() for .tsx — never a bare language() attribute"
    - "parse_repository returns the ParsedFile list, the fqn map, and the resolved call edges consumed by the graph writer (Plan 03) and embedding writer (Plan 04)"
---

<objective>
Build the AST extraction core: a tree-sitter multi-language parser that turns a cloned repository into structured `ParsedFile`/`SymbolInfo` records, and the two-pass fully-qualified-name (FQN) collection + cross-file CALLS resolution algorithm that is the technical heart of Phase 2.

Purpose: The graph writer (Plan 03) and embedding writer (Plan 04) both consume the output of `parse_repository`. Getting the data contract and the two-pass algorithm right here prevents a rewrite. This is the one piece of genuinely custom logic in the phase — everything else is library integration.
Output: `parse_repository(repo_path)` returns the parsed files, a global FQN map, and resolved call edges for four languages, tolerant of syntax errors and unresolvable calls.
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
</context>

<tasks>

<task type="auto">
  <name>Task 1: tree-sitter language registry + per-file extraction (SymbolInfo, ParsedFile, ASTParser)</name>
  <files>backend/app/services/__init__.py, backend/app/services/ast_parser.py, backend/tests/test_parser.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md, .claude/CLAUDE.md</read_first>
  <action>
    Create empty `backend/app/services/__init__.py`.

    In `backend/app/services/ast_parser.py` import the grammars with `import tree_sitter_python as tspy`, `import tree_sitter_javascript as tsjs`, `import tree_sitter_typescript as tsts`, `import tree_sitter_java as tsjava`, and `from tree_sitter import Language, Parser`. Build a module-level `LANGUAGES` dict mapping extensions to `Language(...)` instances using the capsule API ONLY: `.py -> Language(tspy.language())`, `.js`/`.jsx -> Language(tsjs.language())`, `.ts -> Language(tsts.language_typescript())`, `.tsx -> Language(tsts.language_tsx())`, `.java -> Language(tsjava.language())`. The standard-library regular-expression module must not be imported or used for extraction; all structure comes from tree-sitter queries (project constraint: AST parsing only).

    Define `@dataclass class SymbolInfo` with fields: `fqn: str`, `file_path: str`, `node_type: Literal["function","class","method"]`, `start_line: int`, `parent_fqn: Optional[str] = None`, `source_snippet: str = ""` (first 512 chars of the node body, used later for embeddings), `call_targets: list[str] = field(default_factory=list)`.

    Define `@dataclass class ParsedFile` with fields: `path: str` (relative to repo root), `language: str`, `module_fqn: str`, `symbols: list[SymbolInfo] = field(default_factory=list)`, `imports: list[str] = field(default_factory=list)`, `has_error: bool = False`.

    Define `class ASTParser`. In `__init__` build `self.parsers = {ext: Parser(lang) for ext, lang in LANGUAGES.items()}` and hold per-language compiled S-expression queries (functions, classes, imports, calls). Provide language-specific queries: Python uses `function_definition`/`class_definition`/`import_statement`/`import_from_statement`/`call`; JS/TS use `function_declaration`/`method_definition`/`class_declaration`/`import_statement`/`call_expression`; Java uses `method_declaration`/`class_declaration`/`import_declaration`/`method_invocation` (per research assumption A8 — verify Java node names against the installed grammar and adjust if the query compile fails). Use `Language.query(...).captures(root_node)` and treat the result as a dict keyed by capture name (tree-sitter 0.25 returns a dict, not a list — research Pitfall 1).

    Define `def parse_file(self, path: Path, repo_root: Path, source: bytes) -> Optional[ParsedFile]`: return None for unknown extensions or files larger than 1MB; run the parser; set `has_error = tree.root_node.has_error` and continue anyway (never raise — research anti-pattern); compute `module_fqn` via `_module_fqn(path, repo_root, language)`; extract classes and functions into SymbolInfo records (methods get `parent_fqn` set to their class fqn and `node_type="method"`); capture each symbol's raw call target text into `call_targets`; capture file-level `imports`. Assign `fqn` per the convention: Python `{module_fqn}.{name}` (methods `{module_fqn}.{ClassName}.{method}`), JS/TS `{module_path_no_ext}/{name}`, Java `{package}.{ClassName}.{method}`.

    Add helper `def _module_fqn(path, repo_root, language) -> str` implementing the per-language module path rule (Python: dotted path of the relative file minus `.py`; JS/TS: relative path minus extension; Java: package derived from the `package` declaration if present, else the relative dir).

    Create `backend/tests/test_parser.py` (synchronous tests — tree-sitter parsing is sync, so no asyncio needed). Cover: `test_python_functions_and_classes` (a Python source string yields a class symbol and a function symbol, each with a non-empty fqn and correct node_type), `test_method_fqn_includes_class` (a method's fqn contains its class name and parent_fqn is set), `test_typescript_variants_load` (parsing a `.ts` and a `.tsx` source both succeed — proves language_typescript/language_tsx wiring, guards research Pitfall 7), `test_java_method_declaration` (a Java class with a method yields a method symbol), `test_syntax_error_is_flagged_not_raised` (malformed source returns a ParsedFile with has_error True and does not raise), and `test_every_symbol_has_fqn` (no symbol has an empty fqn).
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_parser.py -x -q --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_parser.py -x -q` passes with at least 6 tests
    - Parsing `.ts` and `.tsx` sources both succeed (no AttributeError about a missing `language` attribute)
    - A file with a syntax error yields `ParsedFile.has_error is True` and raises nothing
    - `grep -vE '^\s*#' backend/app/services/ast_parser.py | grep -c 'import re'` returns 0 (no standard-library regex extraction) <!-- planner-discipline-allow: import re -->
    - Every SymbolInfo produced in the tests has a non-empty `fqn`
  </acceptance_criteria>
  <done>ASTParser extracts functions, classes, methods, imports, and call targets for all four languages via tree-sitter queries, assigns FQNs, and degrades gracefully on syntax errors.</done>
</task>

<task type="auto">
  <name>Task 2: parse_repository — two-pass FQN collection and cross-file CALLS resolution</name>
  <files>backend/app/services/ast_parser.py, backend/tests/test_parser.py</files>
  <read_first>.planning/phases/02-ingestion-pipeline/02-RESEARCH.md</read_first>
  <action>
    Append to `backend/app/services/ast_parser.py` the two-pass driver.

    Define `async def parse_repository(repo_path: Path) -> tuple[list[ParsedFile], dict[str, SymbolInfo], list[tuple[str, str]]]`. It walks the repo tree (skip `.git`, `node_modules`, `dist`, `build`, `__pycache__`, and any non-source extension), and for each candidate file offloads the CPU-bound `ASTParser.parse_file` call via `await asyncio.get_running_loop().run_in_executor(None, ...)` so the worker event loop is not blocked. Collect the resulting `ParsedFile` objects (drop None results).

    Pass 1 — collect: build `fqn_map: dict[str, SymbolInfo]` keyed by every symbol's fqn across all files (a module-level `collect_fqns(parsed_files) -> dict` helper).

    Pass 2 — resolve: build `edges: list[tuple[str, str]]` of (caller_fqn, callee_fqn) using a module-level `resolve_calls(parsed_files, fqn_map) -> list` helper and a `resolve_call(raw, caller, file, fqn_map) -> Optional[str]` strategy chain: (1) local — `{file.module_fqn}.{raw}` in fqn_map; (2) imported — an entry in `file.imports` ending with `.{raw}` that exists in fqn_map; (3) unresolvable — log at DEBUG with `reason="unresolvable"` and return None (never raise — research anti-pattern; ~20-30% of calls are externals/dynamic). Only append an edge when a candidate resolves.

    Return `(parsed_files, fqn_map, edges)`. Expected resolution accuracy per research: ~70-80% Python, ~50-65% JS/TS, ~80-85% Java — accuracy is best-effort, not a gate.

    Add tests to `backend/tests/test_parser.py`: `test_two_pass_collects_all_fqns` (fqn_map contains every symbol from a two-file fixture) and `test_cross_file_call_resolved` (file A defines `helper`, file B imports and calls `helper`; after parse_repository the edges list contains the (B-caller-fqn, A-helper-fqn) pair — this is the INGEST-06 cross-file resolution proof). Use `pytest.mark.asyncio` on the async tests, or write a small sync wrapper via `asyncio.run` so the file can stay config-light. Build the two-file fixture by writing sources into a `tmp_path` repo so parse_repository walks a real tree.
  </action>
  <verify>
    <automated>cd backend && pytest tests/test_parser.py::test_cross_file_call_resolved -x -q --tb=short</automated>
  </verify>
  <acceptance_criteria>
    - `pytest tests/test_parser.py -x -q` passes including the two-pass tests
    - `parse_repository` returns a 3-tuple `(list[ParsedFile], dict, list[tuple])`
    - The cross-file CALLS test produces at least one resolved (caller_fqn, callee_fqn) edge whose callee is the function defined in the other file
    - Unresolvable calls do not raise and do not appear as edges
  </acceptance_criteria>
  <done>parse_repository runs the two-pass algorithm end to end, producing a global FQN map and best-effort cross-file call edges without ever failing on parse or resolution errors.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| cloned repo file content -> parser | Untrusted source files (arbitrary size, encoding, and syntax) are read and parsed |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-02-PARSE-DOS | Denial of Service | parse_file / parse_repository | medium | mitigate | Skip files >1MB and non-source extensions; skip `.git`/`node_modules`/`dist`/`build`; parsing runs inside the ARQ worker off the request path |
| T-02-PARSE-ERR | Tampering | parse_file has_error handling | low | mitigate | Malformed/hostile source yields a partial AST flagged has_error and is skipped; never crashes ingestion |
| T-02-PARSE-BIN | Tampering | extension allowlist | low | mitigate | Only known source extensions are parsed; binary/unknown files are ignored |
| T-02-SC | Tampering | tree-sitter grammar packages | high | mitigate | Grammars added to requirements.txt and audited in Plan 01 (RESEARCH.md Package Legitimacy Audit — official tree-sitter org packages); no install task in this plan |
</threat_model>

<verification>
- `cd backend && pytest tests/test_parser.py -x -q --tb=short` is green
- `python -c "from app.services.ast_parser import parse_repository, ASTParser, SymbolInfo, ParsedFile"` imports cleanly
- Manual: parse a small real multi-language repo and eyeball that functions/classes/imports and at least one cross-file CALLS edge are produced
</verification>

<success_criteria>
- INGEST-02 (four-language tree-sitter parsing, no regex), INGEST-03 (functions/classes/imports/call targets captured), and INGEST-06 (two-pass FQN collection + CALLS resolution) are demonstrated by passing tests
- The parse output contract (ParsedFile list, fqn map, call edges) is stable and documented for Plans 03 and 04
</success_criteria>

<artifacts_this_phase_produces>
New symbols created by this plan:
- `backend/app/services/__init__.py`
- `backend/app/services/ast_parser.py` — LANGUAGES, class ASTParser, dataclass SymbolInfo, dataclass ParsedFile, def parse_file, def _module_fqn, def collect_fqns, def resolve_calls, def resolve_call, async def parse_repository
- `backend/tests/test_parser.py`
</artifacts_this_phase_produces>

<must_haves>
truths:
  - ASTParser extracts symbols and call targets for Python/JS/JSX/TS/TSX/Java via tree-sitter queries only
  - Every function/class/method symbol has a non-empty language-appropriate fqn
  - Syntax-error files are flagged and skipped, never raised
  - parse_repository runs pass-1 collect + pass-2 resolve and returns files, fqn map, and cross-file call edges
artifacts:
  - backend/app/services/ast_parser.py
  - backend/tests/test_parser.py
</must_haves>

<output>
Create `.planning/phases/02-ingestion-pipeline/02-02-SUMMARY.md` when done. Document the SymbolInfo/ParsedFile field contract, the FQN convention per language, and the exact return shape of parse_repository so the graph writer and embedding writer consume it without guessing.
</output>
