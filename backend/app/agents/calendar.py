"""Calendar specialist: create, list, reschedule and delete events (stored in the app database).

Dates/times are resolved deterministically (app.core.dateparse) - LLMs are unreliable at
"what is tomorrow" - and the LLM is only used to fill gaps the rules could not parse.
"""
import logging
from datetime import date, datetime, time, timedelta
from typing import Any
from app.agents.base_agent import BaseAgent
from app.core.clock import today_local
from app.core.exceptions import CalendarConflictError, CalendarError, CalendarEventNotFoundError
from app.core.intents import (
    classify_calendar_intent, explicit_id, match_candidates, normalize_title, parse_event_request,
    parse_list_window, parse_reschedule, reference_query,
)
from app.graph.state import AgentState
from app.integrations.calendar import get_calendar_store

logger = logging.getLogger("ai_assistant")
SYSTEM_PROMPT = "You extract structured calendar event data from a user's request. Reply with JSON only."
HELP = ("I can schedule events (with conflict detection), list upcoming events, reschedule an event, "
        "and delete one. For example: 'Schedule a meeting called \"Design review\" tomorrow from "
        "2:00 PM to 3:00 PM'.")


def _day(d: str) -> str:
    return datetime.strptime(d, "%Y-%m-%d").strftime("%a %d %b %Y")


def _line(e: dict) -> str:
    return f"- {e['time']}-{e['end_time']}  {e['title']} ({e['duration_minutes']} min) [#{e['id']}]"


