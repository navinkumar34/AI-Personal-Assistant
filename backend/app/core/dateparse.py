"""Deterministic natural-language date / time / duration parsing.

Pure Python (no third-party imports) so it is fast, predictable and unit-testable.
LLMs are bad at "what is tomorrow?" - we resolve relative dates ourselves.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
_WEEKDAY_RE = "|".join(sorted(WEEKDAYS, key=len, reverse=True))

_NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
              "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fourteen": 14}


@dataclass
class ParsedWhen:
    date: date | None = None
    start: time | None = None
    end: time | None = None
    duration_minutes: int | None = None
    spans: list[tuple[int, int]] = field(default_factory=list)  # matched text spans


def _add(spans, m, group=0):
    spans.append(m.span(group))


# --------------------------------------------------------------------------- date
def resolve_date(text: str, today: date, spans: list | None = None) -> date | None:
    """Return the first date mentioned in text, or None."""
    spans = spans if spans is not None else []
    t = text.lower()

    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m:
        try:
            d = date(int(m[1]), int(m[2]), int(m[3]))
            _add(spans, m)
            return d
        except ValueError:
            pass

    m = re.search(r"\bday after (?:tomorrow|tmrw)\b", t)
    if m:
        _add(spans, m)
        return today + timedelta(days=2)
    m = re.search(r"\b(?:tomorrow|tomorow|tmrw|tmr)\b", t)
    if m:
        _add(spans, m)
        return today + timedelta(days=1)
    m = re.search(r"\b(?:today|tonight|this evening|this morning|this afternoon)\b", t)
    if m:
        _add(spans, m)
        return today
    m = re.search(r"\bin (\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fourteen) (day|days|week|weeks)\b", t)
    if m:
        n = int(m[1]) if m[1].isdigit() else _NUM_WORDS[m[1]]
        _add(spans, m)
        return today + timedelta(days=n * (7 if m[2].startswith("week") else 1))
    m = re.search(rf"\b(?:(next|this|coming|on)\s+)?({_WEEKDAY_RE})\b", t)
    if m:
        target = WEEKDAYS[m[2]]
        ahead = (target - today.weekday()) % 7 or 7
        _add(spans, m)
        return today + timedelta(days=ahead)
    # "Dec 5", "December 5th, 2026", "5 Dec", "5th of December"
    m = re.search(rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", t)
    day_first = False
    if not m:
        m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})\.?(?:,?\s+(\d{{4}}))?\b", t)
        day_first = True
    if m:
        mon_s, day_s = (m[2], m[1]) if day_first else (m[1], m[2])
        month, day = MONTHS[mon_s], int(day_s)
        year = int(m[3]) if m[3] else today.year
        try:
            d = date(year, month, day)
            if not m[3] and d < today:
                d = date(year + 1, month, day)
            _add(spans, m)
            return d
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------- time
def _to_time(hour: int, minute: int, mer: str | None) -> time | None:
    mer = (mer or "").replace(".", "").lower()
    if mer == "pm" and hour < 12:
        hour += 12
    elif mer == "am" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return time(hour, minute)


_T = r"(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?"
_RANGE_RE = re.compile(rf"\b{_T}\s*(?:to|until|till|-|–|—)\s*{_T}(?![\d:])", re.I)
_SINGLE_RE = re.compile(rf"(?:\b(?:at|@|by|from|around|starting|start at)\s+)?\b{_T}(?![\d:])", re.I)


def resolve_times(text: str, spans: list | None = None) -> tuple[time | None, time | None]:
    """Return (start, end). Needs an am/pm marker, a HH:MM, or 'at N' to count as a time."""
    spans = spans if spans is not None else []
    t = text.lower()
    if re.search(r"\bnoon\b", t):
        return time(12, 0), None
    if re.search(r"\bmidnight\b", t):
        return time(0, 0), None

    # Remove ISO dates so '2026-12-04' is never mistaken for a time.
    masked = re.sub(r"\d{4}-\d{1,2}-\d{1,2}", lambda m: " " * len(m[0]), t)

    for m in _RANGE_RE.finditer(masked):
        h1, m1, mer1, h2, m2, mer2 = m[1], m[2], m[3], m[4], m[5], m[6]
        has_signal = bool(mer1 or mer2 or m1 or m2)
        if not has_signal:
            continue  # "5 - 7" could be anything
        mer1 = mer1 or mer2
        mer2 = mer2 or mer1
        s = _to_time(int(h1), int(m1 or 0), mer1)
        e = _to_time(int(h2), int(m2 or 0), mer2)
        if s and e:
            if e <= s and not (m[3] and m[6]):  # "10 - 11" fine; "11am - 1" -> 1pm
                e2 = _to_time(int(h2) % 12 + 12, int(m2 or 0), None)
                if e2 and e2 > s:
                    e = e2
            spans.append(m.span())
            return s, e

    for m in _SINGLE_RE.finditer(masked):
        lead = masked[m.start():m.start(1)]
        mer = m[3]
        if not (mer or m[2] or re.search(r"(at|@|by|around|start)", lead)):
            continue
        hour = int(m[1])
        if not mer and not m[2] and 1 <= hour <= 7:
            mer = "pm"  # "at 4" almost always means 4 PM
        s = _to_time(hour, int(m[2] or 0), mer)
        if s:
            spans.append(m.span())
            return s, None
    return None, None


# ------------------------------------------------------------------------ duration
def resolve_duration(text: str, spans: list | None = None) -> int | None:
    spans = spans if spans is not None else []
    t = text.lower()
    m = re.search(r"\bhalf an hour\b|\bhalf-hour\b", t)
    if m:
        _add(spans, m)
        return 30
    m = re.search(r"\b(\d+(?:\.\d+)?|an?|one|two|three|four)\s*-?\s*(minutes?|mins?|hours?|hrs?)\b", t)
    if m:
        raw = m[1]
        n = float(raw) if raw.replace(".", "").isdigit() else _NUM_WORDS[raw]
        _add(spans, m)
        return int(round(n * (60 if m[2].startswith(("hour", "hr")) else 1)))
    return None


def parse_when(text: str, today: date) -> ParsedWhen:
    out = ParsedWhen()
    out.date = resolve_date(text, today, out.spans)
    out.start, out.end = resolve_times(text, out.spans)
    out.duration_minutes = resolve_duration(text, out.spans)
    if out.start and out.end and out.duration_minutes is None:
        delta = datetime.combine(date.min, out.end) - datetime.combine(date.min, out.start)
        if delta > timedelta(0):
            out.duration_minutes = int(delta.total_seconds() // 60)
    return out


def remove_spans(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for a, b in spans:
        for i in range(a, min(b, len(chars))):
            chars[i] = " "
    return "".join(chars)
