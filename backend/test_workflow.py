"""Test the complete workflow."""
import asyncio
from langchain_core.messages import HumanMessage
import logging

from app.graph.workflow import get_workflow_app
from app.graph.state import AgentState
from app.core.logging import setup_logging

setup_logging()
logger = logging.getLogger("ai_assistant")


async def test_workflow():
    """Test the workflow with a sample request."""
    print("=" * 60)
    print("WORKFLOW TEST")
    print("=" * 60)
    
    # Create initial state
    initial_state: AgentState = {
        "messages": [HumanMessage(content="Create 2 tasks: finish project and buy groceries")],
        "current_agent": "orchestrator",
        "task_description": "Create tasks",
        "user_id": 1,
        "conversation_id": 1,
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
        "workflow_run_id": "test-run-1"
    }
    
    # Run workflow
    print("\n🚀 Starting workflow...\n")

    config = {"configurable": {"thread_id": "test-thread-1"}}

    workflow_app = await get_workflow_app()
    final_state = await workflow_app.ainvoke(initial_state, config)
    
    # Print results
    print("\n" + "=" * 60)
    print("WORKFLOW RESULTS")
    print("=" * 60)
    print(f"Final Agent: {final_state['current_agent']}")
    print(f"Next Action: {final_state['next_action']}")
    print(f"\nMessages ({len(final_state['messages'])})tasks:")
    for i, msg in enumerate(final_state['messages'], 1):
        print(f"{i}. [{msg.__class__.__name__}] {msg.content[:100]}...")
    
    if final_state.get('created_tasks'):
        print(f"\nCreated Tasks: {final_state['created_tasks']}")
    
    print("\n" + "=" * 60)
    print("✅ WORKFLOW TEST COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_workflow())
