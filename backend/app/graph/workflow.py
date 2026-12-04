"""LangGraph workflow construction and async singleton access."""
from __future__ import annotations

import logging
import asyncio
from typing import Literal
from langgraph.graph import END, StateGraph

from app.graph.state import AgentState
from app.graph.checkpointer import get_checkpointer
from app.agents.orchestrator import OrchestratorAgent
from app.agents.research import ResearchAgent
from app.agents.task_manager import TaskManagerAgent
from app.agents.knowledge import KnowledgeAgent
from app.agents.calendar import CalendarAgent

logger = logging.getLogger("ai_assistant")
_workflow_app = None
_workflow_lock = asyncio.Lock()

# Agent instances are intentionally process-wide; per-request data belongs in AgentState.
orchestrator = OrchestratorAgent()
research = ResearchAgent()
task_manager = TaskManagerAgent()
knowledge = KnowledgeAgent()
calendar = CalendarAgent()


async def orchestrator_node(state: AgentState) -> dict:
    return await orchestrator.execute(state)


async def research_node(state: AgentState) -> dict:
    return await research.execute(state)


async def task_manager_node(state: AgentState) -> dict:
    return await task_manager.execute(state)


async def knowledge_node(state: AgentState) -> dict:
    return await knowledge.execute(state)


async def calendar_node(state: AgentState) -> dict:
    return await calendar.execute(state)


def route_to_agent(state: AgentState) -> Literal["research", "task_manager", "knowledge", "calendar", "end"]:
    allowed = {"research", "task_manager", "knowledge", "calendar", "end"}
    action = state.get("next_action", "end")
    if action not in allowed:
        logger.warning("Invalid workflow action %r; ending workflow", action)
        return "end"
    return action  # type: ignore[return-value]


def _build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("orchestrator", orchestrator_node)
    graph.add_node("research", research_node)
    graph.add_node("task_manager", task_manager_node)
    graph.add_node("knowledge", knowledge_node)
    graph.add_node("calendar", calendar_node)
    graph.set_entry_point("orchestrator")
    graph.add_conditional_edges("orchestrator", route_to_agent, {
        "research": "research", "task_manager": "task_manager",
        "knowledge": "knowledge", "calendar": "calendar", "end": END,
    })
    for name in ("research", "task_manager", "knowledge", "calendar"):
        graph.add_edge(name, "orchestrator")
    return graph


async def get_workflow_app():
    """Build once after initializing the async checkpointer; use ainvoke/astream."""
    global _workflow_app
    if _workflow_app is not None:
        return _workflow_app
    async with _workflow_lock:
        if _workflow_app is None:
            checkpointer = await get_checkpointer()
            _workflow_app = _build_graph().compile(checkpointer=checkpointer)
            logger.info("LangGraph workflow compiled")
    return _workflow_app
