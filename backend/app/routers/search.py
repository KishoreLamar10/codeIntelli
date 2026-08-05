import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.config import get_settings
from app.deps import get_current_user
from app.models.user import User
from app.services.rate_limit import gated_user
from app.services.search import search_code

router = APIRouter(prefix="/api/search", tags=["search"], dependencies=[Depends(get_current_user)])


class SearchRequest(BaseModel):
    query: str
    repo: Optional[str] = None


class SearchResult(BaseModel):
    fqn: str
    name: str
    file_path: str
    snippet: str
    language: str
    relevance_score: float
    similarity: float


class SearchResponse(BaseModel):
    query: str
    repo: Optional[str]
    results: list[SearchResult]
    query_time_ms: float


@router.post("", response_model=SearchResponse)
async def search(
    payload: SearchRequest,
    request: Request,
    user: User = Depends(
        gated_user("search", burst_limit=30, burst_window_seconds=60, daily_limit=200)
    ),
) -> SearchResponse:
    settings = get_settings()
    start = time.monotonic()

    try:
        results = await search_code(
            session_maker=request.app.state.session_maker,
            neo4j_driver=request.app.state.neo4j_driver,
            voyage_api_key=settings.voyage_api_key,
            query=payload.query,
            owner_id=user.id,
            repo=payload.repo,
            limit=10,
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    query_time_ms = round((time.monotonic() - start) * 1000, 3)
    return SearchResponse(
        query=payload.query,
        repo=payload.repo,
        results=[SearchResult(**r) for r in results],
        query_time_ms=query_time_ms,
    )
