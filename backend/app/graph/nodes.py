"""Additional node implementations and utilities."""
from app.graph.state import AgentState
import logging

logger = logging.getLogger("ai_assistant")


def human_feedback_node(state: AgentState) -> AgentState:
    """Node for human-in-the-loop interaction.
    
    This pauses the workflow and waits for human input.
    """
    logger.info("Workflow paused for human feedback")
    
    # Mark that human input is required
    state["requires_human_input"] = True
    
    # If feedback already provided, incorporate it
    if state.get("human_feedback"):
        logger.info(f"Human feedback received: {state['human_feedback']}")
        state["requires_human_input"] = False
    
    return state


def error_handler_node(state: AgentState) -> AgentState:
    """Handle errors in the workflow."""
    error = state.get("error")
    retry_count = state.get("retry_count", 0)
    
    logger.error(f"Error encountered: {error} (retry {retry_count})")
    
    # Increment retry counter
    state["retry_count"] = retry_count + 1
    
    # If too many retries, end workflow
    if state["retry_count"] > 3:
        logger.error("Max retries exceeded, ending workflow")
        state["next_action"] = "end"
        return state
    
    # Otherwise, try again
    state["next_action"] = "orchestrator"
    return state