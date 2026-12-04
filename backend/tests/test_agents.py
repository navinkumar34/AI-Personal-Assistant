"""End-to-end agent tests with a fake LLM and in-memory tools (no API key, DB, Qdrant or network).

They replay exactly what the LangGraph graph does: orchestrator -> specialist -> orchestrator ... -> end.
Run:  cd backend && pytest tests -q
"""
import asyncio
import sys
import types
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from tests import fakes

# ---- swap heavy modules for fakes BEFORE the agents are imported
LLM = fakes.FakeLLM()
_llm_mod = types.ModuleType("app.core.llm")
_llm_mod.get_llm_client = lambda: types.SimpleNamespace(llm=LLM, precise_llm=LLM)
sys.modules["app.core.llm"] = _llm_mod

TASKS, CAL, RAG = fakes.FakeTaskTool(), fakes.FakeCalendarStore(), fakes.FakeRag()
for name, attr, obj in (("app.integrations.tasks", "get_task_tool", TASKS),
                        ("app.integrations.calendar", "get_calendar_store", CAL),
                        ("app.integrations.search", "get_search_tool", fakes.FakeSearch()),
                        ("app.integrations.rag", "get_rag_tool", RAG)):
    mod = types.ModuleType(name)
    setattr(mod, attr, lambda o=obj: o)
    if name.endswith("search"):
        mod.SearchUnavailableError = RuntimeError
    sys.modules[name] = mod

from langchain_core.messages import HumanMessage  # noqa: E402
import app.core.clock as clock  # noqa: E402

clock._tz = ZoneInfo("Asia/Kolkata")

from app.agents.calendar import CalendarAgent  # noqa: E402
from app.agents.knowledge import KnowledgeAgent  # noqa: E402
from app.agents.orchestrator import OrchestratorAgent  # noqa: E402
from app.agents.research import ResearchAgent  # noqa: E402
from app.agents.task_manager import TaskManagerAgent  # noqa: E402

AGENTS = {"orchestrator": OrchestratorAgent(), "research": ResearchAgent(), "task_manager": TaskManagerAgent(),
          "knowledge": KnowledgeAgent(), "calendar": CalendarAgent()}


@pytest.fixture(autouse=True)
def fresh():
    TASKS.tasks, TASKS.next_id, CAL.events, CAL.next_id, LLM.calls = [], 1, [], 1, []
    RAG.docs = []


def chat(request: str, final_state: dict | None = None) -> str:
    """Run one user message through the same loop the graph runs; return the reply text."""
    run_id = str(uuid.uuid4())
    state = {"messages": [HumanMessage(content=request)], "task_description": request, "user_id": 1,
             "agent_results": {}, "completed_agents": [], "agent_steps": 0, "plan": None, "plan_index": 0,
             "plan_run_id": None, "current_instruction": "", "workflow_run_id": run_id, "next_action": "orchestrator"}

    async def go():
        node = "orchestrator"
        for _ in range(12):
            update = await AGENTS[node].execute(state)
            state["messages"] = state["messages"] + update.pop("messages", [])
            state.update(update)
            if state["next_action"] == "end":
                return state["final_response"]
            node = "orchestrator" if node != "orchestrator" else state["next_action"]
        raise AssertionError("workflow did not terminate")

    out = asyncio.run(go())
    if final_state is not None:
        final_state.update(state)
    return out


def tomorrow() -> str:
    return (clock.today_local() + timedelta(days=1)).isoformat()


# ----------------------------------------------------------------------------- 1-3 orchestrator
def test_01_general_chat_uses_no_specialist():
    st = {}
    assert chat("Hi AI Personal Assistant! Introduce yourself and explain what you can help me with.", st) == "LLM-TEXT"
    assert st["completed_agents"] == []


def test_02_routes_to_research():
    st = {}
    chat("Find the latest developments in artificial intelligence and give me a short summary.", st)
    assert st["completed_agents"] == ["research"]


def test_03_research_then_task():
    st = {}
    out = chat("Research the top 5 AI productivity tools, compare their features, and create a task for me to evaluate the best 3 tools tomorrow.", st)
    assert st["completed_agents"] == ["research", "task_manager"]
    (t,) = TASKS.tasks
    assert t["title"] == "Evaluate the best 3 tools" and t["due_date"].startswith(tomorrow())
    assert "**Research**" in out and "**Tasks**" in out and f"#{t['id']}" in out


# ----------------------------------------------------------------------------- 7-11 tasks
def test_07_create_high_priority_task_with_description_and_due_date():
    out = chat('Create a high-priority task called "Complete AI Personal Assistant backend integration" with a description saying '
               'I need to connect all agents with the frontend. Set the due date to tomorrow.')
    (t,) = TASKS.tasks
    assert (t["title"], t["priority"], t["status"]) == ("Complete AI Personal Assistant backend integration", "high", "todo")
    assert t["description"] == "I need to connect all agents with the frontend"
    assert t["due_date"].startswith(tomorrow())
    assert "#1" in out and "Created 1 task" in out
    assert LLM.calls == []  # fully deterministic: no LLM involved


def test_08_list_pending_sorted_by_priority():
    chat('Create these three tasks:\n1. Finish frontend integration – High priority\n2. Test RAG pipeline – High priority\n3. Update project documentation – Medium priority')
    asyncio.run(TASKS.create_task(1, "Low thing", priority="low"))
    asyncio.run(TASKS.create_task(1, "Urgent thing", priority="urgent"))
    asyncio.run(TASKS.update_task(2, 1, status="completed"))
    out = chat("Show me all my pending tasks, sorted by priority.")
    lines = [l for l in out.splitlines() if l.startswith("- #")]
    assert [l.split("] ")[1].split(" (")[0] for l in lines] == [
        "Urgent thing", "Finish frontend integration", "Update project documentation", "Low thing"]
    assert "Test RAG pipeline" not in out


def test_09_create_three_tasks_and_none_gets_completed():
    out = chat('Create these three tasks:\n1. Finish frontend integration – High priority\n2. Test RAG pipeline – High priority\n3. Update project documentation – Medium priority')
    assert [(t["title"], t["priority"], t["status"]) for t in TASKS.tasks] == [
        ("Finish frontend integration", "high", "todo"), ("Test RAG pipeline", "high", "todo"),
        ("Update project documentation", "medium", "todo")]
    assert "Created 3 tasks" in out


def test_10_complete_task_by_title_and_11_followup_query():
    chat('Create these three tasks:\n1. Finish frontend integration – High priority\n2. Test RAG pipeline – High priority\n3. Update project documentation – Medium priority')
    out = chat('Mark "Test RAG pipeline" as completed.')
    assert [t["status"] for t in TASKS.tasks] == ["todo", "completed", "todo"]
    assert "#2 Test RAG pipeline" in out
    out = chat("Which tasks have I completed, and which tasks are still pending?")
    assert "Pending (2)" in out and "Completed (1)" in out
    assert out.index("Completed (1)") < out.index("Test RAG pipeline") or "Test RAG pipeline" in out.split("Completed (1)")[1]


def test_complete_unknown_task_is_reported_not_faked():
    chat('Create a task called "Buy milk"')
    out = chat('Mark "Fly to the moon" as completed.')
    assert "couldn't find" in out.lower() and TASKS.tasks[0]["status"] == "todo"


# ----------------------------------------------------------------------------- 16-19 calendar
def test_16_create_event_with_description():
    out = chat('Schedule a meeting called "AI Personal Assistant Project Review" for tomorrow from 10:00 AM to 11:00 AM. '
               'Add the description "Review backend and frontend integration".')
    (e,) = CAL.events
    assert (e["title"], e["description"]) == ("AI Personal Assistant Project Review", "Review backend and frontend integration")
    assert (e["start"].strftime("%Y-%m-%d %H:%M"), e["end"].strftime("%H:%M")) == (f"{tomorrow()} 10:00", "11:00")
    assert "Scheduled 'AI Personal Assistant Project Review'" in out and "10:00-11:00" in out
    assert LLM.calls == []


def _two_meetings():
    chat('Schedule a meeting called "AI Personal Assistant Project Review" for tomorrow from 10:00 AM to 11:00 AM. Add the description "Review backend and frontend integration".')


def test_17_list_upcoming_events_chronologically():
    _two_meetings()
    chat('Schedule a meeting called "Late sync" tomorrow from 5:00 PM to 5:30 PM.')
    chat('Schedule a meeting called "Early sync" tomorrow from 8:00 AM to 8:30 AM.')
    out = chat("Show me all my upcoming calendar events for the next 7 days.")
    assert out.index("Early sync") < out.index("AI Personal Assistant Project Review") < out.index("Late sync")
    assert "(3)" in out


def test_17_list_with_no_events():
    assert "no events" in chat("Show me all my upcoming calendar events for the next 7 days.").lower()


def test_18_conflict_is_detected_and_not_saved():
    _two_meetings()
    out = chat('Schedule another meeting called "Backend Testing" tomorrow from 10:30 AM to 11:30 AM.')
    assert "conflict" in out.lower() and "AI Personal Assistant Project Review" in out and "did not schedule" in out
    assert len(CAL.events) == 1


def test_19_reschedule_updates_instead_of_duplicating():
    _two_meetings()
    out = chat('Reschedule my "AI Personal Assistant Project Review" meeting to 2:00 PM tomorrow.')
    (e,) = CAL.events
    assert e["start"].strftime("%Y-%m-%d %H:%M") == f"{tomorrow()} 14:00" and e["end"].strftime("%H:%M") == "15:00"
    assert "Rescheduled" in out


def test_calendar_missing_details_asks_user_not_guess():
    out = chat('Schedule a meeting called "Standup"')
    assert "still need" in out and CAL.events == []


def test_delete_event():
    _two_meetings()
    assert "Deleted" in chat('Cancel my "AI Personal Assistant Project Review" meeting')
    assert CAL.events == []


# ----------------------------------------------------------------------------- 12-15 knowledge
def test_14_knowledge_answer_uses_retrieved_docs():
    RAG.docs = [{"text": "Challenge: X", "metadata": {"source_file": "brief.md"}, "score": 0.5}]
    st = {}
    chat("What are the main challenges mentioned in my uploaded document, and what solutions does it recommend?", st)
    assert st["completed_agents"] == ["knowledge"]
    assert any("brief.md" in c[-1].content for c in LLM.calls)  # excerpts + source reached the LLM


def test_15_out_of_context_with_no_chunks_says_not_found():
    out = chat("What is the author's personal phone number?")
    assert "couldn't find" in out.lower()


# ----------------------------------------------------------------------------- 20 full workflow
def test_20_complete_productivity_workflow():
    st = {}
    out = chat(
        "I want to improve my knowledge of AI agents.\n\nFirst, research the top 5 AI agent frameworks and compare them.\n\n"
        "Then, create three tasks for me:\n1. Study LangGraph\n2. Study CrewAI\n3. Build a small multi-agent project\n\n"
        "Schedule a 30-minute review meeting for tomorrow at 4:00 PM.\n\nFinally, give me a summary of everything you completed.", st)
    assert st["completed_agents"] == ["research", "task_manager", "calendar"]
    assert [(t["title"], t["status"]) for t in TASKS.tasks] == [
        ("Study LangGraph", "todo"), ("Study CrewAI", "todo"), ("Build a small multi-agent project", "todo")]
    (e,) = CAL.events
    assert (e["title"], e["start"].strftime("%Y-%m-%d %H:%M"), e["end"].strftime("%H:%M")) == (
        "Review Meeting", f"{tomorrow()} 16:00", "16:30")
    for section in ("**Research**", "**Tasks**", "**Calendar**", "**Summary**"):
        assert section in out


def test_follow_up_message_gets_a_fresh_plan():
    st = {}
    chat('Create a task called "One"', st)
    chat("Hello!", st)  # new run on a fresh state: must not reuse the old plan
    assert st["completed_agents"] == []


def test_multi_action_same_agent_runs_every_action():
    out = chat('Create an urgent task called "Prepare demo slides". After that, show me all my pending tasks '
               'sorted by priority, and show my calendar events for the next 3 days.')
    assert [t["title"] for t in TASKS.tasks] == ["Prepare demo slides"]
    assert "Created 1 task" in out and "Pending tasks (1)" in out and "no events" in out.lower()
