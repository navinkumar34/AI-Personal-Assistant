"""Base class and shared helpers for workflow agents."""
from abc import ABC, abstractmethod
import asyncio
import json
import logging
import re
from typing import Any
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from app.core.llm import get_llm_client
from app.graph.state import AgentState

logger = logging.getLogger("ai_assistant")


def content_to_text(content: Any) -> str:
    """LLM content can be a str or a list of content blocks; always return clean text."""
    if isinstance(content, list):
        content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
    text = content if isinstance(content, str) else str(content)
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def json_from_text(text: str) -> Any:
    """First JSON object/array found in text (handles ```json fences and chatter), else None."""
    decoder = json.JSONDecoder()
    for pos, ch in enumerate(text or ""):
        if ch in "{[":
            try:
                return decoder.raw_decode(text[pos:])[0]
            except json.JSONDecodeError:
                continue
    return None


class BaseAgent(ABC):
    def __init__(self, name: str, description: str, system_prompt: str):
        self.name = name
        self.description = description
        self.system_prompt = system_prompt
        self.llm_client = get_llm_client()
        self.llm = self.llm_client.llm
        self.precise_llm = self.llm_client.precise_llm
        logger.info("Initialized %s agent", self.name)

    @abstractmethod
    async def execute(self, state: AgentState) -> dict[str, Any]:
        raise NotImplementedError

    # The orchestrator hands each specialist its own sub-instruction; fall back to the raw request.
    def _get_task_description(self, state: AgentState) -> str:
        for key in ("current_instruction", "task_description"):
            value = state.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return self._get_original_request(state)

    def _get_original_request(self, state: AgentState) -> str:
        task = state.get("task_description")
        if isinstance(task, str) and task.strip():
            return task.strip()
        for message in reversed(state.get("messages", [])):
            if isinstance(message, HumanMessage):
                return message.content if isinstance(message.content, str) else str(message.content)
        return ""

    def _create_messages(self, state: AgentState, user_message: str) -> list[BaseMessage]:
        history = state.get("messages", [])[-8:]
        return [SystemMessage(content=self.system_prompt), *history, HumanMessage(content=user_message)]

    async def _invoke_llm(self, messages: list[BaseMessage], precise: bool = False, retries: int = 3) -> str:
        """Call the LLM with retries (OpenRouter models rate-limit and return empty replies)."""
        llm = self.precise_llm if precise else self.llm
        last: Exception | None = None
        for attempt in range(retries):
            try:
                text = content_to_text((await llm.ainvoke(messages)).content)
                if text:
                    return text
                last = RuntimeError("LLM returned an empty response")
            except Exception as exc:  # noqa: BLE001 - provider errors vary widely
                last = exc
            logger.warning("%s: LLM attempt %d/%d failed: %s", self.name, attempt + 1, retries, last)
            if attempt < retries - 1:
                await asyncio.sleep(1.5 * (attempt + 1))
        raise last or RuntimeError("LLM call failed")

    async def _llm_json(self, system: str, prompt: str, retries: int = 2) -> Any:
        """Deterministic LLM call that must return JSON. Returns None if it can't."""
        try:
            raw = await self._invoke_llm([SystemMessage(content=system), HumanMessage(content=prompt)],
                                         precise=True, retries=retries)
        except Exception:
            logger.exception("%s: JSON extraction call failed", self.name)
            return None
        return json_from_text(raw)

    def _update_state(self, state: AgentState, response: str,
                      next_action: str = "orchestrator", record_result: bool = True,
                      **updates: Any) -> dict[str, Any]:
        # IMPORTANT: do not return the existing messages list; it uses an add reducer.
        result: dict[str, Any] = {
            "messages": [AIMessage(content=response)],
            "current_agent": self.name,
            "next_action": next_action,
        }
        if record_result:
            results = dict(state.get("agent_results", {}))
            previous = results.get(self.name)
            results[self.name] = f"{previous}\n\n{response}" if previous else response
            completed = list(state.get("completed_agents", []))
            if self.name not in completed:
                completed.append(self.name)
            result.update({
                "agent_results": results,
                "completed_agents": completed,
                "agent_steps": state.get("agent_steps", 0) + 1,
            })
        result.update(updates)
        return result
