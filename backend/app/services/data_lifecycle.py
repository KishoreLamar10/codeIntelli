"""Real data deletion: remove a user's own repo data, or their whole account.

Neo4j is a shared store keyed by repo_fqn (see access.py) — deleting one
owner's ingestion_jobs/code_embeddings rows never touches Neo4j unless that
was the *last* owner of that repo, in which case the now-fully-orphaned
Repository subgraph is cleaned up too so deleted data doesn't linger forever.
"""

import logging

from neo4j import AsyncDriver
from sqlalchemy import delete, select

from app.models.ingestion import IngestionJob
from app.models.user import User
from app.services.embedding_writer import CodeEmbedding
from app.services.graph_writer import repo_fqn_from_url

logger = logging.getLogger(__name__)


async def _all_owned_repo_fqns(session_maker) -> set[str]:
    async with session_maker() as session:
        result = await session.execute(select(IngestionJob.github_url))
        return {repo_fqn_from_url(url) for (url,) in result.all()}


async def _cleanup_orphaned_neo4j_repos(session_maker, neo4j_driver: AsyncDriver, candidates: set[str]) -> list[str]:
    if not candidates:
        return []
    still_owned = await _all_owned_repo_fqns(session_maker)
    orphaned = candidates - still_owned
    if not orphaned:
        return []

    async with neo4j_driver.session(database="neo4j") as session:
        for repo_fqn in orphaned:
            await session.run(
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
                UNWIND nodes AS n
                DETACH DELETE n
                """,
                repo=repo_fqn,
            )
    logger.info("neo4j_repo_cleanup orphaned_repos=%s", list(orphaned))
    return list(orphaned)


async def delete_owned_repo(session_maker, neo4j_driver: AsyncDriver, owner_id: str, repo_fqn: str) -> bool:
    """Deletes this owner's ingestion_jobs + code_embeddings for repo_fqn.
    Returns False if the owner never actually ingested that repo (nothing to delete)."""
    async with session_maker() as session:
        result = await session.execute(
            select(IngestionJob.id, IngestionJob.github_url).where(IngestionJob.owner_id == owner_id)
        )
        matching_job_ids = [
            job_id for job_id, url in result.all() if repo_fqn_from_url(url) == repo_fqn
        ]
        if not matching_job_ids:
            return False

        await session.execute(
            delete(CodeEmbedding).where(
                CodeEmbedding.owner_id == owner_id, CodeEmbedding.job_id.in_(matching_job_ids)
            )
        )
        await session.execute(delete(IngestionJob).where(IngestionJob.id.in_(matching_job_ids)))
        await session.commit()

    await _cleanup_orphaned_neo4j_repos(session_maker, neo4j_driver, {repo_fqn})
    logger.info("repo_deleted owner_id=%s repo=%s", owner_id, repo_fqn)
    return True


async def delete_account(session_maker, neo4j_driver: AsyncDriver, owner_id: str) -> None:
    async with session_maker() as session:
        result = await session.execute(
            select(IngestionJob.github_url).where(IngestionJob.owner_id == owner_id).distinct()
        )
        owned_before = {repo_fqn_from_url(url) for (url,) in result.all()}

        await session.execute(delete(CodeEmbedding).where(CodeEmbedding.owner_id == owner_id))
        await session.execute(delete(IngestionJob).where(IngestionJob.owner_id == owner_id))
        await session.commit()

    await _cleanup_orphaned_neo4j_repos(session_maker, neo4j_driver, owned_before)

    async with session_maker() as session:
        async with session.begin():
            await session.execute(delete(User).where(User.id == owner_id))

    logger.info("account_deleted owner_id=%s", owner_id)
