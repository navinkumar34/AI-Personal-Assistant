"""Task agent: list, create, complete, update and delete tasks in the application database.

Intent detection and field extraction are deterministic (see app.core.intents);
the LLM is only a fallback for phrasings the rules cannot parse.
"""
import logging
import re
from datetime import date, datetime, time
from typing import Any
from app.agents.base_agent import BaseAgent
from app.core.clock import today_local
from app.core.intents import (
    PRIORITIES, classify_task_intent, explicit_id, extract_task_items, match_candidates,
    normalize_title, parse_priority, parse_task_list_request, reference_query, strip_quoted,
)
from app.core.dateparse import parse_when
from app.graph.state import AgentState
from app.integrations.tasks import get_task_tool

logger = logging.getLogger("ai_assistant")
SYSTEM_PROMPT = "You extract structured task data from a user's request. Reply with JSON only."
PENDING = ["todo", "in_progress"]
HELP = ("I can create tasks, list them (all / pending / completed, sorted by priority or due date), "
        "mark them completed, change their priority or due date, and delete them. "
        "For example: 'Create a high priority task \"Write report\" due tomorrow'.")


def _fmt(t: dict) -> str:
    due = f", due {t['due_date'][:10]}" if t.get("due_date") else ""
    return f"- #{t['id']} [{t['priority']}] {t['title']} ({t['status']}{due})"