class CalendarAgent(BaseAgent):
    def __init__(self):
        super().__init__("calendar", "Lists, schedules and reschedules calendar events", SYSTEM_PROMPT)
        self.store = get_calendar_store()

    async def execute(self, state: AgentState) -> dict[str, Any]:
        instruction = self._get_task_description(state)
        user_id = state.get("user_id", 1)
        today = today_local()
        try:
            intent = classify_calendar_intent(instruction)
            if intent == "unknown":
                intent = await self._llm_intent(instruction)
            handler = {"create": self._create, "list": self._list,
                       "update": self._reschedule, "delete": self._delete}.get(intent)
            if handler is None:
                return self._update_state(state, HELP)
            response, events = await handler(instruction, user_id, today)
            return self._update_state(state, response, calendar_events=events)
        except CalendarConflictError as exc:  # safety net; handlers normally catch this
            return self._update_state(state, exc.message)
        except CalendarError as exc:
            return self._update_state(state, exc.message)
        except Exception:
            logger.exception("Calendar operation failed")
            return self._update_state(
                state, "I couldn't complete the calendar operation because of an internal error. "
                       "Please check the backend logs and try again.", error="calendar failed")

    async def _llm_intent(self, text: str) -> str:
        data = await self._llm_json(
            SYSTEM_PROMPT, f'Classify this request as one of create, list, update, delete, unknown.\n'
                           f'Request: {text}\nReturn {{"intent": "..."}}')
        intent = str(data.get("intent", "")).lower() if isinstance(data, dict) else ""
        return intent if intent in {"create", "list", "update", "delete"} else "unknown"

    # ------------------------------------------------------------------ create
    async def _create(self, text: str, user_id: int, today: date):
        ev = parse_event_request(text, today)
        if not (ev["title"] and ev["date"] and ev["time"]):
            ev = await self._fill_with_llm(text, today, ev)
        missing = [n for n, k in (("a title", "title"), ("a date", "date"), ("a start time", "time")) if not ev[k]]
        if missing:
            return ("To schedule that I still need " + ", ".join(missing) +
                    ". For example: 'Schedule \"Team sync\" tomorrow at 3:00 PM for 30 minutes'."), []
        duration = ev["duration_minutes"] or 60
        start = datetime.combine(ev["date"], ev["time"])
        try:
            saved = await self.store.create_event(user_id, ev["title"], start, duration,
                                                  description=ev["description"], attendees=ev["attendees"])
        except CalendarConflictError as exc:
            lines = "\n".join(f"- '{c['title']}' {c['time']}-{c['end_time']}" for c in exc.conflicts)
            end = (start + timedelta(minutes=duration)).strftime("%H:%M")
            return (f"Scheduling conflict: '{ev['title']}' ({start:%H:%M}-{end} on {_day(start.strftime('%Y-%m-%d'))}) "
                    f"overlaps with:\n{lines}\nI did not schedule it. Tell me another time and I'll book it."), []
        extra = f"\nDescription: {saved['description']}" if saved.get("description") else ""
        return (f"Scheduled '{saved['title']}' on {_day(saved['date'])}, {saved['time']}-{saved['end_time']} "
                f"({saved['duration_minutes']} min). ID: {saved['id']}{extra}"), [saved]

    async def _fill_with_llm(self, text: str, today: date, ev: dict) -> dict:
        tomorrow = today + timedelta(days=1)
        data = await self._llm_json(
            SYSTEM_PROMPT,
            f"Today is {today.isoformat()} ({today:%A}); tomorrow is {tomorrow.isoformat()}.\nUser request: {text}\n"
            'Return one JSON object {"title": str|null, "date": "YYYY-MM-DD"|null, "time": "HH:MM" (24h)|null, '
            '"duration_minutes": int|null, "description": str|null}. Use null for anything the user did not state; never guess.')
        if not isinstance(data, dict):
            return ev
        ev = dict(ev)
        if not ev["title"] and str(data.get("title") or "").strip():
            ev["title"] = str(data["title"]).strip()
        if not ev["date"] and data.get("date"):
            try:
                ev["date"] = date.fromisoformat(str(data["date"])[:10])
            except ValueError:
                pass
        if not ev["time"] and data.get("time"):
            try:
                ev["time"] = datetime.strptime(str(data["time"])[:5], "%H:%M").time()
            except ValueError:
                pass
        if not ev["duration_minutes"] and isinstance(data.get("duration_minutes"), int):
            ev["duration_minutes"] = data["duration_minutes"]
        if not ev["description"] and data.get("description"):
            ev["description"] = str(data["description"])
        return ev

    # ------------------------------------------------------------------ list
    async def _list(self, text: str, user_id: int, today: date):
        start, end = parse_list_window(text, today)
        events = await self.store.list_events(user_id, start, end)
        span = _day(start.isoformat()) if start == end else f"{_day(start.isoformat())} to {_day(end.isoformat())}"
        if not events:
            return f"You have no events on your calendar for {span}.", []
        out, current = [f"Your events for {span} ({len(events)}):"], None
        for e in events:
            if e["date"] != current:
                current = e["date"]
                out.append(f"\n{_day(current)}")
            out.append(_line(e))
        return "\n".join(out), events

    # ------------------------------------------------------------------ find an event the user refers to
    async def _resolve(self, text: str, user_id: int, today: date):
        events = await self.store.list_events(user_id, today - timedelta(days=1), today + timedelta(days=730))
        eid = explicit_id(text, "event|meeting|evt")
        if eid is not None:
            hit = [e for e in events if e["id"] == str(eid)]
            return (hit, None) if hit else ([], f"I couldn't find event #{eid}.")
        query = reference_query(text, today)
        if not query:
            return [], "Which event do you mean? Please give its title in quotes."
        matches = match_candidates(query, events)
        if not matches:
            upcoming = "\n".join(f"- {_day(e['date'])} {e['time']} {e['title']} [#{e['id']}]" for e in events[:10])
            return [], f"I couldn't find an event matching \"{query}\"." + (f" Upcoming events:\n{upcoming}" if upcoming else "")
        if len({normalize_title(e["title"]) for e in matches}) > 1 or len(matches) > 1:
            return [], "Several events match - which one?\n" + "\n".join(
                f"- {_day(e['date'])} {e['time']} {e['title']} [#{e['id']}]" for e in matches)
        return matches, None

    async def _reschedule(self, text: str, user_id: int, today: date):
        matches, err = await self._resolve(text, user_id, today)
        if err:
            return err, []
        old = matches[0]
        when = parse_reschedule(text, today)
        if not (when.date or when.start):
            return (f"When should I move '{old['title']}'? e.g. 'Reschedule \"{old['title']}\" to 2:00 PM tomorrow'."), [old]
        old_start = datetime.strptime(f"{old['date']} {old['time']}", "%Y-%m-%d %H:%M")
        new_start = datetime.combine(when.date or old_start.date(), when.start or old_start.time())
        try:
            saved = await self.store.update_event(old["id"], user_id, start=new_start,
                                                  duration_minutes=when.duration_minutes)
        except CalendarConflictError as exc:
            lines = "\n".join(f"- '{c['title']}' {c['time']}-{c['end_time']}" for c in exc.conflicts)
            return (f"Scheduling conflict: moving '{old['title']}' to {new_start:%a %d %b %H:%M} overlaps with:\n"
                    f"{lines}\nThe event was left unchanged."), [old]
        return (f"Rescheduled '{saved['title']}' from {_day(old['date'])} {old['time']} to "
                f"{_day(saved['date'])}, {saved['time']}-{saved['end_time']}. ID: {saved['id']}"), [saved]

    async def _delete(self, text: str, user_id: int, today: date):
        matches, err = await self._resolve(text, user_id, today)
        if err:
            return err, []
        ev = matches[0]
        try:
            await self.store.delete_event(ev["id"], user_id)
        except CalendarEventNotFoundError:
            return f"Event #{ev['id']} no longer exists.", []
        return f"Deleted '{ev['title']}' ({_day(ev['date'])} {ev['time']}).", []
