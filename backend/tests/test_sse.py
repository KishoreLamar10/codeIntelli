import asyncio
import json

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.ingestion import IngestionJob, JobStatus
from app.routers import ingestion


async def _publish_after_delay(redis_client, job_id: str, events: list[dict], delay: float = 0.2):
    await asyncio.sleep(delay)
    for event in events:
        await redis_client.publish(f"ingest:progress:{job_id}", json.dumps(event))
        await asyncio.sleep(0.05)


async def _create_owned_job(async_engine, job_id: str, owner_id: str) -> None:
    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id=job_id,
                    owner_id=owner_id,
                    github_url="https://github.com/a/b",
                    status=JobStatus.parsing.value,
                )
            )


async def test_sse_streams_and_closes(authed_client, redis_client, async_engine, test_user_id):
    job_id = "sse-test-job"
    await _create_owned_job(async_engine, job_id, test_user_id)
    events = [
        {"step": "parsing", "files_done": 1, "files_total": 5},
        {"step": "complete", "files_done": 5, "files_total": 5, "elapsed_ms": 1234},
    ]

    publisher = asyncio.create_task(_publish_after_delay(redis_client, job_id, events))

    received = []
    async with authed_client.stream("GET", f"/api/ingest/{job_id}/progress") as response:
        assert response.status_code == 200
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                received.append(json.loads(line[len("data:"):].strip()))
            if received and received[-1].get("step") == "complete":
                break

    await publisher

    steps = [e["step"] for e in received]
    assert "parsing" in steps
    assert steps[-1] == "complete"


async def test_sse_payload_has_no_secrets(authed_client, redis_client, async_engine, test_user_id):
    job_id = "sse-test-job-2"
    await _create_owned_job(async_engine, job_id, test_user_id)
    events = [
        {"step": "cloning", "files_done": 0},
        {"step": "complete", "files_done": 1, "files_total": 1},
    ]
    publisher = asyncio.create_task(_publish_after_delay(redis_client, job_id, events))

    received = []
    async with authed_client.stream("GET", f"/api/ingest/{job_id}/progress") as response:
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                received.append(json.loads(line[len("data:"):].strip()))
            if received and received[-1].get("step") == "complete":
                break

    await publisher

    for event in received:
        assert "github_url" not in event
        assert "token" not in event
        assert "step" in event


async def test_progress_denies_other_owners_job(authed_client, async_engine):
    job_id = "sse-test-job-not-mine"
    await _create_owned_job(async_engine, job_id, "someone-else")

    async with authed_client.stream("GET", f"/api/ingest/{job_id}/progress") as response:
        assert response.status_code == 404


def test_progress_route_registered():
    paths = {route.path for route in ingestion.router.routes}
    assert "/api/ingest/{job_id}/progress" in paths
