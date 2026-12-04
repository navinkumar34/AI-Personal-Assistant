
"""Chat conversation endpoints."""

import logging
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from langchain_core.messages import HumanMessage, AIMessage
from sqlalchemy import select

from app.api.schemas import (
    MessageRequest,
    MessageResponse,
    ConversationResponse,
    HumanFeedbackRequest,
)
from app.core.database import AsyncSessionLocal
from app.core.models import Conversation, Message
from app.graph.workflow import get_workflow_app
from app.graph.state import AgentState


router = APIRouter()
logger = logging.getLogger("ai_assistant")


# In-memory workflow registry.
# For production, move this to Redis or another persistent store.
active_workflows: Dict[str, Dict[str, Any]] = {}


# ---------------------------------------------------------
# Helper functions
# ---------------------------------------------------------

def get_workflow_response(final_state: Dict[str, Any]) -> str:
    """
    Extract the final assistant response from workflow state.

    Prefer final_response produced by the Orchestrator.
    Fall back to the most recent AI message.
    """

    final_response = final_state.get("final_response")

    if final_response:
        return str(final_response)

    ai_messages = [
        message
        for message in final_state.get("messages", [])
        if isinstance(message, AIMessage)
    ]

    if ai_messages:
        return str(ai_messages[-1].content)

    return "The workflow finished without producing a response."


def build_initial_state(
    user_message: str,
    user_id: int,
    conversation_id: int,
    run_id: str,
) -> AgentState:
    """Build the initial state for a new workflow run."""

    return {
        "messages": [
            HumanMessage(content=user_message)
        ],

        "current_agent": "orchestrator",
        "task_description": user_message,

        "user_id": user_id,
        "conversation_id": conversation_id,

        # Specialist outputs.
        "search_results": [],
        "retrieved_documents": [],
        "created_tasks": [],
        "calendar_events": [],

        # Multi-agent coordination.
        "agent_results": {},
        "completed_agents": [],
        "plan": None,
        "plan_index": 0,
        "plan_run_id": None,
        "current_instruction": "",
        "agent_steps": 0,
        "final_response": "",

        # Flow control.
        "next_action": "orchestrator",
        "requires_human_input": False,
        "human_feedback": None,

        # Error handling.
        "error": None,
        "retry_count": 0,

        # Metadata.
        "metadata": {
            "run_id": run_id,
        },
        "workflow_run_id": run_id,
    }


def build_followup_state(
    user_message: str,
    user_id: int,
    conversation_id: int,
    run_id: str,
) -> AgentState:
    """
    Build an update for an existing checkpointed conversation.

    The messages field contains only the new HumanMessage.
    LangGraph's add reducer appends it to existing history.
    """

    return {
        "messages": [
            HumanMessage(content=user_message)
        ],

        "current_agent": "orchestrator",
        "task_description": user_message,

        "user_id": user_id,
        "conversation_id": conversation_id,

        # Reset outputs for this new user request.
        "search_results": [],
        "retrieved_documents": [],
        "created_tasks": [],
        "calendar_events": [],

        # Reset coordination for this new workflow run.
        "agent_results": {},
        "completed_agents": [],
        "plan": None,
        "plan_index": 0,
        "plan_run_id": None,
        "current_instruction": "",
        "agent_steps": 0,
        "final_response": "",

        "next_action": "orchestrator",
        "requires_human_input": False,
        "human_feedback": None,

        "error": None,
        "retry_count": 0,

        "metadata": {
            "run_id": run_id,
        },
        "workflow_run_id": run_id,
    }


def get_thread_config(conversation_id: int) -> Dict[str, Any]:
    """Return the LangGraph checkpoint configuration."""

    return {
        "configurable": {
            "thread_id": f"conv-{conversation_id}"
        }
    }


def register_workflow(
    run_id: str,
    final_state: Dict[str, Any],
    config: Dict[str, Any],
) -> None:
    """Save workflow information for status checks and resumption."""

    active_workflows[run_id] = {
        "state": final_state,
        "config": config,
    }


