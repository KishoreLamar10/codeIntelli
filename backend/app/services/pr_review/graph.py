"""Build the LangGraph pipeline: Send fan-out to 3 parallel agents -> synthesis."""

import functools

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from neo4j import AsyncDriver

from app.services.pr_review.agents import (
    dependency_agent,
    quality_agent,
    security_agent,
    synthesis_agent,
)
from app.services.pr_review.state import PRReviewState


def _dispatch(state: PRReviewState) -> list[Send]:
    return [
        Send("security_agent", state),
        Send("dependency_agent", state),
        Send("quality_agent", state),
    ]


def build_pr_review_graph(llm: BaseChatModel, neo4j_driver: AsyncDriver, session_maker):
    graph = StateGraph(PRReviewState)

    graph.add_node("security_agent", functools.partial(security_agent, llm=llm))
    graph.add_node("quality_agent", functools.partial(quality_agent, llm=llm))
    graph.add_node(
        "dependency_agent",
        functools.partial(dependency_agent, neo4j_driver=neo4j_driver, session_maker=session_maker),
    )
    graph.add_node("synthesis_agent", synthesis_agent)

    graph.add_conditional_edges(
        START, _dispatch, ["security_agent", "dependency_agent", "quality_agent"]
    )
    graph.add_edge("security_agent", "synthesis_agent")
    graph.add_edge("dependency_agent", "synthesis_agent")
    graph.add_edge("quality_agent", "synthesis_agent")
    graph.add_edge("synthesis_agent", END)

    return graph.compile()
