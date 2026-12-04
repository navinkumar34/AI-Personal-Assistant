"""Calendar event endpoints (database-backed; shared with the Calendar agent)."""
from datetime import datetime, timedelta
from typing import List
import logging

from fastapi import APIRouter, HTTPException

from app.api.schemas import CalendarEventResponse, CreateCalendarEventRequest, UpdateCalendarEventRequest
from app.core.clock import today_local
from app.core.exceptions import CalendarError, CalendarEventNotFoundError, CalendarConflictError
from app.integrations.calendar import get_calendar_store

router = APIRouter()
logger = logging.getLogger("ai_assistant")


def _start(date_s: str, time_s: str) -> datetime:
    try:
        return datetime.strptime(f"{date_s} {time_s}", "%Y-%m-%d %H:%M")
    except ValueError:
        raise HTTPException(status_code=422, detail="Use date YYYY-MM-DD and time HH:MM (24-hour).")


def _http(exc: Exception) -> HTTPException:
    code = 409 if isinstance(exc, CalendarConflictError) else 404 if isinstance(exc, CalendarEventNotFoundError) else 422
    return HTTPException(status_code=code, detail=getattr(exc, "message", str(exc)))


@router.get("", response_model=List[CalendarEventResponse])
async def list_events(days: int = 7, user_id: int = 1):
    """List upcoming events from today through the next `days` days."""
    today = today_local()
    return await get_calendar_store().list_events(user_id, today, today + timedelta(days=max(days, 1)))


@router.post("", response_model=CalendarEventResponse, status_code=201)
async def create_event(request: CreateCalendarEventRequest, user_id: int = 1):
    """Create an event with validation and conflict detection (409 on overlap)."""
    try:
        return await get_calendar_store().create_event(
            user_id, request.title, _start(request.date, request.time), request.duration_minutes,
            description=request.description, attendees=request.attendees)
    except (CalendarError, CalendarConflictError) as exc:
        raise _http(exc)


@router.get("/{event_id}", response_model=CalendarEventResponse)
async def get_event(event_id: str, user_id: int = 1):
    try:
        return await get_calendar_store().get_event(event_id, user_id)
    except CalendarEventNotFoundError as exc:
        raise _http(exc)


@router.put("/{event_id}", response_model=CalendarEventResponse)
async def update_event(event_id: str, request: UpdateCalendarEventRequest, user_id: int = 1):
    """Reschedule / edit an event."""
    store = get_calendar_store()
    try:
        current = await store.get_event(event_id, user_id)
        start = None
        if request.date or request.time:
            start = _start(request.date or current["date"], request.time or current["time"])
        return await store.update_event(event_id, user_id, start=start, duration_minutes=request.duration_minutes,
                                        title=request.title, description=request.description)
    except (CalendarError, CalendarConflictError, CalendarEventNotFoundError) as exc:
        raise _http(exc)


@router.delete("/{event_id}", status_code=204)
async def delete_event(event_id: str, user_id: int = 1):
    try:
        await get_calendar_store().delete_event(event_id, user_id)
    except CalendarEventNotFoundError as exc:
        raise _http(exc)
    logger.info("Deleted calendar event: %s", event_id)
