"""In-process background task launcher — replaces the separate ARQ worker
process so ingestion runs inline in the same FastAPI process that received
the request. This is what makes hosting on a platform with no separate
background-worker plan (e.g. Render's free tier) viable at all.

Tracking the task on app.state.background_tasks isn't optional: a Task
with no live reference is eligible for garbage collection mid-run (a
documented asyncio footgun — see the "Important" note under
asyncio.create_task), which would silently kill an in-flight ingestion.
"""

import asyncio
import logging
from typing import Coroutine

from fastapi import FastAPI

logger = logging.getLogger(__name__)


def run_background(app: FastAPI, coro: Coroutine) -> asyncio.Task:
    async def _guarded() -> None:
        try:
            await coro
        except Exception:
            # Already logged with full context (job_id, etc.) and recorded
            # as a failed job status by the coroutine itself — swallowed
            # here only to avoid asyncio's "exception was never retrieved"
            # warning for a task nothing else awaits.
            logger.debug("background_task_failed", exc_info=True)

    task = asyncio.create_task(_guarded())
    app.state.background_tasks.add(task)
    task.add_done_callback(app.state.background_tasks.discard)
    return task
