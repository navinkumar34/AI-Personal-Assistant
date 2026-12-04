"""Web research specialist using DuckDuckGo search."""
import asyncio
import logging
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.base_agent import BaseAgent
from app.graph.state import AgentState
from app.integrations.search import (
    SearchUnavailableError,
    get_search_tool,
)

logger = logging.getLogger("ai_assistant")

SYSTEM_PROMPT = """You are the web research agent for an AI Personal Assistant.
Use only the supplied search results. Do not invent facts, dates, statistics,
quotes, or sources. Distinguish confirmed information from uncertainty.
For every important claim, cite the source number and include its URL.
If the supplied results are insufficient or outdated, say so clearly.
"""


class ResearchAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            "research",
            "Searches the public web using DuckDuckGo search",
            SYSTEM_PROMPT,
        )
        self.search_tool = get_search_tool()

    async def _search_query(self, instruction: str) -> str:
        """Search engines work badly with long multi-sentence prompts; condense them."""
        text = re.sub(r"\s+", " ", instruction).strip()
        if len(text) <= 120:
            return text
        data = await self._llm_json(
            "You write web search queries. Reply with JSON only.",
            f'Write one concise web search query (max 12 words) for this request.\nRequest: {text}\n'
            'Return {"query": "..."}', retries=1)
        q = str(data.get("query", "")).strip() if isinstance(data, dict) else ""
        return q or text[:120]

    async def execute(self, state: AgentState) -> dict[str, Any]:
        instruction = self._get_task_description(state)
        query = await self._search_query(instruction) if instruction else ""

        if not query:
            response = "Please tell me what topic you would like me to research."
            return self._update_state(state, response, search_results=[])

        try:
            results = await asyncio.to_thread(self.search_tool.web_search, query=query, max_results=5)
        except SearchUnavailableError as exc:
            logger.exception("Web search provider is unavailable")
            response = (
                "I couldn't reach the DuckDuckGo search service. "
                "This is usually a network, DNS, rate-limit, or provider-availability "
                "problem. No paid search API key is configured or required. "
                f"Technical detail: {exc}"
            )
            return self._update_state(
                state,
                response,
                search_results=[],
            )
        except Exception as exc:
            logger.exception("Unexpected research search error")
            response = (
                "The research search failed unexpectedly. "
                f"Technical detail: {type(exc).__name__}: {exc}"
            )
            return self._update_state(state, response, search_results=[])

        if not results:
            response = (
                "DuckDuckGo responded successfully but returned no results for "
                f"'{query}'. Try a more specific or shorter search phrase."
            )
            return self._update_state(state, response, search_results=[])

        result_block = "\n\n".join(
            f"[{index}] {item.get('title', 'Untitled')}\n"
            f"URL: {item.get('url', '')}\n"
            f"{item.get('snippet', '')}"
            for index, item in enumerate(results, start=1)
        )

        prompt = (
            f"Original research request: {instruction}\n\n"
            f"Search results:\n{result_block}\n\n"
            "Answer the user's request using these results. Cite sources as "
            "[1], [2], etc. Include their URLs. Do not claim you verified details "
            "that are not present in the snippets."
        )

        try:
            response = await self._invoke_llm([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
        except Exception:
            logger.exception("Research synthesis failed")
            response = (
                "I found these web results, but the language model could not "
                "summarize them. Here are the raw results:\n\n"
                + result_block
            )

        return self._update_state(
            state,
            response,
            search_results=results,
        )
