"""Graph query API — real Neo4j reads, Redis-cached, query_time_ms on every response.

All Cypher is parameterized (no string concatenation) and the router is
protected by the get_current_user dependency (AUTH-04: every /api/* route
requires a valid access token).

Tenant isolation: the underlying Neo4j graph is a single shared store (a
public repo's structure isn't secret, and duplicating it per-user would
waste storage for no real benefit), but every endpoint requires a `repo`
and verifies the caller has actually ingested it themselves (via their own
ingestion_jobs rows in Postgres) before running any Cypher. Queries also
constrain both ends of any traversal to the same repo's CONTAINS subtree —
this keeps results correct even if two repos happen to define same-named
symbols (e.g. two unrelated repos both having a "main.run").
"""

import json
import time
from typing import Awaitable, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.deps import get_current_user
from app.models.ingestion import IngestionJob, JobStatus
from app.models.user import User
from app.services.access import owned_repo_fqns
from app.services.graph_writer import repo_fqn_from_url

router = APIRouter(prefix="/api/graph", tags=["graph"], dependencies=[Depends(get_current_user)])

CACHE_TTL_SECONDS = 300


class DependenciesResponse(BaseModel):
    file: str
    depends_on_files: list[str]
    imports: list[str]
    query_time_ms: float


class CallerInfo(BaseModel):
    fqn: str
    file_path: str
    line: int


class CallersResponse(BaseModel):
    function: str
    callers: list[CallerInfo]
    query_time_ms: float


class HotspotNode(BaseModel):
    type: str
    id: str
    file_path: Optional[str]
    degree: int


class HotspotsResponse(BaseModel):
    hotspots: list[HotspotNode]
    query_time_ms: float


class OrphanFile(BaseModel):
    file: str
    language: str


class OrphansResponse(BaseModel):
    orphans: list[OrphanFile]
    query_time_ms: float


class RepoInfo(BaseModel):
    fqn: str
    name: str
    url: str


class ReposResponse(BaseModel):
    repos: list[RepoInfo]
    query_time_ms: float


class GraphNode(BaseModel):
    id: str
    type: str
    label: str
    file_path: Optional[str]
    degree: int


class GraphEdge(BaseModel):
    type: str
    source: str
    target: str


class FullGraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    query_time_ms: float


async def _get_or_compute(
    redis_client, cache_key: str, compute: Callable[[], Awaitable[dict]]
) -> tuple[dict, float]:
    start = time.monotonic()
    cached = await redis_client.get(cache_key)
    if cached is not None:
        return json.loads(cached), round((time.monotonic() - start) * 1000, 3)

    payload = await compute()
    await redis_client.set(cache_key, json.dumps(payload), ex=CACHE_TTL_SECONDS)
    return payload, round((time.monotonic() - start) * 1000, 3)


async def verify_repo_access(session_maker, owner_id: str, repo: str) -> None:
    if repo not in await owned_repo_fqns(session_maker, owner_id):
        raise HTTPException(
            status_code=404,
            detail="repo not found — you must ingest a repository yourself before querying it",
        )


@router.get("/dependencies", response_model=DependenciesResponse)
async def get_dependencies(
    file: str, repo: str, request: Request, user: User = Depends(get_current_user)
) -> DependenciesResponse:
    await verify_repo_access(request.app.state.session_maker, user.id, repo)
    driver = request.app.state.neo4j_driver

    async def compute() -> dict:
        async with driver.session(database="neo4j") as session:
            result = await session.run(
                """
                MATCH (repo:Repository {fqn: $repo})-[:CONTAINS]->(f:File {path: $file})
                OPTIONAL MATCH (f)-[:DEFINES]->(sym)-[:CALLS]->(target:Function)
                      <-[:DEFINES]-(depFile:File)<-[:CONTAINS]-(repo)
                WHERE depFile <> f
                WITH f, collect(DISTINCT depFile.path) AS called_files
                OPTIONAL MATCH (f)-[:IMPORTS]->(imp:Import)
                WITH f, called_files, collect(DISTINCT imp.name) AS imports
                RETURN called_files, imports
                """,
                repo=repo,
                file=file,
            )
            record = await result.single()
        return {
            "file": file,
            "depends_on_files": record["called_files"] if record else [],
            "imports": record["imports"] if record else [],
        }

    payload, query_time_ms = await _get_or_compute(
        request.app.state.redis_client, f"graph:dependencies:{repo}:{file}", compute
    )
    return DependenciesResponse(**payload, query_time_ms=query_time_ms)


