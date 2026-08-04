from unittest.mock import AsyncMock

import pytest

from app.models.ingestion import IngestionJob, JobStatus
from app.services.embedding_writer import EMBED_DIM, CodeEmbedding
from app.services.search import search_code


def _vector(second_component: float) -> list[float]:
    v = [0.0] * EMBED_DIM
    v[0] = 1.0
    v[1] = second_component
    return v


async def _seed(async_engine, neo4j_driver):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)

    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(id="job-search", github_url="https://github.com/a/b", status=JobStatus.complete.value)
            )
        await session.commit()

    rows = [
        ("mod.a", "a.py", _vector(0.01)),
        ("mod.b", "b.py", _vector(0.02)),
        ("mod.c", "c.py", _vector(0.03)),
        ("mod.d", "d.py", _vector(0.04)),
    ]
    async with session_maker() as session:
        async with session.begin():
            for fqn, path, vec in rows:
                session.add(
                    CodeEmbedding(
                        fqn=fqn,
                        file_path=path,
                        chunk_text=f"{path}\n{fqn}\ndef {fqn.split('.')[-1]}(): pass",
                        embedding=vec,
                        job_id="job-search",
                    )
                )

    # D has many real callers (high graph degree); A, B, C have none.
    async with neo4j_driver.session(database="neo4j") as session:
        await session.run("MATCH (n) DETACH DELETE n")
        await session.run(
            """
            CREATE (a:Function {fqn: 'mod.a'})
            CREATE (b:Function {fqn: 'mod.b'})
            CREATE (c:Function {fqn: 'mod.c'})
            CREATE (d:Function {fqn: 'mod.d'})
            CREATE (x1:Function {fqn: 'caller.x1'})-[:CALLS]->(d)
            CREATE (x2:Function {fqn: 'caller.x2'})-[:CALLS]->(d)
            CREATE (x3:Function {fqn: 'caller.x3'})-[:CALLS]->(d)
            """
        )

    return session_maker


async def test_hybrid_rrf_reorders_vs_pure_vector_similarity(async_engine, neo4j_driver, monkeypatch):
    session_maker = await _seed(async_engine, neo4j_driver)

    class FakeEmbedResult:
        embeddings = [_vector(0.0)]  # query vector == e1, closest to mod.a

    fake_client = AsyncMock()
    fake_client.embed = AsyncMock(return_value=FakeEmbedResult())
    monkeypatch.setattr("app.services.search.voyageai.AsyncClient", lambda api_key: fake_client)

    results = await search_code(
        session_maker, neo4j_driver, voyage_api_key="fake-key", query="anything", repo=None, limit=10
    )

    pure_vector_order = [r["fqn"] for r in sorted(results, key=lambda r: -r["similarity"])]
    rrf_order = [r["fqn"] for r in results]

    assert pure_vector_order == ["mod.a", "mod.b", "mod.c", "mod.d"]
    # mod.d has far lower vector similarity but real callers in the graph —
    # RRF must promote it above at least one purely-vector-closer result.
    assert rrf_order != pure_vector_order
    assert rrf_order.index("mod.d") < rrf_order.index("mod.b")


async def test_dissimilar_query_returns_no_results(async_engine, neo4j_driver, monkeypatch):
    """pgvector KNN always returns its K nearest neighbors regardless of how
    dissimilar they are — an orthogonal query vector must still come back
    empty, not as fake 'closest of a bad bunch' results (SRCH-08)."""
    session_maker = await _seed(async_engine, neo4j_driver)

    orthogonal = [0.0] * EMBED_DIM
    orthogonal[500] = 1.0  # orthogonal to all seeded vectors (which live in dims 0-1)

    class FakeEmbedResult:
        embeddings = [orthogonal]

    fake_client = AsyncMock()
    fake_client.embed = AsyncMock(return_value=FakeEmbedResult())
    monkeypatch.setattr("app.services.search.voyageai.AsyncClient", lambda api_key: fake_client)

    results = await search_code(
        session_maker, neo4j_driver, voyage_api_key="fake-key", query="unrelated", repo=None, limit=10
    )
    assert results == []


async def test_search_missing_key_raises(async_engine, neo4j_driver):
    session_maker = await _seed(async_engine, neo4j_driver)
    with pytest.raises(ValueError, match="VOYAGE_API_KEY"):
        await search_code(session_maker, neo4j_driver, voyage_api_key=None, query="q", repo=None)


async def test_search_endpoint_requires_auth(app_client):
    resp = await app_client.post("/api/search", json={"query": "hello"})
    assert resp.status_code == 401


async def test_search_endpoint_returns_real_results(authed_client, async_engine, neo4j_driver, monkeypatch):
    await _seed(async_engine, neo4j_driver)

    class FakeEmbedResult:
        embeddings = [_vector(0.0)]

    fake_client = AsyncMock()
    fake_client.embed = AsyncMock(return_value=FakeEmbedResult())
    monkeypatch.setattr("app.services.search.voyageai.AsyncClient", lambda api_key: fake_client)

    resp = await authed_client.post("/api/search", json={"query": "find something"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "find something"
    assert len(body["results"]) == 4
    assert body["query_time_ms"] >= 0
    assert all("snippet" in r and "file_path" in r for r in body["results"])
