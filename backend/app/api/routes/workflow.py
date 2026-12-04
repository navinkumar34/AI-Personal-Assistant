"""Workflow status and control endpoints."""
from langchain_core.messages import AIMessage
from fastapi import APIRouter, HTTPException
import logging

from app.api.schemas import WorkflowStatusResponse
from app.api.routes.chat import active_workflows

router = APIRouter()
logger = logging.getLogger("ai_assistant")


@router.get("/{run_id}/status", response_model=WorkflowStatusResponse)
async def get_workflow_status(run_id: str):
    """Get status of a workflow run."""
    if run_id not in active_workflows:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    data = active_workflows[run_id]
    state = data["state"]
    
    # Determine status
    if state.get("requires_human_input"):
        status = "paused"
    elif state.get("error"):
        status = "error"
    elif state.get("next_action") == "end":
        status = "completed"
    else:
        status = "running"
    
    # Get last AI message
    ai_messages = [m for m in state.get("messages", []) if isinstance(m, AIMessage)]
    last_message = ai_messages[-1].content if ai_messages else None
    
    return WorkflowStatusResponse(
        run_id=run_id,
        status=status,
        current_agent=state.get("current_agent"),
        requires_human_input=state.get("requires_human_input", False),
        last_message=last_message
    )