def approval_message(final_state: Dict[str, Any]) -> str:
    """Return the appropriate message for a paused workflow."""

    if final_state.get("requires_human_input"):
        return (
            "I need your approval to proceed. "
            "Please review and confirm."
        )

    return get_workflow_response(final_state)


# ---------------------------------------------------------
# 1. Create a new conversation
# ---------------------------------------------------------

@router.post(
    "",
    response_model=ConversationResponse,
)
async def create_conversation(request: MessageRequest):
    """Create a conversation and execute the multi-agent workflow."""

    async with AsyncSessionLocal() as session:

        try:
            # Create conversation.
            conversation = Conversation(
                user_id=request.user_id,
                title=request.content[:50],
            )

            session.add(conversation)
            await session.flush()

            # Save user message.
            user_msg = Message(
                conversation_id=conversation.id,
                role="user",
                content=request.content,
            )

            session.add(user_msg)
            await session.commit()

            await session.refresh(conversation)
            await session.refresh(user_msg)

        except Exception:
            await session.rollback()
            logger.exception("Failed to create conversation")
            raise HTTPException(
                status_code=500,
                detail="Failed to create conversation",
            )

        # Initialize workflow.
        run_id = str(uuid.uuid4())

        initial_state = build_initial_state(
            user_message=request.content,
            user_id=request.user_id,
            conversation_id=conversation.id,
            run_id=run_id,
        )

        config = get_thread_config(conversation.id)

        try:
            workflow_app = await get_workflow_app()

            # Execute Orchestrator and specialist agents.
            final_state = await workflow_app.ainvoke(
                initial_state,
                config,
            )

            # Register workflow.
            register_workflow(
                run_id=run_id,
                final_state=final_state,
                config=config,
            )

            # Get final response.
            response_content = approval_message(final_state)

            # Save assistant response.
            assistant_msg = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=response_content,
                extra_metadata={
                    "run_id": run_id,
                    "agent": final_state.get("current_agent"),
                    "completed_agents": final_state.get(
                        "completed_agents", []
                    ),
                },
            )

            session.add(assistant_msg)
            await session.commit()
            await session.refresh(assistant_msg)

            logger.info(
                "Conversation %s completed. Agents: %s",
                conversation.id,
                final_state.get("completed_agents", []),
            )

        except HTTPException:
            raise

        except Exception:
            await session.rollback()
            logger.exception(
                "Workflow execution failed for conversation %s",
                conversation.id,
            )

            raise HTTPException(
                status_code=500,
                detail="Workflow execution failed",
            )

        return ConversationResponse(
            id=conversation.id,
            title=conversation.title,
            messages=[
                MessageResponse(
                    id=user_msg.id,
                    role="user",
                    content=user_msg.content,
                    created_at=user_msg.created_at,
                ),
                MessageResponse(
                    id=assistant_msg.id,
                    role="assistant",
                    content=assistant_msg.content,
                    created_at=assistant_msg.created_at,
                    metadata=assistant_msg.extra_metadata or {},
                ),
            ],
            created_at=conversation.created_at,
        )


# ---------------------------------------------------------
# 2. Send a message to an existing conversation
# ---------------------------------------------------------

