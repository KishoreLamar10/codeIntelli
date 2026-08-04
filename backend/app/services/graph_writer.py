"""Neo4j property graph writer — parameterized UNWIND batches, idempotent MERGE.

write_repository_graph(driver, repo_url, parsed_files, call_edges) is the
entry point ingest_repo calls during the graphing stage. Node labels and
relationship types are fixed module-level Cypher constants — never built
from parsed data (no string concatenation, project constraint).
"""

import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

from neo4j import AsyncDriver

from app.services.ast_parser import ParsedFile

logger = logging.getLogger(__name__)

BATCH_SIZE = 500

CONSTRAINTS = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Repository) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:File) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Class) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Function) REQUIRE n.fqn IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Import) REQUIRE n.fqn IS UNIQUE",
]

MERGE_REPOSITORY = "UNWIND $rows AS row MERGE (n:Repository {fqn: row.fqn}) SET n += row.props"
MERGE_FILE = "UNWIND $rows AS row MERGE (n:File {fqn: row.fqn}) SET n += row.props"
MERGE_CLASS = "UNWIND $rows AS row MERGE (n:Class {fqn: row.fqn}) SET n += row.props"
MERGE_FUNCTION = "UNWIND $rows AS row MERGE (n:Function {fqn: row.fqn}) SET n += row.props"
MERGE_IMPORT = "UNWIND $rows AS row MERGE (n:Import {fqn: row.fqn}) SET n += row.props"

NODE_QUERIES = {
    "Repository": MERGE_REPOSITORY,
    "File": MERGE_FILE,
    "Class": MERGE_CLASS,
    "Function": MERGE_FUNCTION,
    "Import": MERGE_IMPORT,
}

MERGE_CONTAINS = (
    "UNWIND $rows AS row "
    "MATCH (repo:Repository {fqn: row.from_fqn}) "
    "MATCH (file:File {fqn: row.to_fqn}) "
    "MERGE (repo)-[r:CONTAINS]->(file)"
)
MERGE_DEFINES = (
    "UNWIND $rows AS row "
    "MATCH (file:File {fqn: row.from_fqn}) "
    "MATCH (sym {fqn: row.to_fqn}) "
    "MERGE (file)-[r:DEFINES]->(sym)"
)
MERGE_CALLS = (
    "UNWIND $rows AS row "
    "MATCH (caller:Function {fqn: row.from_fqn}) "
    "MATCH (callee:Function {fqn: row.to_fqn}) "
    "MERGE (caller)-[r:CALLS]->(callee) "
    "SET r.resolved_via = row.resolved_via"
)
MERGE_IMPORTS = (
    "UNWIND $rows AS row "
    "MATCH (file:File {fqn: row.from_fqn}) "
    "MATCH (imp:Import {fqn: row.to_fqn}) "
    "MERGE (file)-[r:IMPORTS]->(imp)"
)
MERGE_EXTENDS = (
    "UNWIND $rows AS row "
    "MATCH (sub:Class {fqn: row.from_fqn}) "
    "MATCH (base:Class {fqn: row.to_fqn}) "
    "MERGE (sub)-[r:EXTENDS]->(base)"
)

RELATIONSHIP_QUERIES = {
    "CONTAINS": MERGE_CONTAINS,
    "DEFINES": MERGE_DEFINES,
    "CALLS": MERGE_CALLS,
    "IMPORTS": MERGE_IMPORTS,
    "EXTENDS": MERGE_EXTENDS,
}


