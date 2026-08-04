import logging
from unittest.mock import AsyncMock

from app.services.ast_parser import ParsedFile, SymbolInfo
from app.services.embedding_writer import (
    BATCH_SIZE,
    EMBED_DIM,
    EMBED_MODEL,
    CodeEmbedding,
    _build_chunk_text,
    embed_and_store,
)
from sqlalchemy import select


def test_build_chunk_text():
    sym = SymbolInfo(
        fqn="pkg.mod.func",
        file_path="pkg/mod.py",
        node_type="function",
        start_line=1,
        source_snippet="x" * 600,
    )
    chunk = _build_chunk_text("pkg/mod.py", sym)
    lines = chunk.split("\n", 2)
    assert lines[0] == "pkg/mod.py"
    assert lines[1] == "pkg.mod.func"
    assert len(lines[2]) == 512


async def test_missing_key_skips(caplog):
    pf = ParsedFile(
        path="a.py",
        language="py",
        module_fqn="a",
        symbols=[SymbolInfo(fqn="a.foo", file_path="a.py", node_type="function", start_line=1)],
    )
    with caplog.at_level(logging.WARNING):
        result = await embed_and_store(
            session_maker=None, api_key=None, job_id="job-1", owner_id="owner-1", parsed_files=[pf]
        )

    assert result == 0
    assert any("VOYAGE_API_KEY missing" in r.message for r in caplog.records)


async def test_embedding_shape_stored(async_engine, monkeypatch):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.ingestion import IngestionJob, JobStatus

    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)

    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id="job-2",
                    owner_id="owner-1",
                    github_url="https://github.com/a/b",
                    status=JobStatus.embedding.value,
                )
            )

    pf = ParsedFile(
        path="a.py",
        language="py",
        module_fqn="a",
        symbols=[SymbolInfo(fqn="a.foo", file_path="a.py", node_type="function", start_line=1, source_snippet="def foo(): pass")],
    )

    fake_client = AsyncMock()

    class FakeResult:
        embeddings = [[0.1] * EMBED_DIM]

    fake_client.embed = AsyncMock(return_value=FakeResult())
    monkeypatch.setattr(
        "app.services.embedding_writer.EmbeddingWriter.__init__",
        lambda self, api_key: setattr(self, "client", fake_client),
    )

    written = await embed_and_store(
        session_maker, api_key="fake-key", job_id="job-2", owner_id="owner-1", parsed_files=[pf]
    )
    assert written == 1

    async with session_maker() as session:
        result = await session.execute(select(CodeEmbedding).where(CodeEmbedding.fqn == "a.foo"))
        row = result.scalar_one()
        assert len(row.embedding) == EMBED_DIM


async def test_embedding_api_failure_does_not_raise(caplog, monkeypatch):
    pf = ParsedFile(
        path="a.py",
        language="py",
        module_fqn="a",
        symbols=[SymbolInfo(fqn="a.foo", file_path="a.py", node_type="function", start_line=1)],
    )

    class FailingClient:
        embed = AsyncMock(side_effect=RuntimeError("rate limited"))

    import app.services.embedding_writer as ew

    monkeypatch.setattr(ew, "BASE_BACKOFF_SECONDS", 0.01)
    original_init = ew.EmbeddingWriter.__init__
    ew.EmbeddingWriter.__init__ = lambda self, api_key: setattr(self, "client", FailingClient())
    try:
        with caplog.at_level(logging.WARNING):
            result = await embed_and_store(
                session_maker=None, api_key="fake-key", job_id="job-3", owner_id="owner-1", parsed_files=[pf]
            )
    finally:
        ew.EmbeddingWriter.__init__ = original_init

    assert result == 0
    assert FailingClient.embed.call_count == ew.MAX_RETRIES
    assert any("permanently failed" in r.message for r in caplog.records)


def test_model_constants():
    assert EMBED_MODEL == "voyage-code-3"
    assert EMBED_DIM == 1024
    assert BATCH_SIZE == 20