@router.get("/callers", response_model=CallersResponse)
async def get_callers(
    function: str, repo: str, request: Request, user: User = Depends(get_current_user)
) -> CallersResponse:
    await verify_repo_access(request.app.state.session_maker, user.id, repo)
    driver = request.app.state.neo4j_driver

    async def compute() -> dict:
        async with driver.session(database="neo4j") as session:
            result = await session.run(
                """
                MATCH (repo:Repository {fqn: $repo})-[:CONTAINS]->(:File)-[:DEFINES]->(target:Function {fqn: $fqn})
                MATCH (repo)-[:CONTAINS]->(:File)-[:DEFINES]->(caller:Function)-[:CALLS]->(target)
                RETURN DISTINCT caller.fqn AS fqn, caller.file_path AS file_path, caller.line AS line
                """,
                repo=repo,
                fqn=function,
            )
            records = [r async for r in result]
        return {
            "function": function,
            "callers": [
                {"fqn": r["fqn"], "file_path": r["file_path"], "line": r["line"]} for r in records
            ],
        }

    payload, query_time_ms = await _get_or_compute(
        request.app.state.redis_client, f"graph:callers:{repo}:{function}", compute
    )
    return CallersResponse(**payload, query_time_ms=query_time_ms)


@router.get("/hotspots", response_model=HotspotsResponse)
async def get_hotspots(
    repo: str, request: Request, user: User = Depends(get_current_user), limit: int = 10
) -> HotspotsResponse:
    await verify_repo_access(request.app.state.session_maker, user.id, repo)
    driver = request.app.state.neo4j_driver

    async def compute() -> dict:
        async with driver.session(database="neo4j") as session:
            result = await session.run(
                """
                MATCH (repo:Repository {fqn: $repo})
                OPTIONAL MATCH (repo)-[:CONTAINS]->(f:File)
                OPTIONAL MATCH (f)-[:DEFINES]->(sym)
                WITH [x IN collect(DISTINCT f) WHERE x IS NOT NULL]
                     + [x IN collect(DISTINCT sym) WHERE x IS NOT NULL] AS nodes
                UNWIND nodes AS n
                WITH n, COUNT { (n)--() } AS degree
                RETURN labels(n)[0] AS type, coalesce(n.fqn, n.path) AS id, n.file_path AS file_path, degree
                ORDER BY degree DESC
                LIMIT $limit
                """,
                repo=repo,
                limit=limit,
            )
            records = [r async for r in result]
        return {
            "hotspots": [
                {"type": r["type"], "id": r["id"], "file_path": r["file_path"], "degree": r["degree"]}
                for r in records
            ]
        }

    payload, query_time_ms = await _get_or_compute(
        request.app.state.redis_client, f"graph:hotspots:{repo}:{limit}", compute
    )
    return HotspotsResponse(**payload, query_time_ms=query_time_ms)


@router.get("/orphans", response_model=OrphansResponse)
async def get_orphans(
    repo: str, request: Request, user: User = Depends(get_current_user)
) -> OrphansResponse:
    await verify_repo_access(request.app.state.session_maker, user.id, repo)
    driver = request.app.state.neo4j_driver

    async def compute() -> dict:
        async with driver.session(database="neo4j") as session:
            result = await session.run(
                """
                MATCH (repo:Repository {fqn: $repo})-[:CONTAINS]->(f:File)
                OPTIONAL MATCH (f)-[:DEFINES]->(sym:Function)<-[:CALLS]-(caller:Function)
                      <-[:DEFINES]-(:File)<-[:CONTAINS]-(repo)
                WITH f, count(caller) AS callers
                WHERE callers = 0
                RETURN f.path AS file, f.language AS language
                ORDER BY f.path
                """,
                repo=repo,
            )
            records = [r async for r in result]
        return {"orphans": [{"file": r["file"], "language": r["language"]} for r in records]}

    payload, query_time_ms = await _get_or_compute(
        request.app.state.redis_client, f"graph:orphans:{repo}", compute
    )
    return OrphansResponse(**payload, query_time_ms=query_time_ms)


