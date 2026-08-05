import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models.ingestion import IngestionJob, JobStatus
from app.routers.ingestion import validate_github_url
from app.workers import ingestion as worker


def test_valid_url_accepted():
    assert validate_github_url("https://github.com/psf/requests") == "https://github.com/psf/requests"


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/a/b",
        "https://gitlab.com/a/b",
        "https://github.com@127.0.0.1/a/b",
        "not-a-url",
    ],
)
def test_invalid_url_rejected(url):
    with pytest.raises(HTTPException) as exc_info:
        validate_github_url(url)
    assert exc_info.value.status_code == 400


async def test_job_created(authed_client, fake_ingest_repo, async_session):
    resp = await authed_client.post("/api/ingest", json={"github_url": "https://github.com/psf/requests"})
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "queued"
    assert len(body["job_id"]) == 36  # uuid4 string length

    result = await async_session.execute(select(IngestionJob))
    rows = result.scalars().all()
    assert len(rows) == 1
    assert rows[0].status == JobStatus.queued.value

    await asyncio.sleep(0)  # let the scheduled background task actually run
    assert len(fake_ingest_repo.calls) == 1
    assert fake_ingest_repo.calls[0]["github_url"] == "https://github.com/psf/requests"


async def test_invalid_url_creates_no_job(authed_client, fake_ingest_repo, async_session):
    resp = await authed_client.post("/api/ingest", json={"github_url": "https://gitlab.com/a/b"})
    assert resp.status_code == 400

    result = await async_session.execute(select(IngestionJob))
    assert result.scalars().all() == []

    await asyncio.sleep(0)
    assert fake_ingest_repo.calls == []


async def test_clone_creates_and_cleans_temp(local_git_repo, tmp_path, monkeypatch):
    job_id = "test-job-clone"

    def fake_clone_from(url, dest, **kwargs):
        Path(dest).mkdir(parents=True)
        (Path(dest) / "main.py").write_text("x = 1\n")

    monkeypatch.setattr(worker.Repo, "clone_from", staticmethod(fake_clone_from))
    monkeypatch.setattr(worker, "_repo_size_kb_from_github", lambda url, token: 100)

    dest = await worker._clone_repo("https://github.com/owner/repo", job_id, None)

    assert dest.name == job_id
    assert dest.parent.name == "codeintelli"
    assert dest.exists()

    worker._cleanup_repo(dest)
    assert not dest.exists()


async def test_oversize_repo_rejected(monkeypatch):
    monkeypatch.setattr(worker, "_repo_size_kb_from_github", lambda url, token: 600 * 1024)

    clone_called = False

    def fake_clone_from(*args, **kwargs):
        nonlocal clone_called
        clone_called = True

    monkeypatch.setattr(worker.Repo, "clone_from", staticmethod(fake_clone_from))

    with pytest.raises(ValueError, match="500MB"):
        await worker._clone_repo("https://github.com/owner/repo", "test-job-oversize", None)

    assert clone_called is False


async def test_timing_logged(async_session, async_engine, caplog):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    job_id = "test-job-timing"

    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id=job_id,
                    owner_id="owner-1",
                    github_url="https://github.com/a/b",
                    status=JobStatus.queued.value,
                )
            )

    fake_parsed = ([], {}, [])

    import app.services.ast_parser as ast_parser_module
    import app.services.embedding_writer as embedding_writer_module
    import app.services.graph_writer as graph_writer_module

    with patch.object(worker, "_clone_repo", AsyncMock(return_value=Path("/tmp/fake"))), \
         patch.object(worker, "_cleanup_repo"), \
         patch.object(ast_parser_module, "parse_repository", AsyncMock(return_value=fake_parsed)), \
         patch.object(graph_writer_module, "write_repository_graph", AsyncMock()), \
         patch.object(embedding_writer_module, "embed_and_store", AsyncMock()):
        with caplog.at_level("INFO"):
            await worker.ingest_repo(
                session_maker=session_maker,
                neo4j_driver=AsyncMock(),
                redis_client=AsyncMock(),
                job_id=job_id,
                github_url="https://github.com/a/b",
                owner_id="owner-1",
            )

    assert any("elapsed_ms" in record.message for record in caplog.records)

    async with session_maker() as session:
        result = await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
        row = result.scalar_one()
        assert row.status == JobStatus.complete.value
