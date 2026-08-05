import asyncio
import functools
import json
import logging
import shutil
import tempfile
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx
import redis.asyncio
from arq.connections import RedisSettings
from git import Repo
from neo4j import AsyncGraphDatabase
from sqlalchemy import update
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.config import get_settings
from app.models.ingestion import IngestionJob, JobStatus

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MAX_REPO_SIZE_KB = 500 * 1024
MAX_ON_DISK_BYTES = 500 * 1024 * 1024
MAX_FILE_COUNT = 10000


async def on_startup(ctx: dict) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    ctx["engine"] = engine
    ctx["session_maker"] = async_sessionmaker(engine, expire_on_commit=False)
    ctx["neo4j_driver"] = AsyncGraphDatabase.driver(
        settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
    )
    ctx["pub_redis"] = redis.asyncio.from_url(settings.redis_url, decode_responses=True)
    logger.info("ARQ ingestion worker started")


async def on_shutdown(ctx: dict) -> None:
    await ctx["engine"].dispose()
    await ctx["neo4j_driver"].close()
    await ctx["pub_redis"].aclose()
    logger.info("ARQ ingestion worker shutting down")


async def _set_status(ctx: dict, job_id: str, status: str, **event) -> None:
    session_maker = ctx["session_maker"]
    values = {"status": status}
    for key in ("files_total", "files_done", "current_file", "progress_pct", "elapsed_ms", "error"):
        if key in event:
            values[key] = event[key]

    async with session_maker() as session:
        async with session.begin():
            await session.execute(
                update(IngestionJob).where(IngestionJob.id == job_id).values(**values)
            )

    payload = {"step": status, **{k: v for k, v in event.items() if v is not None}}
    await ctx["pub_redis"].publish(f"ingest:progress:{job_id}", json.dumps(payload))


def _repo_size_kb_from_github(github_url: str, token: Optional[str]) -> Optional[int]:
    try:
        parts = urlparse(github_url).path.strip("/").removesuffix(".git").split("/")
        owner, repo = parts[0], parts[1]
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        resp = httpx.get(
            f"https://api.github.com/repos/{owner}/{repo}", headers=headers, timeout=10.0
        )
        resp.raise_for_status()
        return resp.json().get("size")
    except Exception:
        return None


def _dir_size_and_count(path: Path) -> tuple[int, int]:
    total_size = 0
    count = 0
    for p in path.rglob("*"):
        if p.is_file():
            total_size += p.stat().st_size
            count += 1
    return total_size, count


async def _clone_repo(github_url: str, job_id: str, token: Optional[str]) -> Path:
    dest = Path(tempfile.gettempdir()) / "codeintelli" / job_id

    reported_size_kb = _repo_size_kb_from_github(github_url, token)
    if reported_size_kb is not None and reported_size_kb > MAX_REPO_SIZE_KB:
        raise ValueError("repository exceeds 500MB size limit")

    clone_url = github_url
    if token:
        clone_url = github_url.replace("https://", f"https://{token}@", 1)

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(
        None,
        functools.partial(
            Repo.clone_from,
            clone_url,
            dest,
            multi_options=["--depth=1", "--no-recurse-submodules"],
            env={"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"},
        ),
    )

    size_bytes, file_count = _dir_size_and_count(dest)
    if size_bytes > MAX_ON_DISK_BYTES or file_count > MAX_FILE_COUNT:
        _cleanup_repo(dest)
        raise ValueError("repository exceeds size or file count limits after clone")

    return dest


def _cleanup_repo(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


async def ingest_repo(
    ctx: dict,
    *,
    job_id: str,
    github_url: str,
    owner_id: str,
    user_github_token: Optional[str] = None,
) -> None:
    settings = get_settings()
    start = time.monotonic()
    repo_path: Optional[Path] = None
    # A user's own linked token (private-repo access) takes priority over
    # the shared server-side token (public repos, or whatever it was
    # manually granted access to outside this app).
    token = user_github_token or settings.github_token

    try:
        await _set_status(ctx, job_id, JobStatus.cloning.value)
        repo_path = await _clone_repo(github_url, job_id, token)

        await _set_status(ctx, job_id, JobStatus.parsing.value)
        from app.services.ast_parser import parse_repository

        parsed_files, fqn_map, edges = await parse_repository(repo_path)

        await _set_status(
            ctx,
            job_id,
            JobStatus.graphing.value,
            files_total=len(parsed_files),
        )
        from app.services.graph_writer import write_repository_graph

        await write_repository_graph(ctx["neo4j_driver"], github_url, parsed_files, edges)

        await _set_status(ctx, job_id, JobStatus.embedding.value)
        from app.services.embedding_writer import embed_and_store

        await embed_and_store(
            ctx["session_maker"], settings.voyage_api_key, job_id, owner_id, parsed_files
        )

        elapsed_ms = int((time.monotonic() - start) * 1000)
        file_count = len(parsed_files)
        await _set_status(
            ctx,
            job_id,
            JobStatus.complete.value,
            files_total=file_count,
            files_done=file_count,
            progress_pct=100,
            elapsed_ms=elapsed_ms,
        )
        logger.info(
            "ingest_complete job_id=%s file_count=%s elapsed_ms=%s",
            job_id,
            file_count,
            elapsed_ms,
        )
    except Exception as exc:
        error_message = str(exc).replace(token or "\0impossible\0", "***")
        logger.exception("ingest_failed job_id=%s", job_id)
        await _set_status(ctx, job_id, JobStatus.failed.value, error=error_message)
        raise
    finally:
        if repo_path is not None:
            _cleanup_repo(repo_path)


class WorkerSettings:
    functions = [ingest_repo]
    on_startup = on_startup
    on_shutdown = on_shutdown
    health_check_interval = 30
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
