"""Orchestrator agent: plans which specialists to run (and what each one should do),
then writes the final answer.

Planning is rule-based first (app.core.intents.plan_request) because it is deterministic and splits a
multi-part request into one instruction per specialist. The LLM is only asked when the rules find
nothing and the message is not obviously small talk.
"""
import json
import logging
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.base_agent import BaseAgent
from app.core.intents import SMALLTALK_RE, plan_request
from app.graph.state import AgentState

logger = logging.getLogger("ai_assistant")

SPECIALISTS = {"research", "task_manager", "knowledge", "calendar"}
AVAILABLE_AGENTS = SPECIALISTS | {"end"}
LABELS = {"research": "Research", "task_manager": "Tasks", "knowledge": "Your documents", "calendar": "Calendar"}

SYSTEM_PROMPT = """
You route requests for an AI Personal Assistant. Choose ONE of:
- research: needs current/external information from the web (news, trends, comparisons, facts you may not know)
- task_manager: create, list, complete or manage the user's to-do tasks
- knowledge: questions about the user's uploaded documents/files, or about "the document", "the author", "the file"
- calendar: create, list, reschedule or delete calendar events/meetings
- end: greetings, thanks, small talk, questions about the assistant itself, or anything answerable directly

Return ONLY JSON like {"next_action": "end"}.
"""

CHAT_PROMPT = """You are an AI Personal Assistant. Respond naturally and helpfully.

You can help with:
- Web research: find and summarize external information, with sources.
- Task management: create, list, complete and manage tasks.
- Personal knowledge: answer questions from documents the user uploads.
- Calendar: schedule, list and reschedule events/meetings (conflicts are detected).
- General conversation.

If the user greets you or asks who you are, introduce yourself warmly and briefly list these abilities.
Never claim to have performed an action you did not perform."""


class OrchestratorAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="orchestrator",
            description="Coordinates specialist agents and handles general chat",
            system_prompt=SYSTEM_PROMPT,
        )

    # ------------------------------------------------------------------ planning
    @staticmethod
    def _parse_action(response: str) -> str:
        """Extract a valid action from JSON, fenced JSON, or plain text."""
        response = (response or "").strip()
        candidates = [response]
        match = re.search(r"\{[\s\S]*?\}", response)
        if match:
            candidates.append(match.group(0))
        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    action = str(parsed.get("next_action", "")).lower().strip()
                    if action in AVAILABLE_AGENTS:
                        return action
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
        cleaned = re.sub(r"[^a-z_]", "", response.lower())
        if cleaned in AVAILABLE_AGENTS:
            return cleaned
        for action in ("task_manager", "knowledge", "calendar", "research", "end"):
            if re.search(rf"(?<![a-z_]){re.escape(action)}(?![a-z_])", response.lower()):
                return action
        logger.warning("Could not parse orchestrator action from response: %r", response)
        return "end"

    async def _make_plan(self, request: str) -> list[dict[str, str]]:
        plan = plan_request(request)
        if plan:
            return plan
        if SMALLTALK_RE.search(request):
            return []
        try:  # ambiguous request: ask the LLM which single specialist (if any) should handle it
            raw = await self._invoke_llm(
                [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=f"User request:\n{request}")],
                precise=True, retries=2)
            action = self._parse_action(raw)
        except Exception:
            logger.exception("LLM routing failed; answering directly.")
            action = "end"
        return [{"agent": action, "instruction": request}] if action in SPECIALISTS else []

    # ------------------------------------------------------------------ final answer
    async def _create_final_response(self, state: AgentState) -> str:
        request = self._get_original_request(state)
        results: dict[str, str] = state.get("agent_results", {}) or {}

        if not results:  # plain conversation
            try:
                return await self._invoke_llm(
                    [SystemMessage(content=CHAT_PROMPT),
                     HumanMessage(content=request or "Hello! Please introduce yourself.")])
            except Exception:
                logger.exception("Chat response generation failed")
                return ("Hello! I'm your AI Personal Assistant. I can research topics, manage your tasks, "
                        "answer questions about your uploaded documents, and manage your calendar. "
                        "What would you like to work on? (Note: my language model is unreachable right now, "
                        "so open-ended chat may be limited.)")

        if len(results) == 1:  # a single specialist already wrote the user-facing answer; don't let an LLM rewrite it
            return next(iter(results.values()))

        body = "\n\n".join(f"**{LABELS.get(name, name)}**\n{text}" for name, text in results.items())
        digest = "\n\n".join(f"[{LABELS.get(n, n)}]\n{t[:1500]}" for n, t in results.items())
        try:
            summary = await self._invoke_llm([
                SystemMessage(content=(
                    "Write a short bullet-point summary of what was actually completed, using ONLY the results given. "
                    "Keep IDs, dates and times exactly as written. If a result reports an error, a conflict or missing "
                    "information, say so plainly. Do not mention agents or routing.")),
                HumanMessage(content=f"User request:\n{request}\n\nResults:\n{digest}"),
            ], retries=2)
            return f"{body}\n\n**Summary**\n{summary}"
        except Exception:
            logger.exception("Summary generation failed; returning raw specialist results")
            return body

    # ------------------------------------------------------------------ graph node
    async def execute(self, state: AgentState) -> dict[str, Any]:
        request = self._get_original_request(state)
        if not request:
            msg = "I couldn't find your message. Please send your request again."
            return self._update_state(state, response=msg, next_action="end", record_result=False, final_response=msg)

        run_id = state.get("workflow_run_id")
        updates: dict[str, Any] = {}
        plan = state.get("plan")
        if plan is None or state.get("plan_run_id") != run_id:
            plan = await self._make_plan(request)
            index = 0
            updates.update(plan=plan, plan_run_id=run_id)
            logger.info("Plan for run %s: %s", run_id, [s["agent"] for s in plan] or "direct answer")
        else:
            index = state.get("plan_index", 0)

        max_steps = state.get("max_agent_steps", 8)
        if index >= len(plan) or state.get("agent_steps", 0) >= max_steps:
            final = await self._create_final_response(state)
            return self._update_state(state, response=final, next_action="end", record_result=False,
                                      final_response=final, current_instruction="", plan_index=index, **updates)

        step = plan[index]
        logger.info("Orchestrator step %d/%d -> %s", index + 1, len(plan), step["agent"])
        return self._update_state(state, response=f"Delegating to {step['agent']}.", next_action=step["agent"],
                                  record_result=False, current_instruction=step["instruction"],
                                  plan_index=index + 1, **updates)
