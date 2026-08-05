"""Real GitHub PR review: fetch diff, fan out to 3 LangGraph agents, stream SSE.

POST (not GET) because the client must send a JSON body — this is why the
frontend uses raw fetch + ReadableStream rather than EventSource or
@microsoft/fetch-event-source's GET-oriented helper (EventSource cannot send
POST bodies or Authorization headers).
"""

import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from app.config import get_settings
from app.deps import get_current_user
from app.models.user import User
from app.services.github_pr import fetch_pr_diff, validate_pr_url
from app.services.graph_writer import repo_fqn_from_url
from app.services.pr_review.graph import build_pr_review_graph
from app.services.pr_review.state import PRReviewState
from app.services.rate_limit import gated_user

router = APIRouter(prefix="/api/pr-review", tags=["pr-review"], dependencies=[Depends(get_current_user)])
logger = logging.getLogger(__name__)


class PRReviewRequest(BaseModel):
    pr_url: str


def _sse(payload: dict) -> ServerSentEvent:
    return ServerSentEvent(raw_data=json.dumps(payload))


@router.post("", response_class=EventSourceResponse)
async def review_pr(
    payload: PRReviewRequest,
    request: Request,
    user: User = Depends(
        gated_user("pr-review", burst_limit=5, burst_window_seconds=60, daily_limit=15)
    ),
):
    settings = get_settings()
    start = time.monotonic()

    try:
        owner, repo, number = validate_pr_url(payload.pr_url)
    except HTTPException as exc:
        yield _sse({"type": "error", "message": exc.detail})
        return

    if not settings.gemini_api_key:
        yield _sse({"type": "error", "message": "GEMINI_API_KEY is not configured on the server"})
        return

    yield _sse({"type": "status", "message": f"Fetching PR #{number} from {owner}/{repo}…"})

    try:
        pr_diff = await fetch_pr_diff(owner, repo, number, settings.github_token)
    except HTTPException as exc:
        yield _sse({"type": "error", "message": exc.detail})
        return
    except Exception as exc:
        yield _sse({"type": "error", "message": f"Failed to fetch PR diff: {exc}"})
        return

    repo_fqn = repo_fqn_from_url(f"https://github.com/{owner}/{repo}")
    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_model, google_api_key=settings.gemini_api_key, temperature=0
    )
    compiled = build_pr_review_graph(
        llm, request.app.state.neo4j_driver, request.app.state.session_maker
    )

    initial_state: PRReviewState = {
        "pr_diff": pr_diff,
        "repo_fqn": repo_fqn,
        "owner_id": user.id,
        "agent_results": [],
        "risk_score": 0,
        "per_agent_contribution": {},
    }

    yield _sse(
        {
            "type": "status",
            "message": f"Reviewing {len(pr_diff.files)} changed file(s): {pr_diff.title}",
        }
    )
    for agent_name in ("security", "dependency_impact", "code_quality"):
        yield _sse({"type": "agent_started", "agent": agent_name})

    all_findings_count = 0
    risk_score = 0
    per_agent_contribution: dict[str, int] = {}

    try:
        async for update in compiled.astream(initial_state, stream_mode="updates"):
            for node_name, node_update in update.items():
                if node_name == "synthesis_agent":
                    risk_score = node_update["risk_score"]
                    per_agent_contribution = node_update["per_agent_contribution"]
                    continue
                for r in node_update.get("agent_results", []):
                    all_findings_count += len(r.findings)
                    yield _sse(
                        {
                            "type": "agent_completed",
                            "agent": r.agent,
                            "summary": r.summary,
                            "findings": [f.model_dump() for f in r.findings],
                        }
                    )
    except Exception as exc:
        logger.exception("pr_review_pipeline_failed pr=%s/%s#%s", owner, repo, number)
        yield _sse({"type": "error", "message": f"Review pipeline failed: {type(exc).__name__}: {exc}"})
        return

    elapsed_ms = int((time.monotonic() - start) * 1000)
    logger.info(
        "pr_review_complete pr=%s/%s#%s elapsed_ms=%s risk_score=%s findings=%s",
        owner,
        repo,
        number,
        elapsed_ms,
        risk_score,
        all_findings_count,
    )

    yield _sse(
        {
            "type": "synthesis",
            "risk_score": risk_score,
            "per_agent_contribution": per_agent_contribution,
            "total_findings": all_findings_count,
            "elapsed_ms": elapsed_ms,
        }
    )
