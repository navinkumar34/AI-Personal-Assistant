"""LLM client configuration and utilities."""
from langchain_openai import ChatOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential
import logging

from .config import settings
from .logging import token_tracker

logger = logging.getLogger("ai_assistant")


class LLMClient:
    """Wrapper for LLM client with retry logic and token tracking."""
    
    def __init__(self):
        """Initialize LLM client."""
        logger.info(f"Initializing LLM client: {settings.model_name}")
        
        def build(temperature: float, max_tokens: int) -> ChatOpenAI:
            return ChatOpenAI(
                model=settings.model_name,
                openai_api_key=settings.openrouter_api_key,
                openai_api_base=settings.openrouter_base_url,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=60,
                max_retries=1,
            )

        # Conversational / writing tasks.
        self.llm = build(0.7, settings.llm_max_tokens)
        # Routing, intent and JSON extraction must be deterministic (temperature 0).
        self.precise_llm = build(0.0, 800)
        
        logger.info("✅ LLM client initialized")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    def invoke(self, messages, **kwargs):
        """Invoke LLM with retry logic.
        
        Args:
            messages: List of messages
            **kwargs: Additional arguments
            
        Returns:
            LLM response
        """
        try:
            response = self.llm.invoke(messages, **kwargs)
            
            # Track token usage if available
            if hasattr(response, 'response_metadata'):
                usage = response.response_metadata.get('usage', {})
                if usage:
                    token_tracker.add_usage(
                        prompt=usage.get('prompt_tokens', 0),
                        completion=usage.get('completion_tokens', 0)
                    )
            
            return response
            
        except Exception as e:
            logger.error(f"LLM invocation failed: {e}")
            raise
    
    async def ainvoke(self, messages, **kwargs):
        """Async invoke LLM with retry logic.
        
        Args:
            messages: List of messages
            **kwargs: Additional arguments
            
        Returns:
            LLM response
        """
        try:
            response = await self.llm.ainvoke(messages, **kwargs)
            
            # Track token usage
            if hasattr(response, 'response_metadata'):
                usage = response.response_metadata.get('usage', {})
                if usage:
                    token_tracker.add_usage(
                        prompt=usage.get('prompt_tokens', 0),
                        completion=usage.get('completion_tokens', 0)
                    )
            
            return response
            
        except Exception as e:
            logger.error(f"Async LLM invocation failed: {e}")
            raise


# Global LLM client instance
_llm_client = None

def get_llm_client() -> LLMClient:
    """Get or create global LLM client instance."""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
