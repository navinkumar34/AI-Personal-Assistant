"""Typed shared state for the multi-agent LangGraph workflow."""
from typing import Annotated, Any, Optional, TypedDict
from operator import add
from langchain_core.messages import BaseMessage


class AgentState(TypedDict, total=False):
    # add reducer means each node must return only newly-added messages.
    messages: Annotated[list[BaseMessage], add]
    task_description: str
    plan: Optional[list[dict[str, Any]]]
    plan_index: int
    plan_run_id: Optional[str]
    current_instruction: str
    user_id: int
    conversation_id: int
    workflow_run_id: Optional[str]
    current_agent: str
    next_action: str
    final_response: str
    agent_results: dict[str, str]
    completed_agents: list[str]
    agent_steps: int
    max_agent_steps: int
    search_results: Optional[list[dict[str, Any]]]
    retrieved_documents: Optional[list[dict[str, Any]]]
    created_tasks: Optional[list[dict[str, Any]]]
    calendar_events: Optional[list[dict[str, Any]]]
    requires_human_input: bool
    human_feedback: Optional[str]
    error: Optional[str]
    retry_count: int
    metadata: dict[str, Any]
