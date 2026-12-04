"""Database-backed calendar (persists across restarts, shared by the API routes and the agent)."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Any, Optional

from sqlalchemy import select

from app.core.clock import now_local
from app.core.database import AsyncSessionLocal
from app.core.exceptions import CalendarConflictError, CalendarError, CalendarEventNotFoundError
from app.core.models import CalendarEvent

logger = logging.getLogger("ai_assistant")


def _serialize(e: CalendarEvent) -> dict[str, Any]:
    return {
        "id": str(e.id), "title": e.title, "description": e.description,
        "date": e.start_at.strftime("%Y-%m-%d"), "time": e.start_at.strftime("%H:%M"),
        "end_time": e.end_at.strftime("%H:%M"),
        "duration_minutes": int((e.end_at - e.start_at).total_seconds() // 60),
        "attendees": e.attendees or None,
        "created_at": (e.created_at or datetime.utcnow()).isoformat(),
    }


def _parse_id(event_id: str | int) -> int:
    try:
        return int(str(event_id).replace("evt-", "").replace("mock-", "").lstrip("#"))
    except ValueError as exc:
        raise CalendarEventNotFoundError(str(event_id)) from exc


def _validate(title: str, start: datetime, duration: int) -> None:
    if not title or not title.strip():
        raise CalendarError("An event needs a title.")
    if len(title.strip()) > 200:
        raise CalendarError("Event title must be 200 characters or fewer.")
    if duration < 5 or duration > 480:
        raise CalendarError("Event duration must be between 5 and 480 minutes.")
    if start < now_local() - timedelta(minutes=1):
        raise CalendarError(f"{start:%Y-%m-%d %H:%M} is in the past. Please choose a future time.")


class CalendarStore:
    async def _conflicts(self, session, user_id: int, start: datetime, end: datetime,
                         exclude_id: Optional[int] = None) -> list[CalendarEvent]:
        q = select(CalendarEvent).where(CalendarEvent.user_id == user_id,
                                        CalendarEvent.start_at < end, CalendarEvent.end_at > start)
        if exclude_id is not None:
            q = q.where(CalendarEvent.id != exclude_id)
        return list((await session.execute(q.order_by(CalendarEvent.start_at))).scalars().all())

    async def create_event(self, user_id: int, title: str, start: datetime, duration_minutes: int = 60,
                           description: Optional[str] = None,
                           attendees: Optional[list[str]] = None) -> dict[str, Any]:
        _validate(title, start, duration_minutes)
        end = start + timedelta(minutes=duration_minutes)
        async with AsyncSessionLocal() as session:
            clashes = await self._conflicts(session, user_id, start, end)
            if clashes:
                raise CalendarConflictError(title.strip(), start.strftime("%Y-%m-%d"), start.strftime("%H:%M"),
                                            [_serialize(c) for c in clashes])
            ev = CalendarEvent(user_id=user_id, title=title.strip(), description=description,
                               start_at=start, end_at=end, attendees=attendees or [])
            session.add(ev)
            await session.commit()
            await session.refresh(ev)
            return _serialize(ev)

    async def list_events(self, user_id: int, start_date: Optional[date] = None,
                          end_date: Optional[date] = None) -> list[dict[str, Any]]:
        q = select(CalendarEvent).where(CalendarEvent.user_id == user_id)
        if start_date:
            q = q.where(CalendarEvent.start_at >= datetime.combine(start_date, time.min))
        if end_date:
            q = q.where(CalendarEvent.start_at < datetime.combine(end_date + timedelta(days=1), time.min))
        async with AsyncSessionLocal() as session:
            rows = (await session.execute(q.order_by(CalendarEvent.start_at))).scalars().all()
            return [_serialize(r) for r in rows]

    async def get_event(self, event_id: str | int, user_id: int) -> dict[str, Any]:
        async with AsyncSessionLocal() as session:
            ev = (await session.execute(select(CalendarEvent).where(
                CalendarEvent.id == _parse_id(event_id), CalendarEvent.user_id == user_id))).scalar_one_or_none()
            if ev is None:
                raise CalendarEventNotFoundError(str(event_id))
            return _serialize(ev)

    async def update_event(self, event_id: str | int, user_id: int, *, start: Optional[datetime] = None,
                           duration_minutes: Optional[int] = None, title: Optional[str] = None,
                           description: Optional[str] = None) -> dict[str, Any]:
        async with AsyncSessionLocal() as session:
            ev = (await session.execute(select(CalendarEvent).where(
                CalendarEvent.id == _parse_id(event_id), CalendarEvent.user_id == user_id))).scalar_one_or_none()
            if ev is None:
                raise CalendarEventNotFoundError(str(event_id))
            new_start = start or ev.start_at
            new_duration = duration_minutes or int((ev.end_at - ev.start_at).total_seconds() // 60)
            new_title = title or ev.title
            _validate(new_title, new_start, new_duration)
            new_end = new_start + timedelta(minutes=new_duration)
            clashes = await self._conflicts(session, user_id, new_start, new_end, exclude_id=ev.id)
            if clashes:
                raise CalendarConflictError(new_title, new_start.strftime("%Y-%m-%d"),
                                            new_start.strftime("%H:%M"), [_serialize(c) for c in clashes])
            ev.title, ev.start_at, ev.end_at = new_title, new_start, new_end
            if description is not None:
                ev.description = description
            await session.commit()
            await session.refresh(ev)
            return _serialize(ev)

    async def delete_event(self, event_id: str | int, user_id: int) -> None:
        async with AsyncSessionLocal() as session:
            ev = (await session.execute(select(CalendarEvent).where(
                CalendarEvent.id == _parse_id(event_id), CalendarEvent.user_id == user_id))).scalar_one_or_none()
            if ev is None:
                raise CalendarEventNotFoundError(str(event_id))
            await session.delete(ev)
            await session.commit()


_store: CalendarStore | None = None


def get_calendar_store() -> CalendarStore:
    global _store
    if _store is None:
        _store = CalendarStore()
    return _store
