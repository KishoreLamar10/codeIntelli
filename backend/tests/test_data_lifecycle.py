from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.ingestion import IngestionJob, JobStatus
from app.models.user import User
from app.services.data_lifecycle import delete_account, delete_owned_repo
from app.services.embedding_writer import EMBED_DIM, CodeEmbedding
from app.services.graph_writer import repo_fqn_from_url, write_repository_graph
from app.services.ast_parser import ParsedFile, SymbolInfo

REPO_URL = "https://github.com/testorg/lifecycle"


async def _write_graph(neo4j_driver):
    async with neo4j_driver.session(database="neo4j") as session:
        await session.run("MATCH (n) DETACH DELETE n")
    f = ParsedFile(
        path="a.py",
        language="py",
        module_fqn="a",
        symbols=[SymbolInfo(fqn="a.foo", file_path="a.py", node_type="function", start_line=1)],
    )
    await write_repository_graph(neo4j_driver, REPO_URL, [f], [])


async def _seed_owner(async_engine, owner_id: str, job_id: str):
    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id=job_id, owner_id=owner_id, github_url=REPO_URL, status=JobStatus.complete.value
                )
            )
            session.add(
                CodeEmbedding(
                    fqn="a.foo",
                    file_path="a.py",
                    chunk_text="a.py\na.foo\ndef foo(): pass",
                    embedding=[0.1] * EMBED_DIM,
                    job_id=job_id,
                    owner_id=owner_id,
                )
            )
    return session_maker


async def test_delete_owned_repo_removes_jobs_and_embeddings_and_cleans_neo4j_when_last_owner(
    async_engine, neo4j_driver
):
    await _write_graph(neo4j_driver)
    session_maker = await _seed_owner(async_engine, "owner-1", "job-1")
    repo_fqn = repo_fqn_from_url(REPO_URL)

    deleted = await delete_owned_repo(session_maker, neo4j_driver, "owner-1", repo_fqn)
    assert deleted is True

    async with session_maker() as session:
        jobs = (await session.execute(select(IngestionJob))).scalars().all()
        embeddings = (await session.execute(select(CodeEmbedding))).scalars().all()
    assert jobs == []
    assert embeddings == []

    async with neo4j_driver.session(database="neo4j") as session:
        result = await session.run("MATCH (r:Repository {fqn: $repo}) RETURN r", repo=repo_fqn)
        assert await result.single() is None


async def test_delete_owned_repo_keeps_neo4j_data_when_another_owner_remains(async_engine, neo4j_driver):
    await _write_graph(neo4j_driver)
    session_maker = await _seed_owner(async_engine, "owner-1", "job-1")

    # A second owner ingests the same public repo independently.
    session_maker2 = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_maker2() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id="job-2", owner_id="owner-2", github_url=REPO_URL, status=JobStatus.complete.value
                )
            )

    repo_fqn = repo_fqn_from_url(REPO_URL)
    await delete_owned_repo(session_maker, neo4j_driver, "owner-1", repo_fqn)

    # owner-1's data is gone...
    async with session_maker() as session:
        remaining_jobs = (await session.execute(select(IngestionJob))).scalars().all()
    assert {j.owner_id for j in remaining_jobs} == {"owner-2"}

    # ...but the shared Neo4j graph survives for owner-2.
    async with neo4j_driver.session(database="neo4j") as session:
        result = await session.run("MATCH (r:Repository {fqn: $repo}) RETURN r", repo=repo_fqn)
        assert await result.single() is not None


async def test_delete_owned_repo_returns_false_for_unowned_repo(async_engine, neo4j_driver):
    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    deleted = await delete_owned_repo(session_maker, neo4j_driver, "owner-1", "github.com/never/ingested")
    assert deleted is False


async def test_delete_account_removes_user_and_all_their_data(async_engine, neo4j_driver):
    await _write_graph(neo4j_driver)
    session_maker = await _seed_owner(async_engine, "owner-1", "job-1")
    async with session_maker() as session:
        async with session.begin():
            session.add(User(id="owner-1", email="owner1@example.com", hashed_password="x"))

    await delete_account(session_maker, neo4j_driver, "owner-1")

    async with session_maker() as session:
        assert (await session.execute(select(User))).scalars().all() == []
        assert (await session.execute(select(IngestionJob))).scalars().all() == []
        assert (await session.execute(select(CodeEmbedding))).scalars().all() == []

    repo_fqn = repo_fqn_from_url(REPO_URL)
    async with neo4j_driver.session(database="neo4j") as session:
        result = await session.run("MATCH (r:Repository {fqn: $repo}) RETURN r", repo=repo_fqn)
        assert await result.single() is None


async def test_delete_repo_endpoint(authed_client, async_engine, neo4j_driver, test_user_id):
    await _write_graph(neo4j_driver)
    await _seed_owner(async_engine, test_user_id, "job-endpoint")
    repo_fqn = repo_fqn_from_url(REPO_URL)

    resp = await authed_client.delete("/api/ingest/repo", params={"repo": repo_fqn})
    assert resp.status_code == 204

    resp2 = await authed_client.delete("/api/ingest/repo", params={"repo": repo_fqn})
    assert resp2.status_code == 404


async def test_delete_account_endpoint_logs_out_and_removes_data(authed_client, async_engine, test_user_id):
    resp = await authed_client.delete("/api/auth/me")
    assert resp.status_code == 204

    async with async_sessionmaker(async_engine, expire_on_commit=False)() as session:
        result = await session.execute(select(User).where(User.id == test_user_id))
        assert result.scalar_one_or_none() is None