@router.get("/repos", response_model=ReposResponse)
async def get_repos(request: Request, user: User = Depends(get_current_user)) -> ReposResponse:
    session_maker = request.app.state.session_maker

    async def compute() -> dict:
        async with session_maker() as session:
            result = await session.execute(
                select(IngestionJob.github_url)
                .where(
                    IngestionJob.owner_id == user.id,
                    IngestionJob.status == JobStatus.complete.value,
                )
                .distinct()
            )
            urls = [row[0] for row in result.all()]

        repos = []
        for url in urls:
            fqn = repo_fqn_from_url(url)
            repos.append({"fqn": fqn, "name": fqn.rsplit("/", 1)[-1], "url": url})
        repos.sort(key=lambda r: r["name"])
        return {"repos": repos}

    payload, query_time_ms = await _get_or_compute(
        request.app.state.redis_client, f"graph:repos:{user.id}", compute
    )
    return ReposResponse(**payload, query_time_ms=query_time_ms)


@router.get("/full", response_model=FullGraphResponse)
async def get_full_graph(
    repo: str, request: Request, user: User = Depends(get_current_user)
) -> FullGraphResponse:
    await verify_repo_access(request.app.state.session_maker, user.id, repo)
    driver = request.app.state.neo4j_driver

    async def compute() -> dict:
        async with driver.session(database="neo4j") as session:
            node_result = await session.run(
                """
                MATCH (repo:Repository {fqn: $repo})
                OPTIONAL MATCH (repo)-[:CONTAINS]->(f:File)
                OPTIONAL MATCH (f)-[:DEFINES]->(sym)
                OPTIONAL MATCH (f)-[:IMPORTS]->(imp:Import)
                WITH repo,
                     [x IN collect(DISTINCT f) WHERE x IS NOT NULL] AS files,
                     [x IN collect(DISTINCT sym) WHERE x IS NOT NULL] AS syms,
                     [x IN collect(DISTINCT imp) WHERE x IS NOT NULL] AS imports
                UNWIND ([repo] + files + syms + imports) AS n
                RETURN DISTINCT labels(n)[0] AS type, n.fqn AS id,
                       coalesce(n.name, n.path, n.url) AS label,
                       n.file_path AS file_path, COUNT { (n)--() } AS degree
                """,
                repo=repo,
            )
            node_records = [r async for r in node_result]

            edge_result = await session.run(
                """
                MATCH (repo:Repository {fqn: $repo})
                OPTIONAL MATCH (repo)-[:CONTAINS]->(f:File)
                OPTIONAL MATCH (f)-[:DEFINES]->(sym)
                OPTIONAL MATCH (f)-[:IMPORTS]->(imp:Import)
                WITH repo,
                     [x IN collect(DISTINCT f) WHERE x IS NOT NULL] AS files,
                     [x IN collect(DISTINCT sym) WHERE x IS NOT NULL] AS syms,
                     [x IN collect(DISTINCT imp) WHERE x IS NOT NULL] AS imports
                WITH [repo] + files + syms + imports AS nodes
                UNWIND nodes AS a
                MATCH (a)-[r]->(b)
                WHERE b IN nodes
                RETURN DISTINCT type(r) AS rel_type, a.fqn AS source, b.fqn AS target
                """,
                repo=repo,
            )
            edge_records = [r async for r in edge_result]

        return {
            "nodes": [
                {
                    "id": r["id"],
                    "type": r["type"],
                    "label": r["label"],
                    "file_path": r["file_path"],
                    "degree": r["degree"],
                }
                for r in node_records
            ],
            "edges": [
                {"type": r["rel_type"], "source": r["source"], "target": r["target"]}
                for r in edge_records
            ],
        }

    payload, query_time_ms = await _get_or_compute(
        request.app.state.redis_client, f"graph:full:{repo}", compute
    )
    return FullGraphResponse(**payload, query_time_ms=query_time_ms)
