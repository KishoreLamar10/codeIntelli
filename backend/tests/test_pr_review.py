from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.ingestion import IngestionJob, JobStatus
from app.services.ast_parser import ParsedFile, SymbolInfo
from app.services.github_pr import PRDiff, PRFile, validate_pr_url
from app.services.graph_writer import repo_fqn_from_url, write_repository_graph
from app.services.pr_review.agents import (
    LLMFindingsResponse,
    _call_structured_with_retry,
    dependency_agent,
    synthesis_agent,
)
from app.services.pr_review.graph import build_pr_review_graph
from app.services.pr_review.state import AgentFinding, Finding


def test_validate_pr_url_accepts_real_pr():
    assert validate_pr_url("https://github.com/psf/requests/pull/1234") == ("psf", "requests", 1234)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/psf/requests",
        "https://gitlab.com/psf/requests/pull/1",
        "http://github.com/psf/requests/pull/1",
        "https://github.com@evil.com/psf/requests/pull/1",
    ],
)
def test_validate_pr_url_rejects_bad_urls(url):
    with pytest.raises(HTTPException) as exc_info:
        validate_pr_url(url)
    assert exc_info.value.status_code == 400


async def test_call_structured_with_retry_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    class FakeStructured:
        async def ainvoke(self, prompt):
            calls["n"] += 1
            if calls["n"] < 2:
                raise RuntimeError("429 rate limited")
            return LLMFindingsResponse(findings=[], summary="ok")

    class FakeLLM:
        def with_structured_output(self, schema):
            return FakeStructured()

    monkeypatch.setattr("app.services.pr_review.agents.BASE_BACKOFF_SECONDS", 0.01)
    result = await _call_structured_with_retry(FakeLLM(), LLMFindingsResponse, "prompt")
    assert result.summary == "ok"
    assert calls["n"] == 2


REPO_URL = "https://github.com/testorg/prreview"


async def _seed_graph(neo4j_driver, async_engine, owner_id: str):
    async with neo4j_driver.session(database="neo4j") as session:
        await session.run("MATCH (n) DETACH DELETE n")

    helper_fqn = "pkg.helpers.helper"
    run_fqn = "main.run"
    helper_file = ParsedFile(
        path="pkg/helpers.py",
        language="py",
        module_fqn="pkg.helpers",
        symbols=[SymbolInfo(fqn=helper_fqn, file_path="pkg/helpers.py", node_type="function", start_line=1)],
    )
    main_file = ParsedFile(
        path="main.py",
        language="py",
        module_fqn="main",
        symbols=[SymbolInfo(fqn=run_fqn, file_path="main.py", node_type="function", start_line=1)],
        imports=["from pkg.helpers import helper"],
    )
    await write_repository_graph(neo4j_driver, REPO_URL, [helper_file, main_file], [(run_fqn, helper_fqn)])

    session_maker = async_sessionmaker(async_engine, expire_on_commit=False)
    async with session_maker() as session:
        async with session.begin():
            session.add(
                IngestionJob(
                    id=f"job-{owner_id}",
                    owner_id=owner_id,
                    github_url=REPO_URL,
                    status=JobStatus.complete.value,
                )
            )
    return session_maker


async def test_dependency_agent_finds_real_callers(neo4j_driver, async_engine, test_user_id):
    session_maker = await _seed_graph(neo4j_driver, async_engine, test_user_id)
    state = {
        "pr_diff": PRDiff(
            owner="testorg",
            repo="prreview",
            number=1,
            title="Change helper",
            body="",
            base_sha="a",
            head_sha="b",
            files=[PRFile(filename="pkg/helpers.py", status="modified", additions=1, deletions=1, patch="")],
        ),
        "repo_fqn": repo_fqn_from_url(REPO_URL),
        "owner_id": test_user_id,
        "agent_results": [],
        "risk_score": 0,
        "per_agent_contribution": {},
    }
    result = await dependency_agent(state, neo4j_driver=neo4j_driver, session_maker=session_maker)
    agent_finding = result["agent_results"][0]
    assert agent_finding.agent == "dependency_impact"
    assert len(agent_finding.findings) == 1
    assert "main.run" in agent_finding.findings[0].description