def repo_fqn_from_url(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    path = parsed.path.strip("/").removesuffix(".git")
    return f"github.com/{path}"


class GraphWriter:
    def __init__(self, driver: AsyncDriver) -> None:
        self.driver = driver

    async def setup_constraints(self) -> None:
        async with self.driver.session(database="neo4j") as session:
            for constraint in CONSTRAINTS:
                await session.execute_write(lambda tx, q=constraint: tx.run(q))

    async def _write_batch(self, query: str, rows: list[dict]) -> None:
        if not rows:
            return
        async with self.driver.session(database="neo4j") as session:
            for i in range(0, len(rows), BATCH_SIZE):
                chunk = rows[i : i + BATCH_SIZE]
                await session.execute_write(lambda tx, b=chunk: tx.run(query, rows=b))


def _build_node_rows(repo_url: str, parsed_files: list[ParsedFile]) -> dict[str, list[dict]]:
    repo_fqn = repo_fqn_from_url(repo_url)
    rows: dict[str, list[dict]] = {"Repository": [], "File": [], "Class": [], "Function": [], "Import": []}

    rows["Repository"].append(
        {
            "fqn": repo_fqn,
            "props": {
                "url": repo_url,
                "name": repo_fqn.rsplit("/", 1)[-1],
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            },
        }
    )

    for pf in parsed_files:
        file_fqn = f"{repo_fqn}::{pf.path}"
        rows["File"].append(
            {
                "fqn": file_fqn,
                "props": {
                    "path": pf.path,
                    "language": pf.language,
                    "line_count": pf.line_count,
                },
            }
        )

        for sym in pf.symbols:
            if sym.node_type == "class":
                rows["Class"].append(
                    {
                        "fqn": sym.fqn,
                        "props": {
                            "name": sym.fqn.rsplit(".", 1)[-1].rsplit("/", 1)[-1],
                            "file_path": pf.path,
                            "line": sym.start_line,
                            "language": pf.language,
                        },
                    }
                )
            else:
                rows["Function"].append(
                    {
                        "fqn": sym.fqn,
                        "props": {
                            "name": sym.fqn.rsplit(".", 1)[-1].rsplit("/", 1)[-1],
                            "file_path": pf.path,
                            "line": sym.start_line,
                            "language": pf.language,
                            "is_method": sym.node_type == "method",
                        },
                    }
                )

        for imp in pf.imports:
            import_fqn = f"{file_fqn}::import::{imp}"
            rows["Import"].append(
                {
                    "fqn": import_fqn,
                    "props": {"name": imp, "imported_from": pf.path},
                }
            )

    return rows


def _build_relationship_rows(
    repo_url: str, parsed_files: list[ParsedFile], call_edges: list[tuple[str, str]]
) -> dict[str, list[dict]]:
    repo_fqn = repo_fqn_from_url(repo_url)
    rows: dict[str, list[dict]] = {
        "CONTAINS": [],
        "DEFINES": [],
        "CALLS": [],
        "IMPORTS": [],
        "EXTENDS": [],
    }

    for pf in parsed_files:
        file_fqn = f"{repo_fqn}::{pf.path}"
        rows["CONTAINS"].append({"from_fqn": repo_fqn, "to_fqn": file_fqn})

        for sym in pf.symbols:
            rows["DEFINES"].append({"from_fqn": file_fqn, "to_fqn": sym.fqn})

        for imp in pf.imports:
            import_fqn = f"{file_fqn}::import::{imp}"
            rows["IMPORTS"].append({"from_fqn": file_fqn, "to_fqn": import_fqn})

    for caller_fqn, callee_fqn in call_edges:
        rows["CALLS"].append({"from_fqn": caller_fqn, "to_fqn": callee_fqn, "resolved_via": "fqn_map"})

    return rows


async def write_repository_graph(
    driver: AsyncDriver, repo_url: str, parsed_files: list[ParsedFile], call_edges: list[tuple[str, str]]
) -> dict:
    writer = GraphWriter(driver)
    await writer.setup_constraints()

    node_rows = _build_node_rows(repo_url, parsed_files)
    nodes_written = 0
    for label, query in NODE_QUERIES.items():
        await writer._write_batch(query, node_rows[label])
        nodes_written += len(node_rows[label])

    rel_rows = _build_relationship_rows(repo_url, parsed_files, call_edges)
    relationships_written = 0
    for rel_type, query in RELATIONSHIP_QUERIES.items():
        await writer._write_batch(query, rel_rows[rel_type])
        relationships_written += len(rel_rows[rel_type])

    logger.info(
        "graph_write_complete repo=%s nodes=%s relationships=%s",
        repo_url,
        nodes_written,
        relationships_written,
    )
    return {"nodes_written": nodes_written, "relationships_written": relationships_written}