@router.post(
    "/{conversation_id}/message",
    response_model=MessageResponse,
)
async def send_message(
    conversation_id: int,
    request: MessageRequest,
):
    """Send a follow-up message and continue the conversation."""

    async with AsyncSessionLocal() as session:

        # Verify conversation ownership.
        result = await session.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == request.user_id,
            )
        )

        conversation = result.scalar_one_or_none()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        # Save incoming user message.
        user_msg = Message(
            conversation_id=conversation_id,
            role="user",
            content=request.content,
        )

        session.add(user_msg)
        await session.commit()

        await session.refresh(user_msg)

        # Reuse the conversation's LangGraph checkpoint.
        config = get_thread_config(conversation_id)

        run_id = str(uuid.uuid4())

        # Only the new user message is passed to the checkpointed graph.
        state_update = build_followup_state(
            user_message=request.content,
            user_id=request.user_id,
            conversation_id=conversation_id,
            run_id=run_id,
        )

        try:
            workflow_app = await get_workflow_app()

            final_state = await workflow_app.ainvoke(
                state_update,
                config,
            )

            register_workflow(
                run_id=run_id,
                final_state=final_state,
                config=config,
            )

            response_content = approval_message(final_state)

        except Exception:
            logger.exception(
                "Follow-up workflow failed for conversation %s",
                conversation_id,
            )

            raise HTTPException(
                status_code=500,
                detail="Failed to process your message",
            )

        # Save assistant response.
        assistant_msg = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=response_content,
            extra_metadata={
                "run_id": run_id,
                "agent": final_state.get("current_agent"),
                "completed_agents": final_state.get(
                    "completed_agents", []
                ),
            },
        )

        session.add(assistant_msg)
        await session.commit()
        await session.refresh(assistant_msg)

        return MessageResponse(
            id=assistant_msg.id,
            role="assistant",
            content=assistant_msg.content,
            created_at=assistant_msg.created_at,
            metadata=assistant_msg.extra_metadata or {},
        )


# ---------------------------------------------------------
# 3. Get conversation history
# ---------------------------------------------------------

@router.get(
    "/{conversation_id}/history",
    response_model=ConversationResponse,
)
async def get_history(
    conversation_id: int,
    user_id: int = 1,
):
    """Retrieve the complete message history of a conversation."""

    async with AsyncSessionLocal() as session:

        result = await session.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )

        conversation = result.scalar_one_or_none()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        message_result = await session.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation_id
            )
            .order_by(Message.created_at)
        )

        messages = message_result.scalars().all()

        return ConversationResponse(
            id=conversation.id,
            title=conversation.title,
            messages=[
                MessageResponse(
                    id=message.id,
                    role=message.role,
                    content=message.content,
                    created_at=message.created_at,
                    metadata=message.extra_metadata or {},
                )
                for message in messages
            ],
            created_at=conversation.created_at,
        )


# ---------------------------------------------------------
# 4. Human-in-the-loop feedback
# ---------------------------------------------------------

@router.post(
    "/{conversation_id}/feedback",
)
async def submit_feedback(
    conversation_id: int,
    request: HumanFeedbackRequest,
):
    """Resume a paused workflow after receiving human feedback."""

    # Find the latest workflow waiting for approval.
    workflow_key: Optional[str] = None

    for run_id, data in reversed(
        list(active_workflows.items())
    ):

        state = data.get("state", {})

        if (
            state.get("conversation_id") == conversation_id
            and state.get("requires_human_input")
        ):
            workflow_key = run_id
            break

    if not workflow_key:
        raise HTTPException(
            status_code=404,
            detail="No paused workflow found",
        )

    workflow_data = active_workflows[workflow_key]
    config = workflow_data["config"]

    resume_state = {
        "human_feedback": request.feedback,
        "requires_human_input": False,
        "next_action": (
            "orchestrator"
            if request.approved
            else "end"
        ),
    }

    try:
        workflow_app = await get_workflow_app()

        final_state = await workflow_app.ainvoke(
            resume_state,
            config,
        )

        # Update workflow registry.
        active_workflows[workflow_key]["state"] = final_state

        response_content = approval_message(final_state)

        # Save the resumed workflow response.
        async with AsyncSessionLocal() as session:

            assistant_msg = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=response_content,
                extra_metadata={
                    "run_id": workflow_key,
                    "agent": final_state.get("current_agent"),
                    "completed_agents": final_state.get(
                        "completed_agents", []
                    ),
                },
            )

            session.add(assistant_msg)
            await session.commit()

        # Keep the workflow registered if it needs another approval.
        if not final_state.get("requires_human_input"):
            active_workflows.pop(workflow_key, None)

        return {
            "status": (
                "paused"
                if final_state.get("requires_human_input")
                else "completed"
            ),
            "approved": request.approved,
            "response": response_content,
            "run_id": workflow_key,
        }

    except Exception:
        logger.exception(
            "Failed to resume workflow for conversation %s",
            conversation_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to resume workflow",
        )
