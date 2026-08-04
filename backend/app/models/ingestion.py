import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class JobStatus(str, enum.Enum):
    queued = "queued"
    cloning = "cloning"
    parsing = "parsing"
    graphing = "graphing"
    embedding = "embedding"
    complete = "complete"
    failed = "failed"


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    github_url: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=JobStatus.queued.value)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_file: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    files_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    files_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    elapsed_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
