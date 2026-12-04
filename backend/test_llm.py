"""Test LLM integration."""
import asyncio
from langchain_core.messages import HumanMessage, SystemMessage
import logging

from app.core.llm import get_llm_client
from app.core.logging import setup_logging, token_tracker

# Setup logging
setup_logging()
logger = logging.getLogger("ai_assistant")


async def test_llm():
    """Test LLM client."""
    print("=" * 60)
    print("LLM CLIENT TEST")
    print("=" * 60)
    
    # Get LLM client
    llm_client = get_llm_client()
    print("\n✅ LLM client initialized")
    
    # Test simple invocation
    print("\n🤖 Testing simple invocation...")
    messages = [
        SystemMessage(content="You are a helpful AI assistant."),
        HumanMessage(content="What is LangGraph? Answer in one sentence.")
    ]
    
    response = llm_client.invoke(messages)
    print(f"\nResponse: {response.content}")
    
    # Test with different query
    print("\n🤖 Testing task extraction...")
    messages = [
        SystemMessage(content="You are a task extraction assistant. Extract tasks from user messages."),
        HumanMessage(content="I need to finish the project report by Friday, buy groceries, and call the dentist.")
    ]
    
    response = llm_client.invoke(messages)
    print(f"\nExtracted Tasks:\n{response.content}")
    
    # Test async invocation
    print("\n🤖 Testing async invocation...")
    messages = [
        SystemMessage(content="You are a helpful assistant."),
        HumanMessage(content="Explain multi-agent systems in 2 sentences.")
    ]
    
    response = await llm_client.ainvoke(messages)
    print(f"\nAsync Response: {response.content}")
    
    # Show token usage
    print("\n📊 Token Usage Statistics:")
    stats = token_tracker.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n" + "=" * 60)
    print("✅ LLM CLIENT TEST PASSED")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_llm())
