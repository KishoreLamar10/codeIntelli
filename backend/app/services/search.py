"""Hybrid semantic code search: pgvector HNSW cosine similarity + Neo4j
graph-degree proximity, merged via Reciprocal Rank Fusion.

RRF (not raw score addition — project constraint): cosine distance (0-2) and
graph degree (unbounded integer) live on incompatible scales, so summing them
directly would be meaningless. RRF normalizes by rank instead: score =
sum(1 / (60 + rank)) across the two ranked lists.
"""

import logging
from pathlib import Path
from typing import Optional

import voyageai
from neo4j import AsyncDriver
from sqlalchemy import select

from app.models.ingestion import IngestionJob, JobStatus
from app.services.embedding_writer import EMBED_DIM, EMBED_MODEL, CodeEmbedding
from app.services.graph_writer import repo_fqn_from_url

logger = logging.getLogger(__name__)

CANDIDATE_POOL_SIZE = 50
RRF_K = 60
MIN_SIMILARITY = 0.4


def _name_from_fqn(fqn: str) -> str:
    return fqn.rsplit(".", 1)[-1].rsplit("/", 1)[-1]


def _snippet_from_chunk(chunk_text: str) -> str:
    lines = chunk_text.split("\n", 2)
    return lines[2] if len(lines) > 2 else chunk_text


async def _job_ids_for_owner_repo(
    session_maker, owner_id: str, repo_fqn: Optional[str]
) -> Optional[list[str]]:
    """None means "no repo restriction" (still owner-scoped via the column
    filter in search_code). A repo_fqn narrows to that repo's job ids among
    ones this owner actually completed themselves."""
    if repo_fqn is None:
        return None
    async with session_maker() as session:
        result = await session.execute(
            select(IngestionJob.id, IngestionJob.github_url).where(
                IngestionJob.owner_id == owner_id, IngestionJob.status == JobStatus.complete.value
            )
        )
        return [job_id for job_id, url in result.all() if repo_fqn_from_url(url) == repo_fqn]


async def search_code(
    session_maker,
    neo4j_driver: AsyncDriver,
    voyage_api_key: Optional[str],
    query: str,
    owner_id: str,
    repo: Optional[str],
    limit: int = 10,
) -> list[dict]:
    if not voyage_api_key:
        raise ValueError("VOYAGE_API_KEY is not configured on the server")

    # Always scoped to this owner's own embeddings — repo, when given, only
    # narrows further. Search must never see another user's ingested code.
    job_ids = await _job_ids_for_owner_repo(session_maker, owner_id, repo)
    if repo is not None and not job_ids:
        return []

    client = voyageai.AsyncClient(api_key=voyage_api_key)
    embed_result = await client.embed(
        texts=[query], model=EMBED_MODEL, input_type="query", output_dimension=EMBED_DIM
    )
    query_vector = embed_result.embeddings[0]

    async with session_maker() as session:
        stmt = select(
            CodeEmbedding,
            CodeEmbedding.embedding.cosine_distance(query_vector).label("distance"),
        ).where(CodeEmbedding.owner_id == owner_id)
        if job_ids is not None:
            stmt = stmt.where(CodeEmbedding.job_id.in_(job_ids))
        stmt = stmt.order_by("distance").limit(CANDIDATE_POOL_SIZE)
        rows = (await session.execute(stmt)).all()

    if not rows:
        return []

    # pgvector KNN always returns the K nearest neighbors regardless of how
    # dissimilar they actually are — without a floor, an unrelated query
    # would still get "results" that are really just noise. Below this
    # cosine-similarity floor, a candidate isn't a real semantic match.
    candidates = [(row[0], row[1]) for row in rows if (1 - row[1]) >= MIN_SIMILARITY]
    if not candidates:
        return []
    vector_rank = {c.fqn: i for i, (c, _distance) in enumerate(candidates)}

    fqns = [c.fqn for c, _ in candidates]
    async with neo4j_driver.session(database="neo4j") as session:
        result = await session.run(
            "MATCH (n) WHERE n.fqn IN $fqns RETURN n.fqn AS fqn, COUNT { (n)--() } AS degree",
            fqns=fqns,
        )
        degree_map = {r["fqn"]: r["degree"] async for r in result}

    graph_ranked = sorted(fqns, key=lambda f: degree_map.get(f, 0), reverse=True)
    graph_rank = {f: i for i, f in enumerate(graph_ranked)}

    scored = []
    for c, distance in candidates:
        rrf_score = 1.0 / (RRF_K + vector_rank[c.fqn]) + 1.0 / (RRF_K + graph_rank[c.fqn])
        scored.append((c, distance, rrf_score))
    scored.sort(key=lambda item: item[2], reverse=True)

    results = []
    for c, distance, rrf_score in scored[:limit]:
        results.append(
            {
                "fqn": c.fqn,
                "name": _name_from_fqn(c.fqn),
                "file_path": c.file_path,
                "snippet": _snippet_from_chunk(c.chunk_text),
                "language": Path(c.file_path).suffix.lstrip("."),
                "relevance_score": round(rrf_score, 6),
                "similarity": round(1 - distance, 4),
            }
        )

    if results:
        logger.info(
            "search_query query=%r repo=%s top_result=%s relevance=%.6f",
            query,
            repo,
            results[0]["fqn"],
            results[0]["relevance_score"],
        )
    else:
        logger.info("search_query query=%r repo=%s no_results", query, repo)

    return results
