"""Deterministic intent detection, request parsing and multi-agent planning.

Why this exists: the specialist agents used to decide what the user wanted with
short keyword lists ("list my tasks", "show my calendar" ...) and then trusted a
small LLM to emit perfect JSON. Natural phrasings such as
"Show me all my pending tasks" or "Show me my upcoming calendar events" matched
nothing, and numbered lists accidentally looked like task IDs.

Everything here is pure Python (no third-party imports) so it is fast,
deterministic and unit-tested. LLMs are only used as a fallback.
"""
from __future__ import annotations

import difflib
import re
import string
from datetime import date, time

from app.core.dateparse import ParsedWhen, parse_when, remove_spans

# ----------------------------------------------------------------------------- quotes
_QUOTE_RE = re.compile(r'"([^"]+)"|“([^”]+)”|`([^`]+)`')


def extract_quoted(text: str) -> list[str]:
    return [next(g for g in m.groups() if g).strip() for m in _QUOTE_RE.finditer(text)]


def strip_quoted(text: str) -> str:
    return _QUOTE_RE.sub(" ", text)


# ----------------------------------------------------------------------------- shared
TASK_NOUN = r"(?:tasks?|to-?dos?|reminders?)"
CAL_NOUN = r"(?:events?|meetings?|appointments?|calendar|agenda)"
_QUERY_LEAD = re.compile(
    r"^\W*(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:(?:also|now|then)\s+)?"
    r"(?:show|list|display|view|get|see|check|what|which|how many|do i|am i|are there|is there|"
    r"any|give me|tell me|fetch|find my)\b"
)
PRIORITIES = ("low", "medium", "high", "urgent")


def _is_query(q: str) -> bool:
    return bool(_QUERY_LEAD.search(q))


def parse_priority(text: str) -> str | None:
    t = text.lower()
    m = re.search(r"\b(low|medium|high|urgent|critical)[\s-]+priority\b", t) or \
        re.search(r"\bpriority\s*(?:of|to|is|as|:|=)?\s*(low|medium|high|urgent|critical)\b", t)
    if m:
        return "urgent" if m[1] == "critical" else m[1]
    if re.search(r"\b(urgent|asap)\b", t):
        return "urgent"
    return None


# ============================================================================== TASKS
def classify_task_intent(text: str) -> str:
    """-> create | list | complete | delete | update | unknown"""
    q = strip_quoted(text).lower()
    has_noun = bool(re.search(rf"\b{TASK_NOUN}\b", q))
    has_cal_noun = bool(re.search(rf"\b{CAL_NOUN}\b", q))

    if (re.search(rf"\b(create|add|make|new|set up|setup|log|record)\b[^.\n]*\b{TASK_NOUN}\b", q)
            or re.search(r"\bremind me to\b", q) or re.search(rf"\bnew {TASK_NOUN}\b", q)):
        return "create"
    if has_noun and _is_query(q):
        return "list"
    if (re.search(r"\b(mark|set|flag|check off|tick off|move)\b[^.\n]*\b(complete|completed|done|finished|finish)\b", q)
            or re.match(r"^\W*(?:please\s+)?(?:complete|finish|close)\b", q)
            or re.search(r"\b(?:complete|finish|close)\s+task\b", q)
            or re.search(r"\btask\s*#?\d+\b[^.\n]*\b(done|complete|completed|finished)\b", q)):
        if not has_cal_noun or has_noun:
            return "complete"
    if re.search(r"\b(delete|remove|drop|discard)\b", q) and (has_noun or (extract_quoted(text) and not has_cal_noun)):
        return "delete"
    if re.search(r"\b(change|update|rename|edit|reprioriti[sz]e|set|make|increase|lower|raise)\b[^.\n]*\b(priority|due|deadline|title|description)\b", q):
        return "update"
    if has_noun and (re.search(r"\b(my|all|pending|completed|open|overdue|outstanding|remaining)\b", q)):
        return "list"
    return "unknown"


def parse_task_list_request(text: str) -> dict:
    """Which tasks does the user want to see, and how sorted?"""
    q = strip_quoted(text).lower()
    pending_phrase = re.search(r"\bnot\s+(?:yet\s+)?(?:done|completed|finished|complete)\b", q)
    q_no_neg = re.sub(r"\bnot\s+(?:yet\s+)?(?:done|completed|finished|complete)\b", " ", q)
    want_completed = bool(re.search(r"\b(completed|complete|done|finished)\b", q_no_neg))
    want_pending = bool(pending_phrase or re.search(
        r"\b(pending|open|incomplete|outstanding|remaining|unfinished|to-?do|todo|still|active|in progress)\b", q_no_neg))
    sort = "created"
    if re.search(r"\b(by|sorted by|sort by|order(?:ed)? by)\s+(?:the\s+)?priority\b|\bpriority order\b|\bhighest priority first\b", q):
        sort = "priority"
    elif re.search(r"\b(by|sorted by|sort by|order(?:ed)? by)\s+(?:the\s+)?(due|deadline)\b|\bdue date order\b", q):
        sort = "due"
    priority = None
    m = re.search(r"(?<!by )\b(low|medium|high|urgent)[\s-]+priority\b", q)
    if m and sort != "priority":
        priority = m[1]
    elif m and not re.search(r"\bsort|\bby\s+priority", q):
        priority = m[1]
    return {"want_completed": want_completed, "want_pending": want_pending, "sort": sort, "priority": priority}


_LIST_ITEM_RE = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.+?)\s*$")
_PRIORITY_SUFFIX_RE = re.compile(
    r"\s*(?:[-–—:,]|\()\s*(low|medium|high|urgent|critical)(?:[\s-]+priority)?\s*\)?\s*$", re.I)


def _capitalize(s: str) -> str:
    s = s.strip(" \t\n.,;:-–—")
    return s[:1].upper() + s[1:] if s else s


def _clean_title(raw: str, extra_spans_text: str | None = None) -> str:
    s = raw
    s = re.split(r"[.\n]", s)[0]
    s = re.sub(r"\b(?:with|and)?\s*(?:a\s+)?(?:low|medium|high|urgent|critical)[\s-]+priority\b", " ", s, flags=re.I)
    s = re.sub(r"\b(?:due|by|on)\s*$", " ", s, flags=re.I)
    s = re.sub(r"\s{2,}", " ", s)
    return _capitalize(s)


def extract_task_items(text: str, today: date) -> list[dict]:
    """Deterministically extract tasks to create. Returns [] when it cannot tell."""
    lines = text.splitlines()
    item_lines = [(i, _LIST_ITEM_RE.match(l)) for i, l in enumerate(lines)]
    items_raw = [(i, m[1]) for i, m in item_lines if m]
    header = " ".join(l for i, l in enumerate(lines) if not _LIST_ITEM_RE.match(l))
    header_when = parse_when(strip_quoted(header), today)
    header_priority = parse_priority(strip_quoted(header))

    if items_raw:  # numbered / bulleted list: one task per item
        tasks = []
        for _, raw in items_raw:
            priority = None
            m = _PRIORITY_SUFFIX_RE.search(raw)
            if m:
                priority = "urgent" if m[1].lower() == "critical" else m[1].lower()
                raw = raw[:m.start()]
            title = _capitalize(raw)
            if title:
                tasks.append({"title": title, "description": None,
                              "priority": priority or header_priority or "medium",
                              "due_date": header_when.date})
        return tasks

    # ---- single task
    desc = None
    work = text
    m = re.search(r'description[^"“\n]{0,25}["“]([^"”]+)["”]', work, re.I)
    if m:
        desc = m[1].strip()
        work = work[:m.start()] + " " + work[m.end():]
    else:
        m = re.search(r"\bdescription\s*(?:saying|that says|which says|of|as|is|:)?\s*(?:that\s+)?(.+?)(?:\.\s|\.$|$)", work, re.I)
        if m:
            desc = m[1].strip(" \"'")
            work = work[:m.start()] + " " + work[m.end():]

    quoted = extract_quoted(work)
    title = None
    m = re.search(r'(?:called|named|titled|:)\s*["“`]([^"”`]+)["”`]', work, re.I)
    if m:
        title = m[1].strip()
    elif quoted:
        title = quoted[0]

    no_quotes = strip_quoted(work)
    when = parse_when(no_quotes, today)
    priority = parse_priority(no_quotes)

    if not title:
        patterns = [
            r"\btasks?\s+(?:called|named|titled)\s+(.+)",
            r"\bremind me to\s+(.+)",
            r"\b(?:task|todo|to-do|reminder)\s+(?:for me\s+)?(?:to|for|about|:)\s+(.+)",
            r"\b(?:add|create|make)\s+(?:a\s+|an\s+)?(?:new\s+)?(?:\w+[\s-]priority\s+)?(?:task|todo|to-do)\s*[:\-]\s*(.+)",
            r"\b(?:add|create|make)\s+(?:a\s+|an\s+)?(?:new\s+)?(?:task|todo|to-do)\s+(.+)",
        ]
        cleaned = remove_spans(no_quotes, when.spans)
        for p in patterns:
            m = re.search(p, cleaned, re.I)
            if m:
                title = _clean_title(m[1])
                if title:
                    break
    if not title:
        return []
    return [{"title": title, "description": desc, "priority": priority or "medium",
             "due_date": when.date}]


# ----------------------------------------------------------------------- fuzzy lookup
_STOP = set("a an the my me i to of for on in at as is are it this that and or please task tasks todo "
            "event events meeting meetings appointment appointments calendar mark set complete completed "
            "done finished finish delete remove cancel reschedule move postpone shift push change update "
            "rename edit from until till tomorrow today tonight next with called named titled up".split())


def _tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower())]


def normalize_title(s: str) -> str:
    return " ".join(_tokens(s))


def reference_query(text: str, today: date | None = None) -> str:
    """The words that identify *which* task/event the user means."""
    quoted = extract_quoted(text)
    if quoted:
        return quoted[0]
    s = text
    if today:
        s = remove_spans(s, parse_when(s, today).spans)
    return " ".join(t for t in _tokens(s) if t not in _STOP and not t.isdigit())


def explicit_id(text: str, prefixes: str = r"task|event|meeting|evt") -> int | None:
    m = re.search(rf"\b(?:{prefixes})\s*#?\s*(\d+)\b", text, re.I) or re.search(r"#(\d+)\b", text)
    return int(m[1]) if m else None


def match_candidates(query: str, items: list[dict], key: str = "title") -> list[dict]:
    """Return the best-matching items (exact matches first, else best fuzzy score)."""
    nq = normalize_title(query)
    if not nq:
        return []
    exact = [i for i in items if normalize_title(i[key]) == nq]
    if exact:
        return exact
    q_tokens = set(_tokens(query))
    scored = []
    for it in items:
        title = normalize_title(it[key])
        t_tokens = set(title.split())
        overlap = len(q_tokens & t_tokens) / max(len(q_tokens), 1)
        ratio = difflib.SequenceMatcher(None, nq, title).ratio()
        contains = nq in title or title in nq
        score = max(ratio, overlap * 0.95, 0.9 if contains else 0)
        scored.append((score, it))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored or scored[0][0] < 0.6:
        return []
    best = scored[0][0]
    return [it for s, it in scored if s >= best - 0.05][:5]


# ================================================================================ CALENDAR
_CAL_NOUN_RE = re.compile(rf"\b{CAL_NOUN}\b|\bmy schedule\b")


def classify_calendar_intent(text: str) -> str:
    """-> create | list | update | delete | unknown"""
    q = strip_quoted(text).lower()
    has_quoted = bool(extract_quoted(text))
    has_noun = bool(_CAL_NOUN_RE.search(q))
    has_task_noun = bool(re.search(rf"\b{TASK_NOUN}\b", q))

    if re.search(r"\b(reschedule|postpone|move|shift|push|delay)\b", q) and (has_noun or has_quoted) and not has_task_noun:
        return "update"
    if re.search(r"\b(change|update|edit)\b", q) and (has_noun and has_quoted) and not has_task_noun \
            and re.search(r"\b(to|at)\b", q):
        return "update"
    if re.search(r"\b(cancel|delete|remove|drop)\b", q) and (has_noun or has_quoted) and not has_task_noun:
        return "delete"
    if has_noun and _is_query(q) and not re.search(r"\b(schedule|book|create|add|arrange)\s+(?:a|an|another|new)\b", q):
        return "list"
    when_signal = bool(parse_when(q, date(2026, 1, 1)).start)
    if re.search(r"\b(schedule|book|create|add|arrange|set up|setup|put|plan|organi[sz]e|block)\b", q) and \
            (has_noun or re.search(r"\b(calls?|sync|standup|stand-up|interview|lunch|dinner)\b", q)):
        if not (has_task_noun and not has_noun):
            return "create"
    if re.search(r"\b(schedule|book)\b", q) and (has_quoted or when_signal):
        return "create"
    if has_noun and re.search(r"\b(my|upcoming|today|tomorrow|this week|next \d+ days?|do i have)\b", q):
        return "list"
    return "unknown"


def parse_list_window(text: str, today: date) -> tuple[date, date]:
    """Date window (inclusive) for a calendar list request."""
    q = strip_quoted(text).lower()
    m = re.search(r"\b(?:next|coming|following|upcoming)\s+(\d+)\s+days?\b", q)
    if m:
        return today, date.fromordinal(today.toordinal() + max(int(m[1]) - 1, 0))
    if re.search(r"\bthis week\b|\bnext week\b|\bweek\b", q):
        n = 7
        return today, date.fromordinal(today.toordinal() + n - 1)
    when = parse_when(q, today)
    if when.date:
        return when.date, when.date
    if re.search(r"\bmonth\b", q):
        return today, date.fromordinal(today.toordinal() + 29)
    return today, date.fromordinal(today.toordinal() + 6)  # default: next 7 days


_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def parse_event_request(text: str, today: date) -> dict:
    """Deterministically extract event fields. Missing fields are None."""
    desc = None
    work = text
    m = re.search(r'description[^"“\n]{0,25}["“]([^"”]+)["”]', work, re.I)
    if m:
        desc = m[1].strip()
        work = work[:m.start()] + " " + work[m.end():]
    else:
        m = re.search(r"\bdescription\s*(?:saying|that says|of|as|is|:)\s*(.+?)(?:\.\s|\.$|$)", work, re.I)
        if m:
            desc = m[1].strip(" \"'")
            work = work[:m.start()] + " " + work[m.end():]

    attendees = _EMAIL_RE.findall(work) or None

    title = None
    m = re.search(r'(?:called|named|titled|:)\s*["“`]([^"”`]+)["”`]', work, re.I)
    if m:
        title = m[1].strip()
    else:
        q = extract_quoted(work)
        if q:
            title = q[0]

    no_quotes = strip_quoted(work)
    when = parse_when(no_quotes, today)

    if not title:
        s = remove_spans(no_quotes, when.spans)
        s = _EMAIL_RE.sub(" ", s)
        s = re.sub(r"\b(?:called|named|titled)\b", " ", s, flags=re.I)
        s = re.sub(r"^\W*(?:please\s+)?(?:(?:can|could) you\s+)?(?:schedule|book|create|add|set up|setup|arrange|put|plan)\s+"
                   r"(?:in\s+)?(?:(?:a|an|another|the|new|my)\s+)*", " ", s, flags=re.I)
        s = re.split(r"[.\n]", s.strip())[0]
        s = re.sub(r"\b(?:for|on|at|from|to|until|by|in|and|with)\s*$", "", s.strip(), flags=re.I)
        s = re.sub(r"\s{2,}", " ", s).strip(" ,;:-")
        s = re.sub(r"\b(?:for|on|at|from|to|until|by|in)\s*$", "", s, flags=re.I).strip()
        if s:
            title = string.capwords(s) if s == s.lower() else s[:1].upper() + s[1:]
    return {"title": title, "description": desc, "attendees": attendees,
            "date": when.date, "time": when.start, "end": when.end,
            "duration_minutes": when.duration_minutes}


def parse_reschedule(text: str, today: date) -> ParsedWhen:
    """New date/time/duration for a reschedule request (the quoted title is ignored)."""
    return parse_when(strip_quoted(text), today)


# ================================================================================ PLANNER
KNOWLEDGE_RE = re.compile(
    r"\b(uploaded|upload|my (?:documents?|docs?|files?|pdfs?|notes)|"
    r"(?:the|this|that|my|these|attached) (?:document|doc|file|pdf)s?|knowledge base|knowledge library|"
    r"the author(?:'s)?|author's)\b", re.I)
RESEARCH_RE = re.compile(
    r"\b(research|search|look\s*up|look into|latest|recent|news|trends?|developments?|compare|comparison|"
    r"versus|vs|find|top \d+|use cases?|real-world|sources)\b", re.I)
SMALLTALK_RE = re.compile(
    r"^\W*(?:hi|hello|hey|yo|thanks|thank you|good (?:morning|afternoon|evening)|who are you|what can you do)\b|"
    r"\bintroduce yourself\b|\bwhat can you (?:do|help)\b", re.I)
_WRAPUP_RE = re.compile(r"\b(summary|summari[sz]e|recap|wrap up|everything you)\b", re.I)
_VERBS = (r"create|add|schedule|book|remind|mark|show|list|research|compare|summari[sz]e|find|search|"
          r"set up|delete|cancel|reschedule|give me|tell me|check")
_LEAD_RE = re.compile(r"^\W*(?:first(?:ly)?|then|next|after that|afterwards|finally|lastly|also|and then|and)\b\s*[,:]?\s*", re.I)


def detect_agent(clause: str) -> str | None:
    q = strip_quoted(clause).lower()
    cal = classify_calendar_intent(clause) != "unknown"
    task = classify_task_intent(clause) != "unknown"
    if cal and task:
        ct = re.search(rf"\b{TASK_NOUN}\b", q)
        cc = _CAL_NOUN_RE.search(q)
        if ct and cc:
            return "task_manager" if ct.start() < cc.start() else "calendar"
        return "task_manager" if ct else "calendar"
    if cal:
        return "calendar"
    if task:
        return "task_manager"
    if KNOWLEDGE_RE.search(clause):
        return "knowledge"
    if RESEARCH_RE.search(q):
        return "research"
    return None


def _split_blocks(text: str) -> list[tuple[str, str]]:
    """Paragraphs -> (prose, list_tail). List items stay attached to the prose before them."""
    blocks, cur = [], []
    for line in text.splitlines() + [""]:
        if line.strip():
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    out = []
    for b in blocks:
        idx = next((i for i, l in enumerate(b) if _LIST_ITEM_RE.match(l)), len(b))
        if idx == 0 and out:  # list directly under previous block
            out[-1] = (out[-1][0], (out[-1][1] + "\n" + "\n".join(b)).strip())
            continue
        out.append((" ".join(l.strip() for l in b[:idx]), "\n".join(b[idx:])))
    return out


_SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“(])")


def _split_sentence(sentence: str) -> list[tuple[str | None, str]]:
    """Split one sentence at 'and/then/,' + verb boundaries when they hand over to a different agent."""
    cuts = []
    for m in re.finditer(rf"(?:,|;|\band\b|\bthen\b)\s+(?:(?:and|then)\s+)*(?=(?:{_VERBS})\b)", sentence, re.I):
        before = sentence[:m.start()]
        if re.search(r"\bto\s+\w+\s*$", before, re.I):  # "task to research and compare" -> same clause
            continue
        cuts.append((m.start(), m.end()))
    if not cuts:
        return [(detect_agent(sentence), sentence)]
    bounds, prev = [], 0
    for a, b in cuts:
        bounds.append((prev, a))
        prev = b
    bounds.append((prev, len(sentence)))
    pieces = [(detect_agent(sentence[a:b]), a, b) for a, b in bounds]
    if len({p[0] for p in pieces if p[0]}) <= 1:
        return [(next((p[0] for p in pieces if p[0]), None), sentence)]
    merged: list[list] = []
    for agent, a, b in pieces:
        if merged and (agent is None or agent == merged[-1][0]):
            merged[-1][2] = b
        elif not merged and agent is None:
            merged.append([None, a, b])
        elif merged and merged[-1][0] is None:
            merged[-1] = [agent, merged[-1][1], b]
        else:
            merged.append([agent, a, b])
    return [(m[0], sentence[m[1]:m[2]].strip(" ,;")) for m in merged]


_ACTIONS = {"create", "list", "complete", "delete"}


def _intent_of(agent: str, chunk: str) -> str:
    if agent == "task_manager":
        return classify_task_intent(chunk)
    if agent == "calendar":
        return classify_calendar_intent(chunk)
    return "unknown"


def _compatible(prev: str, new: str) -> bool:
    """A specialist handles one action per step: 'create X' + 'show my tasks' must stay separate steps.
    ('update'/'unknown' follow-ups such as 'Set the due date to tomorrow' still merge into the previous step.)"""
    return not (prev in _ACTIONS and new in _ACTIONS and prev != new)


def plan_request(text: str) -> list[dict]:
    """Break a user request into ordered [{agent, instruction}] steps. [] = plain conversation."""
    if SMALLTALK_RE.search(text) and detect_agent(text) is None:
        return []
    segments: list[tuple[str | None, str]] = []
    for prose, tail in _split_blocks(text):
        sentences = [s for s in _SENT_RE.split(prose) if s.strip()] or [prose]
        for i, s in enumerate(sentences):
            pieces = _split_sentence(s)
            if i == len(sentences) - 1 and tail:
                pieces[-1] = (pieces[-1][0], pieces[-1][1] + "\n" + tail)
            segments.extend(pieces)

    steps: list[dict] = []
    context: list[str] = []
    for agent, chunk in segments:
        chunk = _LEAD_RE.sub("", chunk.strip(), count=1) if chunk.strip() else chunk
        if agent is None:
            if not steps:
                context.append(chunk)
            elif not _WRAPUP_RE.search(chunk):
                steps[-1]["instruction"] += " " + chunk
            continue
        intent = _intent_of(agent, chunk)
        if steps and steps[-1]["agent"] == agent and _compatible(steps[-1]["_intent"], intent):
            steps[-1]["instruction"] += " " + chunk
            if steps[-1]["_intent"] == "unknown":
                steps[-1]["_intent"] = intent
        else:
            steps.append({"agent": agent, "instruction": chunk, "_intent": intent})
    for step in steps:
        step.pop("_intent", None)
    if not steps:
        return []
    if len(steps) == 1:
        steps[0]["instruction"] = text.strip()
    elif context:
        steps[0]["instruction"] = " ".join(context) + " " + steps[0]["instruction"]
    return steps
