import asyncio
import json

from app.routers import ingestion


async def _publish_after_delay(redis_client, job_id: str, events: list[dict], delay: float = 0.2):
    await asyncio.sleep(delay)
    for event in events:
        await redis_client.publish(f"ingest:progress:{job_id}", json.dumps(event))
        await asyncio.sleep(0.05)


async def test_sse_streams_and_closes(authed_client, redis_client):
    job_id = "sse-test-job"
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


async def test_sse_payload_has_no_secrets(authed_client, redis_client):
    job_id = "sse-test-job-2"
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


def test_progress_route_registered():
    paths = {route.path for route in ingestion.router.routes}
    assert "/api/ingest/{job_id}/progress" in paths
