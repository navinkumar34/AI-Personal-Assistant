"""Unit tests for the deterministic rules (no LLM, no DB, no network needed).

Run:  cd backend && pytest tests/test_rules.py -q
"""
from datetime import date, time

import pytest

from app.core.dateparse import parse_when
from app.core.intents import (
    classify_calendar_intent, classify_task_intent, detect_agent, extract_task_items,
    match_candidates, parse_event_request, parse_list_window, parse_reschedule,
    parse_task_list_request, plan_request,
)

TODAY = date(2026, 12, 3)       # a Thursday
TOMORROW = date(2026, 12, 4)

P = {  # the 20 prompts from the AI Personal Assistant test sheet
    1: "Hi AI Personal Assistant! Introduce yourself and explain what you can help me with.",
    2: "Find the latest developments in artificial intelligence and give me a short summary.",
    3: "Research the top 5 AI productivity tools, compare their features, and create a task for me to evaluate the best 3 tools tomorrow.",
    4: "Research the top 5 AI trends in 2026. Explain each trend with examples and provide sources.",
    5: "Compare LangChain, LangGraph, and CrewAI. Explain their architecture, advantages, disadvantages, and best use cases.",
    6: "Research how companies are using RAG (Retrieval-Augmented Generation) in enterprise applications. Give me 5 real-world use cases.",
    7: 'Create a high-priority task called "Complete AI Personal Assistant backend integration" with a description saying I need to connect all agents with the frontend. Set the due date to tomorrow.',
    8: "Show me all my pending tasks, sorted by priority.",
    9: "Create these three tasks:\n1. Finish frontend integration – High priority\n2. Test RAG pipeline – High priority\n3. Update project documentation – Medium priority",
    10: 'Mark "Test RAG pipeline" as completed.',
    11: "Which tasks have I completed, and which tasks are still pending?",
    12: "Summarize the document I uploaded. Give me the 10 most important points.",
    13: "Find the section that explains the main objectives of this document. Explain it in simple language.",
    14: "What are the main challenges mentioned in my uploaded document, and what solutions does it recommend?",
    15: "What is the author's personal phone number?",
    16: 'Schedule a meeting called "AI Personal Assistant Project Review" for tomorrow from 10:00 AM to 11:00 AM. Add the description "Review backend and frontend integration".',
    17: "Show me all my upcoming calendar events for the next 7 days.",
    18: 'Schedule another meeting called "Backend Testing" tomorrow from 10:30 AM to 11:30 AM.',
    19: 'Reschedule my "AI Personal Assistant Project Review" meeting to 2:00 PM tomorrow.',
    20: ("I want to improve my knowledge of AI agents.\n\nFirst, research the top 5 AI agent frameworks and compare them.\n\n"
         "Then, create three tasks for me:\n1. Study LangGraph\n2. Study CrewAI\n3. Build a small multi-agent project\n\n"
         "Schedule a 30-minute review meeting for tomorrow at 4:00 PM.\n\nFinally, give me a summary of everything you completed."),
}


def agents(n):
    return [s["agent"] for s in plan_request(P[n])]


# ------------------------------------------------------------------ routing (tests 1-6, 12-15 + all others)
@pytest.mark.parametrize("n,expected", [
    (1, []), (2, ["research"]), (3, ["research", "task_manager"]), (4, ["research"]), (5, ["research"]),
    (6, ["research"]), (7, ["task_manager"]), (8, ["task_manager"]), (9, ["task_manager"]),
    (10, ["task_manager"]), (11, ["task_manager"]), (12, ["knowledge"]), (13, ["knowledge"]),
    (14, ["knowledge"]), (15, ["knowledge"]), (16, ["calendar"]), (17, ["calendar"]), (18, ["calendar"]),
    (19, ["calendar"]), (20, ["research", "task_manager", "calendar"]),
])
def test_routing(n, expected):
    assert agents(n) == expected


def test_workflow_instructions_are_split_per_agent():
    steps = plan_request(P[20])
    assert "research" in steps[0]["instruction"].lower() and "task" not in steps[0]["instruction"].lower()
    assert "Study LangGraph" in steps[1]["instruction"] and "Build a small multi-agent project" in steps[1]["instruction"]
    assert "30-minute" in steps[2]["instruction"] and "summary" not in steps[2]["instruction"].lower()
    s3 = plan_request(P[3])
    assert "evaluate the best 3 tools" in s3[1]["instruction"] and "Research" in s3[0]["instruction"]


# ------------------------------------------------------------------ tasks
def test_task_create_single_with_due_date_and_priority():  # test 7
    assert classify_task_intent(P[7]) == "create"
    (t,) = extract_task_items(P[7], TODAY)
    assert t["title"] == "Complete AI Personal Assistant backend integration"
    assert t["priority"] == "high"
    assert t["description"] == "I need to connect all agents with the frontend"
    assert t["due_date"] == TOMORROW


def test_task_create_multiple_not_mistaken_for_completion():  # test 9 (used to mark task #1 completed!)
    assert classify_task_intent(P[9]) == "create"
    items = extract_task_items(P[9], TODAY)
    assert [(i["title"], i["priority"]) for i in items] == [
        ("Finish frontend integration", "high"), ("Test RAG pipeline", "high"),
        ("Update project documentation", "medium")]


def test_task_create_from_workflow_prompt_20():
    step = plan_request(P[20])[1]["instruction"]
    assert classify_task_intent(step) == "create"
    assert [i["title"] for i in extract_task_items(step, TODAY)] == [
        "Study LangGraph", "Study CrewAI", "Build a small multi-agent project"]


def test_task_create_unquoted_with_due_date():  # test 3
    step = plan_request(P[3])[1]["instruction"]
    (t,) = extract_task_items(step, TODAY)
    assert t["title"] == "Evaluate the best 3 tools" and t["due_date"] == TOMORROW


def test_task_list_requests():  # tests 8 and 11
    assert classify_task_intent(P[8]) == "list"
    r = parse_task_list_request(P[8])
    assert r["want_pending"] and not r["want_completed"] and r["sort"] == "priority" and r["priority"] is None
    assert classify_task_intent(P[11]) == "list"
    r = parse_task_list_request(P[11])
    assert r["want_pending"] and r["want_completed"]


def test_task_complete_by_title():  # test 10
    assert classify_task_intent(P[10]) == "complete"
    tasks = [{"id": 1, "title": "Finish frontend integration"}, {"id": 2, "title": "Test RAG pipeline"}]
    assert [t["id"] for t in match_candidates("Test RAG pipeline", tasks)] == [2]
    assert [t["id"] for t in match_candidates("rag pipeline test", tasks)] == [2]
    assert match_candidates("buy milk", tasks) == []


@pytest.mark.parametrize("text,intent", [
    ("complete task 3", "complete"), ("Delete the task \"Buy milk\"", "delete"),
    ("Change the priority of \"Buy milk\" to high", "update"), ("Remind me to call mom tomorrow", "create"),
    ("add a task: pay rent", "create"), ("What are my tasks?", "list"), ("Hello there", "unknown"),
])
def test_task_intents_misc(text, intent):
    assert classify_task_intent(text) == intent


# ------------------------------------------------------------------ calendar
def test_event_create_with_description():  # test 16
    assert classify_calendar_intent(P[16]) == "create"
    e = parse_event_request(P[16], TODAY)
    assert e["title"] == "AI Personal Assistant Project Review"
    assert e["description"] == "Review backend and frontend integration"
    assert (e["date"], e["time"], e["duration_minutes"]) == (TOMORROW, time(10, 0), 60)


def test_event_second_overlapping_meeting():  # test 18
    assert classify_calendar_intent(P[18]) == "create"
    e = parse_event_request(P[18], TODAY)
    assert (e["title"], e["date"], e["time"], e["duration_minutes"]) == ("Backend Testing", TOMORROW, time(10, 30), 60)


def test_event_unquoted_title_and_duration():  # test 20
    step = plan_request(P[20])[2]["instruction"]
    e = parse_event_request(step, TODAY)
    assert e["title"] == "Review Meeting"
    assert (e["date"], e["time"], e["duration_minutes"]) == (TOMORROW, time(16, 0), 30)


def test_calendar_list_not_missed():  # test 17 (used to match nothing)
    assert classify_calendar_intent(P[17]) == "list"
    assert parse_list_window(P[17], TODAY) == (TODAY, date(2026, 12, 9))
    assert classify_calendar_intent("What's on my calendar tomorrow?") == "list"
    assert parse_list_window("What's on my calendar tomorrow?", TODAY) == (TOMORROW, TOMORROW)
    assert classify_calendar_intent("Do I have any meetings today?") == "list"
    assert classify_calendar_intent("show me my schedule") == "list"


def test_reschedule_is_update_not_create():  # test 19 (used to create a duplicate event)
    assert classify_calendar_intent(P[19]) == "update"
    w = parse_reschedule(P[19], TODAY)
    assert (w.date, w.start) == (TOMORROW, time(14, 0))


@pytest.mark.parametrize("text,intent", [
    ('Cancel my "Backend Testing" meeting', "delete"), ("Book a call with Priya tomorrow at 3pm", "create"),
    ("Hello!", "unknown"), ("Create a task to review the code", "unknown"),
])
def test_calendar_intents_misc(text, intent):
    assert classify_calendar_intent(text) == intent


# ------------------------------------------------------------------ dates / times
@pytest.mark.parametrize("text,d,start,end,dur", [
    ("tomorrow at 4:00 PM", TOMORROW, time(16, 0), None, None),
    ("tomorrow from 10:00 AM to 11:00 AM", TOMORROW, time(10, 0), time(11, 0), 60),
    ("on 2026-12-25 at 9am for 2 hours", date(2026, 12, 25), time(9, 0), None, 120),
    ("next Monday 14:30", date(2026, 12, 7), time(14, 30), None, None),
    ("in 3 days at 5pm", date(2026, 12, 6), time(17, 0), None, None),
    ("Dec 10 at noon", date(2026, 12, 10), time(12, 0), None, None),
    ("the top 5 tools tomorrow", TOMORROW, None, None, None),   # '5' is not a time
    ("10 - 11 am", None, time(10, 0), time(11, 0), 60),
])
def test_parse_when(text, d, start, end, dur):
    w = parse_when(text, TODAY)
    assert (w.date, w.start, w.end, w.duration_minutes) == (d, start, end, dur)


def test_same_agent_different_actions_become_separate_steps():
    text = ('Create an urgent task called "Prepare demo slides". After that, show me all my pending tasks '
            'sorted by priority, and show my calendar events for the next 3 days.')
    steps = plan_request(text)
    assert [s["agent"] for s in steps] == ["task_manager", "task_manager", "calendar"]
    assert classify_task_intent(steps[0]["instruction"]) == "create"
    assert classify_task_intent(steps[1]["instruction"]) == "list"
    assert classify_calendar_intent(steps[2]["instruction"]) == "list"
