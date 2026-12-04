"""Server-Sent Events for real-time streaming responses."""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage
import asyncio
import json
import logging

from app.graph.workflow import get_workflow_app
from app.graph.state import AgentState
import uuid

router = APIRouter()
logger = logging.getLogger("ai_assistant")


async def event_generator(user_message: str, user_id: int, conversation_id: int):
    """Generate SSE events for a workflow run."""
    run_id = str(uuid.uuid4())
    
    # Send initial event
    yield f"data: {json.dumps({'type': 'start', 'run_id': run_id})}\n\n"
    
    initial_state: AgentState = {
        "messages": [HumanMessage(content=user_message)],
        "current_agent": "orchestrator",
        "task_description": user_message,
        "user_id": user_id,
        "conversation_id": conversation_id,
        "search_results": None,
        "retrieved_documents": None,
        "created_tasks": None,
        "calendar_events": None,
        "next_action": "orchestrator",
        "requires_human_input": False,
        "human_feedback": None,
        "error": None,
        "retry_count": 0,
        "metadata": {},
        "workflow_run_id": run_id
    }
    
    config = {"configurable": {"thread_id": f"stream-{run_id}"}}
    
    try:
        # Stream workflow events
        workflow_app = await get_workflow_app()
        async for event in workflow_app.astream(initial_state, config):
            for node_name, node_output in event.items():
                # Emit agent status update
                yield f"data: {json.dumps({'type': 'agent_update', 'agent': node_name})}\n\n"
                await asyncio.sleep(0)  # Yield control
        
        # Send completion event
        yield f"data: {json.dumps({'type': 'done', 'run_id': run_id})}\n\n"
        
    except Exception as e:
        logger.error(f"Streaming error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"


@router.get("/stream")
async def stream_chat(
    message: str,
    user_id: int = 1,
    conversation_id: int = 1
):
    """Stream workflow events via SSE."""
    return StreamingResponse(
        event_generator(message, user_id, conversation_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )
