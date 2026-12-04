"""In-memory stand-ins for the LLM, DB tools, search and RAG so the agents can be tested offline.

They mirror the interfaces of app.integrations.tasks / calendar / search / rag.
"""
import types
from datetime import datetime, timedelta, time, date

from app.core.clock import now_local
from app.core.exceptions import CalendarConflictError, CalendarError, CalendarEventNotFoundError

_PRIORITY_RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


class FakeLLM:
    """Records every call. Returns canned text; JSON-ish prompts get '{}' so fallbacks stay inert."""
    def __init__(self):
        self.calls = []

    async def ainvoke(self, messages):
        self.calls.append(messages)
        last = messages[-1].content if messages else ""
        if "Return" in last and ("JSON" in last or "{" in last):
            return types.SimpleNamespace(content="{}")
        return types.SimpleNamespace(content="LLM-TEXT")


class FakeTaskTool:
    def __init__(self):
        self.tasks, self.next_id = [], 1

    async def create_task(self, user_id, title, description=None, priority="medium", due_date=None):
        if not title.strip():
            raise ValueError("Task title cannot be empty")
        if priority not in _PRIORITY_RANK:
            raise ValueError(f"Invalid priority: {priority}")
        t = {"id": self.next_id, "title": title.strip(), "description": description, "priority": priority,
             "status": "todo", "due_date": due_date.isoformat() if due_date else None, "completed_at": None,
             "created_at": datetime.utcnow().isoformat(), "user_id": user_id}
        self.next_id += 1
        self.tasks.append(t)
        return dict(t)

    async def get_tasks(self, user_id, status=None, priority=None, statuses=None, sort="created"):
        wanted = list(statuses) if statuses else ([status] if status else [])
        out = [dict(t) for t in reversed(self.tasks) if t["user_id"] == user_id
               and (not wanted or t["status"] in wanted) and (not priority or t["priority"] == priority)]
        if sort == "priority":
            out.sort(key=lambda t: (_PRIORITY_RANK[t["priority"]], t["due_date"] or "9999", -t["id"]))
        elif sort == "due":
            out.sort(key=lambda t: (t["due_date"] is None, t["due_date"] or "", -t["id"]))
        return out

    async def update_task(self, task_id, user_id, **updates):
        for t in self.tasks:
            if t["id"] == task_id and t["user_id"] == user_id:
                if "status" in updates:
                    t["completed_at"] = "now" if updates["status"] == "completed" else None
                for k, v in updates.items():
                    t[k] = v.isoformat() if isinstance(v, datetime) else v
                return dict(t)
        return None

    async def delete_task(self, task_id, user_id):
        before = len(self.tasks)
        self.tasks = [t for t in self.tasks if not (t["id"] == task_id and t["user_id"] == user_id)]
        return len(self.tasks) < before


class FakeCalendarStore:
    def __init__(self):
        self.events, self.next_id = [], 1

    @staticmethod
    def _ser(e):
        return {"id": str(e["id"]), "title": e["title"], "description": e["description"],
                "date": e["start"].strftime("%Y-%m-%d"), "time": e["start"].strftime("%H:%M"),
                "end_time": e["end"].strftime("%H:%M"),
                "duration_minutes": int((e["end"] - e["start"]).total_seconds() // 60),
                "attendees": e["attendees"] or None, "created_at": "now"}

    def _clashes(self, user_id, start, end, exclude=None):
        return [self._ser(e) for e in sorted(self.events, key=lambda e: e["start"])
                if e["user_id"] == user_id and e["id"] != exclude and e["start"] < end and e["end"] > start]

    @staticmethod
    def _validate(title, start, duration):
        if not title.strip():
            raise CalendarError("An event needs a title.")
        if not 5 <= duration <= 480:
            raise CalendarError("Event duration must be between 5 and 480 minutes.")
        if start < now_local() - timedelta(minutes=1):
            raise CalendarError("in the past")

    async def create_event(self, user_id, title, start, duration_minutes=60, description=None, attendees=None):
        self._validate(title, start, duration_minutes)
        end = start + timedelta(minutes=duration_minutes)
        clashes = self._clashes(user_id, start, end)
        if clashes:
            raise CalendarConflictError(title, start.strftime("%Y-%m-%d"), start.strftime("%H:%M"), clashes)
        e = {"id": self.next_id, "user_id": user_id, "title": title.strip(), "description": description,
             "start": start, "end": end, "attendees": attendees}
        self.next_id += 1
        self.events.append(e)
        return self._ser(e)

    async def list_events(self, user_id, start_date=None, end_date=None):
        out = [e for e in self.events if e["user_id"] == user_id
               and (not start_date or e["start"].date() >= start_date)
               and (not end_date or e["start"].date() <= end_date)]
        return [self._ser(e) for e in sorted(out, key=lambda e: e["start"])]

    async def get_event(self, event_id, user_id):
        for e in self.events:
            if str(e["id"]) == str(event_id) and e["user_id"] == user_id:
                return self._ser(e)
        raise CalendarEventNotFoundError(str(event_id))

    async def update_event(self, event_id, user_id, *, start=None, duration_minutes=None, title=None, description=None):
        for e in self.events:
            if str(e["id"]) == str(event_id) and e["user_id"] == user_id:
                new_start = start or e["start"]
                dur = duration_minutes or int((e["end"] - e["start"]).total_seconds() // 60)
                self._validate(title or e["title"], new_start, dur)
                new_end = new_start + timedelta(minutes=dur)
                clashes = self._clashes(user_id, new_start, new_end, exclude=e["id"])
                if clashes:
                    raise CalendarConflictError(e["title"], new_start.strftime("%Y-%m-%d"),
                                                new_start.strftime("%H:%M"), clashes)
                e.update(start=new_start, end=new_end, title=title or e["title"])
                return self._ser(e)
        raise CalendarEventNotFoundError(str(event_id))

    async def delete_event(self, event_id, user_id):
        for e in self.events:
            if str(e["id"]) == str(event_id) and e["user_id"] == user_id:
                self.events.remove(e)
                return
        raise CalendarEventNotFoundError(str(event_id))


class FakeSearch:
    def web_search(self, query, max_results=5):
        return [{"title": "Result", "url": "https://example.com/a", "snippet": f"about {query}"}]


class FakeRag:
    def __init__(self, docs=None):
        self.docs = docs or []

    def semantic_search(self, query, user_id, top_k=5):
        return self.docs
