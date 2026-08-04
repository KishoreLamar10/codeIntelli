import json
import re
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel
from sqlalchemy import select

from app.deps import get_current_user
from app.models.ingestion import IngestionJob, JobStatus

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


@router.post("", status_code=202, response_model=IngestResponse)
async def post_ingest(payload: IngestRequest, request: Request) -> IngestResponse:
    validated_url = validate_github_url(payload.github_url)
    job_id = str(uuid.uuid4())

    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(id=job_id, github_url=validated_url, status=JobStatus.queued.value)
            )

    await request.app.state.arq_pool.enqueue_job(
        "ingest_repo", job_id=job_id, github_url=validated_url
    )

    return IngestResponse(job_id=job_id, status="queued")


@router.get("/{job_id}/status")
async def get_ingestion_status(job_id: str, request: Request):
    session_maker = request.app.state.session_maker
    async with session_maker() as session:
        result = await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
        job = result.scalar_one_or_none()

    if job is None:
        raise HTTPException(status_code=404, detail="job not found")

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
async def get_ingestion_progress(job_id: str, request: Request):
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
