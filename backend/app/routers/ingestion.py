import json
import logging
import re
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel
from sqlalchemy import select

from app.deps import get_current_user
from app.models.ingestion import IngestionJob, JobStatus
from app.models.user import User
from app.services.background_tasks import run_background
from app.services.crypto import decrypt
from app.services.data_lifecycle import delete_owned_repo
from app.services.rate_limit import gated_user
from app.workers.ingestion import ingest_repo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ingest", tags=["ingestion"], dependencies=[Depends(get_current_user)])

GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$"
)


class IngestRequest(BaseModel):
    github_url: str


class IngestResponse(BaseModel):
    job_id: str
    status: str


def validate_github_url(url: str) -> str:
    """SSRF trust-boundary control: only exact https://github.com/<owner>/<repo> URLs pass."""
    normalized = url.rstrip("/")
    if not GITHUB_URL_PATTERN.match(url):
        raise HTTPException(
            status_code=400,
            detail="URL must be a public https://github.com/<owner>/<repo> URL",
        )
    parsed = urlparse(url)
    if parsed.hostname != "github.com" or parsed.username or parsed.password:
        raise HTTPException(
            status_code=400,
            detail="URL must be a public https://github.com/<owner>/<repo> URL",
        )
    return normalized


async def get_owned_job(
    job_id: str, request: Request, user: User = Depends(get_current_user)
) -> IngestionJob:
    """FastAPI dependency (not called from inside the SSE generator): raising
    HTTPException from inside an async-generator endpoint doesn't cleanly
    become an HTTP error response through the SSE machinery — it has to
    happen in a dependency, which runs and can fail before the generator
    (and the SSE response) ever starts."""
    async with request.app.state.session_maker() as session:
        result = await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
        job = result.scalar_one_or_none()

    # 404 (not 403) for both "doesn't exist" and "not yours" — a 403 would
    # let a caller enumerate other users' job ids by distinguishing the two.
    if job is None or job.owner_id != user.id:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@router.post("", status_code=202, response_model=IngestResponse)
async def post_ingest(
    payload: IngestRequest,
    request: Request,
    user: User = Depends(
        gated_user("ingest", burst_limit=10, burst_window_seconds=60, daily_limit=10)
    ),
) -> IngestResponse:
    validated_url = validate_github_url(payload.github_url)
    job_id = str(uuid.uuid4())

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id=job_id,
                    owner_id=user.id,
                    github_url=validated_url,
                    status=JobStatus.queued.value,
                )
            )

    user_github_token = None
    if user.github_access_token_encrypted:
        try:
            user_github_token = decrypt(user.github_access_token_encrypted)
        except Exception:
            logger.warning("github_token_decrypt_failed owner_id=%s", user.id)

    run_background(
        request.app,
        ingest_repo(
            session_maker=request.app.state.session_maker,
            neo4j_driver=request.app.state.neo4j_driver,
            redis_client=request.app.state.redis_client,
            job_id=job_id,
            github_url=validated_url,
            owner_id=user.id,
            user_github_token=user_github_token,
        ),
    )

    return IngestResponse(job_id=job_id, status="queued")


@router.delete("/repo", status_code=204)
async def delete_repo(repo: str, request: Request, user: User = Depends(get_current_user)) -> None:
    """Deletes the caller's own ingestion of `repo` (an owned repo_fqn from
    /api/graph/repos) — their job records and embeddings, plus the shared
    Neo4j subgraph if this was the last owner referencing it."""
    deleted = await delete_owned_repo(
        request.app.state.session_maker, request.app.state.neo4j_driver, user.id, repo
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="repo not found in your ingested repos")


@router.get("/{job_id}/status")
async def get_ingestion_status(job: IngestionJob = Depends(get_owned_job)):
    return {
        "job_id": job.id,
        "status": job.status,
        "progress_pct": job.progress_pct,
        "current_file": job.current_file,
        "files_total": job.files_total,
        "files_done": job.files_done,
        "elapsed_ms": job.elapsed_ms,
        "error": job.error,
    }


@router.get("/{job_id}/progress", response_class=EventSourceResponse)
async def get_ingestion_progress(
    job_id: str, request: Request, job: IngestionJob = Depends(get_owned_job)
):
    redis_client = request.app.state.redis_client
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"ingest:progress:{job_id}")
    try:
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            yield ServerSentEvent(raw_data=message["data"], event="progress", id=job_id)
            payload = json.loads(message["data"])
            if payload.get("step") in ("complete", "failed"):
                break
    finally:
        await pubsub.unsubscribe(f"ingest:progress:{job_id}")
        await pubsub.aclose()
