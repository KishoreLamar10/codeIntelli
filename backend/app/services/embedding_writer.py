"""voyage-code-3 embeddings -> pgvector code_embeddings.

embed_and_store(session_maker, api_key, job_id, parsed_files) is the entry
point ingest_repo calls during the embedding stage. A missing VOYAGE_API_KEY
degrades gracefully: embeddings are skipped, the job still completes.
"""

import asyncio
import logging
from typing import Optional

import voyageai
from pgvector.sqlalchemy import Vector
from sqlalchemy import Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.services.ast_parser import ParsedFile, SymbolInfo

logger = logging.getLogger(__name__)

EMBED_MODEL = "voyage-code-3"
EMBED_DIM = 1024
# Voyage's free tier (no payment method on file) caps at 3 RPM AND 10K TPM.
# 128 texts x ~150 tokens/chunk can exceed 10K TPM in a single request, which
# 429s no matter how long you back off — so batches must fit both limits, not
# just be spaced out. 20 texts x ~600 chars keeps batches around ~3K tokens.
BATCH_SIZE = 20
BATCH_INTERVAL_SECONDS = 21.0  # >20s so requests stay within the 3 RPM window
MAX_RETRIES = 4
BASE_BACKOFF_SECONDS = 15.0


class CodeEmbedding(Base):
    __tablename__ = "code_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fqn: Mapped[str] = mapped_column(String, nullable=False)
    file_path: Mapped[str] = mapped_column(String, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBED_DIM), nullable=False)
    job_id: Mapped[str] = mapped_column(String, nullable=False)
    # fqn is unique per-owner (not globally): two users ingesting the same
    # public repo each get their own row, so one user re-ingesting never
    # overwrites (and silently un-shares) another user's search access.
    owner_id: Mapped[str] = mapped_column(String, nullable=False, index=True)

    __table_args__ = (UniqueConstraint("fqn", "owner_id", name="uq_code_embeddings_fqn_owner"),)


def _build_chunk_text(file_path: str, symbol: SymbolInfo) -> str:
    return f"{file_path}\n{symbol.fqn}\n{symbol.source_snippet[:512]}"


class EmbeddingWriter:
    def __init__(self, api_key: str) -> None:
        self.client = voyageai.AsyncClient(api_key=api_key)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        result = await self.client.embed(
            texts=texts, model=EMBED_MODEL, input_type="document", output_dimension=EMBED_DIM
        )
        return result.embeddings


async def embed_and_store(
    session_maker,
    api_key: Optional[str],
    job_id: str,
    owner_id: str,
    parsed_files: list[ParsedFile],
) -> int:
    rows: list[tuple[str, str, str]] = []
    for pf in parsed_files:
        for sym in pf.symbols:
            if sym.node_type == "class":
                continue
            rows.append((sym.fqn, pf.path, _build_chunk_text(pf.path, sym)))

    if not rows:
        return 0

    if not api_key:
        logger.warning("VOYAGE_API_KEY missing — skipping embeddings for job %s", job_id)
        return 0

    writer = EmbeddingWriter(api_key)
    written = 0

    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        texts = [chunk_text for _, _, chunk_text in batch]

        embeddings = None
        last_exc: Optional[Exception] = None
        for attempt in range(MAX_RETRIES):
            try:
                embeddings = await writer.embed_batch(texts)
                break
            except Exception as exc:
                last_exc = exc
                if attempt < MAX_RETRIES - 1:
                    delay = BASE_BACKOFF_SECONDS * (2**attempt)
                    logger.warning(
                        "embedding batch failed for job %s at offset %s (attempt %s/%s), "
                        "retrying in %.0fs: %s",
                        job_id,
                        i,
                        attempt + 1,
                        MAX_RETRIES,
                        delay,
                        type(exc).__name__,
                    )
                    await asyncio.sleep(delay)

        if embeddings is None:
            # Embedding is best-effort: the graph (already written by this
            # point in ingest_repo) must stay usable even if the embedding
            # provider is rate-limited, quota-exhausted, or unreachable.
            logger.warning(
                "embedding batch permanently failed for job %s at offset %s after %s attempts — "
                "stopping embeddings, job still completes: %s",
                job_id,
                i,
                MAX_RETRIES,
                type(last_exc).__name__ if last_exc else "unknown",
            )
            break

        async with session_maker() as session:
            async with session.begin():
                for (fqn, file_path, chunk_text), embedding in zip(batch, embeddings):
                    stmt = (
                        pg_insert(CodeEmbedding)
                        .values(
                            fqn=fqn,
                            file_path=file_path,
                            chunk_text=chunk_text,
                            embedding=embedding,
                            job_id=job_id,
                            owner_id=owner_id,
                        )
                        .on_conflict_do_update(
                            index_elements=["fqn", "owner_id"],
                            set_={
                                "file_path": file_path,
                                "chunk_text": chunk_text,
                                "embedding": embedding,
                                "job_id": job_id,
                            },
                        )
                    )
                    await session.execute(stmt)
        written += len(batch)

        if i + BATCH_SIZE < len(rows):
            await asyncio.sleep(BATCH_INTERVAL_SECONDS)

    return written
