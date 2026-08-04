"""LangGraph state schema for the PR review pipeline.

agent_results uses Annotated[list, operator.add] so all three parallel agent
branches append to the same list instead of one overwriting the others —
without this reducer, LangGraph's default last-write-wins state merge would
silently drop two of the three agents' findings (research pitfall #1).
"""

import operator
from typing import Annotated, Literal, Optional, TypedDict

from pydantic import BaseModel

from app.services.github_pr import PRDiff

Severity = Literal["critical", "warning", "info"]


class Finding(BaseModel):
    severity: Severity
    title: str
    description: str
    file_path: str
    fix_suggestion: str


class AgentFinding(BaseModel):
    agent: str
    findings: list[Finding]
    summary: str


class PRReviewState(TypedDict):
    pr_diff: PRDiff
    repo_fqn: Optional[str]
    owner_id: str
    agent_results: Annotated[list[AgentFinding], operator.add]
    risk_score: int
    per_agent_contribution: dict[str, int]
