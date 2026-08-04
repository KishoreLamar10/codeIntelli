"""Shared per-user repo access control.

The Neo4j graph and pgvector embeddings are populated from public GitHub
repos, so the underlying data isn't itself secret — but a user should only
be able to query/search/review repos *they* actually ingested. Ownership is
tracked in Postgres via ingestion_jobs.owner_id, not duplicated into Neo4j.
"""

from sqlalchemy import select

from app.models.ingestion import IngestionJob, JobStatus
from app.services.graph_writer import repo_fqn_from_url


async def owned_repo_fqns(session_maker, owner_id: str) -> set[str]:
    async with session_maker() as session:
        result = await session.execute(
            select(IngestionJob.github_url)
            .where(IngestionJob.owner_id == owner_id, IngestionJob.status == JobStatus.complete.value)
            .distinct()
        )
        urls = [row[0] for row in result.all()]
    return {repo_fqn_from_url(url) for url in urls}


async def has_repo_access(session_maker, owner_id: str, repo: str) -> bool:
    return repo in await owned_repo_fqns(session_maker, owner_id)