class TaskManagerAgent(BaseAgent):
    def __init__(self):
        super().__init__("task_manager", "Creates, lists and updates tasks", SYSTEM_PROMPT)
        self.task_tool = get_task_tool()

    # ------------------------------------------------------------------ entry
    async def execute(self, state: AgentState) -> dict[str, Any]:
        instruction = self._get_task_description(state)
        user_id = state.get("user_id", 1)
        today = today_local()
        try:
            intent = classify_task_intent(instruction)
            if intent == "unknown":
                intent = await self._llm_intent(instruction)
            handler = {"create": self._create, "list": self._list, "complete": self._complete,
                       "delete": self._delete, "update": self._update}.get(intent)
            if handler is None:
                return self._update_state(state, HELP)
            response, tasks = await handler(instruction, user_id, today)
            return self._update_state(state, response, created_tasks=tasks)
        except Exception:
            logger.exception("Task operation failed")
            return self._update_state(
                state, "I couldn't complete that task operation because of an internal error. "
                       "Please check the backend logs and try again.", error="task_manager failed")

    async def _llm_intent(self, text: str) -> str:
        data = await self._llm_json(
            SYSTEM_PROMPT, f'Classify this request as one of create, list, complete, delete, update, unknown.\n'
                           f'Request: {text}\nReturn {{"intent": "..."}}')
        intent = str(data.get("intent", "")).lower() if isinstance(data, dict) else ""
        return intent if intent in {"create", "list", "complete", "delete", "update"} else "unknown"

    # ------------------------------------------------------------------ create
    async def _create(self, text: str, user_id: int, today: date):
        items = extract_task_items(text, today) or await self._llm_items(text, today)
        if not items:
            return ("I couldn't tell what the task should be called. Try: "
                    "'Create a task called \"Write report\" with high priority, due tomorrow'."), []
        created, failed = [], []
        for item in items:
            try:
                due = datetime.combine(item["due_date"], time.min) if item.get("due_date") else None
                created.append(await self.task_tool.create_task(
                    user_id=user_id, title=item["title"], description=item.get("description"),
                    priority=item.get("priority") or "medium", due_date=due))
            except ValueError as exc:
                failed.append(f"{item.get('title')}: {exc}")
        lines = [f"- #{t['id']} {t['title']} [{t['priority']}]" + (f", due {t['due_date'][:10]}" if t["due_date"] else "")
                 + (f"\n  Description: {t['description']}" if t.get("description") else "") for t in created]
        head = f"Created {len(created)} task{'s' if len(created) != 1 else ''}:\n" if created else ""
        tail = ("\nCould not create: " + "; ".join(failed)) if failed else ""
        return head + "\n".join(lines) + tail, created

    async def _llm_items(self, text: str, today: date) -> list[dict]:
        tomorrow = date.fromordinal(today.toordinal() + 1)
        data = await self._llm_json(
            SYSTEM_PROMPT,
            f"Today is {today.isoformat()} and tomorrow is {tomorrow.isoformat()}.\nUser request: {text}\n"
            'Return a JSON array of objects {"title": str, "description": str|null, "priority": "low|medium|high|urgent", '
            '"due_date": "YYYY-MM-DD"|null} for the tasks the user wants created. Do not invent tasks.')
        if isinstance(data, dict):
            data = [data]
        items = []
        for d in data if isinstance(data, list) else []:
            if not isinstance(d, dict) or not str(d.get("title", "")).strip():
                continue
            due = None
            try:
                due = date.fromisoformat(str(d["due_date"])[:10]) if d.get("due_date") else None
            except ValueError:
                pass
            pr = str(d.get("priority") or "medium").lower()
            items.append({"title": str(d["title"]).strip(), "description": d.get("description"),
                          "priority": pr if pr in PRIORITIES else "medium", "due_date": due})
        return items

    # ------------------------------------------------------------------ list
    async def _list(self, text: str, user_id: int, today: date):
        req = parse_task_list_request(text)
        both = req["want_pending"] == req["want_completed"]  # both asked, or neither -> everything
        statuses = None if both else (PENDING if req["want_pending"] else ["completed"])
        tasks = await self.task_tool.get_tasks(user_id=user_id, statuses=statuses,
                                               priority=req["priority"], sort=req["sort"])
        order = {"priority": " (sorted by priority)", "due": " (sorted by due date)"}.get(req["sort"], "")
        if not tasks:
            what = "pending " if statuses == PENDING else "completed " if statuses == ["completed"] else ""
            return f"You have no {what}tasks.", []
        if both:
            pend = [t for t in tasks if t["status"] in PENDING]
            done = [t for t in tasks if t["status"] == "completed"]
            other = [t for t in tasks if t["status"] == "cancelled"]
            parts = []
            for label, group in (("Pending", pend), ("Completed", done), ("Cancelled", other)):
                if group or label != "Cancelled":
                    parts.append(f"{label} ({len(group)}){order if label == 'Pending' else ''}:\n"
                                 + ("\n".join(_fmt(t) for t in group) if group else "- none"))
            return "\n\n".join(parts), tasks
        label = "Pending" if statuses == PENDING else "Completed"
        return f"{label} tasks ({len(tasks)}){order}:\n" + "\n".join(_fmt(t) for t in tasks), tasks

    # ------------------------------------------------------------------ find a task the user refers to
    async def _resolve(self, text: str, user_id: int, today: date, prefer_open: bool):
        """-> (matches, error_message)"""
        everything = await self.task_tool.get_tasks(user_id=user_id)
        tid = explicit_id(text, "task")
        if tid is not None:
            hit = [t for t in everything if t["id"] == tid]
            return (hit, None) if hit else ([], f"I couldn't find task #{tid} in your account.")
        query = reference_query(text, today)
        if not query:
            return [], "Which task do you mean? Please give its title in quotes or its #id."
        matches = match_candidates(query, everything)
        if prefer_open:
            open_matches = [t for t in matches if t["status"] in PENDING]
            matches = open_matches or matches
        if not matches:
            open_list = "\n".join(_fmt(t) for t in everything if t["status"] in PENDING)
            return [], (f"I couldn't find a task matching \"{query}\"."
                        + (f" Your open tasks:\n{open_list}" if open_list else ""))
        if len({normalize_title(t["title"]) for t in matches}) > 1:
            return [], ("Several tasks match - which one do you mean?\n" + "\n".join(_fmt(t) for t in matches))
        return matches, None

    async def _complete(self, text: str, user_id: int, today: date):
        matches, err = await self._resolve(text, user_id, today, prefer_open=True)
        if err:
            return err, []
        todo = [t for t in matches if t["status"] != "completed"]
        if not todo:
            return f"\"{matches[0]['title']}\" (#{matches[0]['id']}) is already completed.", matches
        done = [await self.task_tool.update_task(t["id"], user_id, status="completed") for t in todo]
        done = [d for d in done if d]
        lines = "\n".join(f"- #{d['id']} {d['title']} -> {d['status']}" for d in done)
        return f"Marked as completed:\n{lines}", done

    async def _delete(self, text: str, user_id: int, today: date):
        matches, err = await self._resolve(text, user_id, today, prefer_open=False)
        if err:
            return err, []
        for t in matches:
            await self.task_tool.delete_task(t["id"], user_id)
        return "Deleted:\n" + "\n".join(f"- #{t['id']} {t['title']}" for t in matches), []

    async def _update(self, text: str, user_id: int, today: date):
        matches, err = await self._resolve(text, user_id, today, prefer_open=True)
        if err:
            return err, []
        plain = strip_quoted(text)
        changes: dict[str, Any] = {}
        m = re.search(r"\bto\s+(low|medium|high|urgent)\b", plain, re.I)
        pr = (m[1].lower() if m else None) or parse_priority(plain)
        if pr:
            changes["priority"] = pr
        when = parse_when(plain, today)
        if when.date:
            changes["due_date"] = datetime.combine(when.date, time.min)
        if not changes:
            return ("What should I change? I can update a task's priority (low/medium/high/urgent) "
                    "or its due date."), matches
        updated = [await self.task_tool.update_task(t["id"], user_id, **changes) for t in matches]
        updated = [u for u in updated if u]
        return "Updated:\n" + "\n".join(_fmt(u) for u in updated), updated
