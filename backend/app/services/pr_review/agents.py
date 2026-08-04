"""The three parallel review agents plus the deterministic synthesis agent.

Security and Code Quality agents call Gemini with structured output over the
real PR diff hunks. Dependency Impact runs real parameterized Cypher against
the ingested Neo4j graph — no LLM involved, since "who calls this" is a fact
the graph already has, not something to guess.
"""

import asyncio
import logging
from typing import Optional

from langchain_core.language_models.chat_models import BaseChatModel
from neo4j import AsyncDriver
from pydantic import BaseModel

from app.services.github_pr import PRDiff
from app.services.pr_review.state import AgentFinding, Finding, PRReviewState

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 1.5


class LLMFindingsResponse(BaseModel):
    findings: list[Finding]
    summary: str


def _format_diff(pr: PRDiff) -> str:
    parts = []
    for f in pr.files:
        parts.append(f"--- {f.filename} ({f.status}, +{f.additions}/-{f.deletions}) ---\n{f.patch}")
    text = "\n\n".join(parts)
    if pr.truncated:
        text += "\n\n[diff truncated for size — some files/hunks omitted]"
    return text or "(no file patches available)"


async def _call_structured_with_retry(
    llm: BaseChatModel, schema: type[BaseModel], prompt: str
) -> BaseModel:
    structured = llm.with_structured_output(schema)
    last_exc: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            return await structured.ainvoke(prompt)
        except Exception as exc:
            last_exc = exc
            if attempt < MAX_RETRIES - 1:
                delay = BASE_BACKOFF_SECONDS * (2**attempt)
                logger.warning(
                    "LLM call failed (attempt %s/%s), retrying in %.1fs: %s",
                    attempt + 1,
                    MAX_RETRIES,
                    delay,
                    type(exc).__name__,
                )
                await asyncio.sleep(delay)
    raise last_exc  # type: ignore[misc]


SECURITY_PROMPT = """You are a security reviewer analyzing a real GitHub pull request diff.

Review ONLY the diff hunks below for issues actually introduced by this change:
hardcoded secrets or credentials, SQL/command injection patterns, insecure
dependency version pins, unsafe deserialization, and similar security-relevant
issues. Do not invent issues that are not present in the diff — if there are
none, return an empty findings list and say so in the summary.

For each finding, set severity to "critical" (exploitable / secret leak),
"warning" (risky pattern, needs review), or "info" (minor/stylistic). Give a
concrete fix_suggestion for each finding.

PR title: {title}

Diff:
{diff_text}
"""

QUALITY_PROMPT = """You are a code quality reviewer analyzing a real GitHub pull request diff.

Review ONLY the diff hunks below for real code smells introduced by this
change: overly long functions, duplicated logic, high cyclomatic complexity
(deeply nested conditionals/loops), unclear naming, or missing error handling
on new code paths. Do not invent issues that are not present in the diff — if
there are none, return an empty findings list and say so in the summary.

For each finding, set severity to "critical" (likely bug), "warning"
(maintainability risk), or "info" (minor/stylistic). Give a concrete
fix_suggestion for each finding.

PR title: {title}

Diff:
{diff_text}
"""


async def security_agent(state: PRReviewState, *, llm: BaseChatModel) -> dict:
    pr = state["pr_diff"]
    prompt = SECURITY_PROMPT.format(title=pr.title, diff_text=_format_diff(pr))
    response = await _call_structured_with_retry(llm, LLMFindingsResponse, prompt)
    return {
        "agent_results": [
            AgentFinding(agent="security", findings=response.findings, summary=response.summary)
        ]
    }


async def quality_agent(state: PRReviewState, *, llm: BaseChatModel) -> dict:
    pr = state["pr_diff"]
    prompt = QUALITY_PROMPT.format(title=pr.title, diff_text=_format_diff(pr))
    response = await _call_structured_with_retry(llm, LLMFindingsResponse, prompt)
    return {
        "agent_results": [
            AgentFinding(agent="code_quality", findings=response.findings, summary=response.summary)
        ]
    }


async def dependency_agent(state: PRReviewState, *, neo4j_driver: AsyncDriver) -> dict:
    pr = state["pr_diff"]
    repo_fqn = state.get("repo_fqn")
    findings: list[Finding] = []

    if repo_fqn:
        async with neo4j_driver.session(database="neo4j") as session:
            repo_check = await session.run(
                "MATCH (r:Repository {fqn: $repo}) RETURN r.fqn AS fqn", repo=repo_fqn
            )
            repo_exists = await repo_check.single() is not None

            if repo_exists:
                for f in pr.files:
                    result = await session.run(
                        """
                        MATCH (repo:Repository {fqn: $repo})-[:CONTAINS]->(file:File {path: $path})
                        OPTIONAL MATCH (file)-[:DEFINES]->(sym:Function)<-[:CALLS]-(caller:Function)
                        RETURN DISTINCT caller.fqn AS fqn
                        """,
                        repo=repo_fqn,
                        path=f.filename,
                    )
                    callers = [r["fqn"] async for r in result if r["fqn"] is not None]
                    if callers:
                        findings.append(
                            Finding(
                                severity="warning" if len(callers) > 3 else "info",
                                title=f"{f.filename} has {len(callers)} real caller(s) in the ingested graph",
                                description="This change may affect: " + ", ".join(callers[:10]),
                                file_path=f.filename,
                                fix_suggestion="Review these callers to confirm they still hold after this change.",
                            )
                        )
            else:
                summary = (
                    f"Repository {pr.owner}/{pr.repo} has not been ingested — "
                    "dependency impact analysis needs a real graph to query, so none is available."
                )
                return {
                    "agent_results": [
                        AgentFinding(agent="dependency_impact", findings=[], summary=summary)
                    ]
                }
    else:
        summary = "No ingested repository matched this PR — dependency impact analysis unavailable."
        return {
            "agent_results": [AgentFinding(agent="dependency_impact", findings=[], summary=summary)]
        }

    summary = (
        f"{len(findings)} changed file(s) have real dependents in the ingested graph."
        if findings
        else "None of the changed files have known dependents in the ingested graph."
    )
    return {"agent_results": [AgentFinding(agent="dependency_impact", findings=findings, summary=summary)]}


SEVERITY_WEIGHTS = {"critical": 30, "warning": 10, "info": 2}


async def synthesis_agent(state: PRReviewState) -> dict:
    results = state["agent_results"]
    per_agent_contribution: dict[str, int] = {}
    total = 0
    for r in results:
        contribution = sum(SEVERITY_WEIGHTS[f.severity] for f in r.findings)
        per_agent_contribution[r.agent] = contribution
        total += contribution

    risk_score = min(100, total)
    return {"risk_score": risk_score, "per_agent_contribution": per_agent_contribution}