async def test_dependency_agent_reports_uningested_repo(neo4j_driver, async_engine, test_user_id):
    session_maker = await _seed_graph(neo4j_driver, async_engine, test_user_id)
    state = {
        "pr_diff": PRDiff(
            owner="nope",
            repo="notingested",
            number=1,
            title="x",
            body="",
            base_sha="a",
            head_sha="b",
            files=[PRFile(filename="a.py", status="modified", additions=1, deletions=1, patch="")],
        ),
        "repo_fqn": "github.com/nope/notingested",
        "owner_id": test_user_id,
        "agent_results": [],
        "risk_score": 0,
        "per_agent_contribution": {},
    }
    result = await dependency_agent(state, neo4j_driver=neo4j_driver, session_maker=session_maker)
    agent_finding = result["agent_results"][0]
    assert agent_finding.findings == []
    assert "not been ingested" in agent_finding.summary


async def test_dependency_agent_denies_repo_owned_by_someone_else(neo4j_driver, async_engine, test_user_id):
    # Seeded as owned by a different user — same "not been ingested" message
    # as a repo that doesn't exist at all, so this can't be used as an oracle
    # for "did someone else ingest this repo".
    session_maker = await _seed_graph(neo4j_driver, async_engine, owner_id="someone-else")
    state = {
        "pr_diff": PRDiff(
            owner="testorg",
            repo="prreview",
            number=1,
            title="x",
            body="",
            base_sha="a",
            head_sha="b",
            files=[PRFile(filename="pkg/helpers.py", status="modified", additions=1, deletions=1, patch="")],
        ),
        "repo_fqn": repo_fqn_from_url(REPO_URL),
        "owner_id": test_user_id,
        "agent_results": [],
        "risk_score": 0,
        "per_agent_contribution": {},
    }
    result = await dependency_agent(state, neo4j_driver=neo4j_driver, session_maker=session_maker)
    agent_finding = result["agent_results"][0]
    assert agent_finding.findings == []
    assert "not been ingested" in agent_finding.summary


async def test_synthesis_agent_computes_weighted_score():
    state = {
        "agent_results": [
            AgentFinding(
                agent="security",
                findings=[
                    Finding(
                        severity="critical",
                        title="t",
                        description="d",
                        file_path="a.py",
                        fix_suggestion="f",
                    )
                ],
                summary="s",
            ),
            AgentFinding(
                agent="code_quality",
                findings=[
                    Finding(severity="warning", title="t", description="d", file_path="a.py", fix_suggestion="f")
                ],
                summary="s",
            ),
        ]
    }
    result = await synthesis_agent(state)
    assert result["risk_score"] == 40  # 30 (critical) + 10 (warning)
    assert result["per_agent_contribution"] == {"security": 30, "code_quality": 10}


async def test_reducer_collects_all_three_agents(neo4j_driver, async_engine, test_user_id):
    """Proves the Annotated[list, operator.add] reducer — all 3 agents' findings
    survive the parallel Send fan-out, not just the last one to finish."""
    session_maker = await _seed_graph(neo4j_driver, async_engine, test_user_id)

    fake_response = LLMFindingsResponse(
        findings=[
            Finding(severity="info", title="t", description="d", file_path="a.py", fix_suggestion="f")
        ],
        summary="fake summary",
    )

    class FakeStructured:
        async def ainvoke(self, prompt):
            return fake_response

    class FakeLLM:
        def with_structured_output(self, schema):
            return FakeStructured()

    compiled = build_pr_review_graph(FakeLLM(), neo4j_driver, session_maker)
    initial_state = {
        "pr_diff": PRDiff(
            owner="testorg",
            repo="prreview",
            number=1,
            title="t",
            body="",
            base_sha="a",
            head_sha="b",
            files=[PRFile(filename="main.py", status="modified", additions=1, deletions=1, patch="+x")],
        ),
        "repo_fqn": repo_fqn_from_url(REPO_URL),
        "owner_id": test_user_id,
        "agent_results": [],
        "risk_score": 0,
        "per_agent_contribution": {},
    }

    final = await compiled.ainvoke(initial_state)
    agent_names = {r.agent for r in final["agent_results"]}
    assert agent_names == {"security", "code_quality", "dependency_impact"}
    assert final["risk_score"] >= 0
