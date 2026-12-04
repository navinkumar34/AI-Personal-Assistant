"""Custom exceptions and error response schemas."""
from fastapi import Request
from fastapi.responses import JSONResponse
import logging

logger = logging.getLogger("ai_assistant")


class AppException(Exception):
    """Base application exception."""
    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class NotFoundError(AppException):
    """Resource not found."""
    def __init__(self, resource: str, id: int):
        super().__init__(f"{resource} with id {id} not found", status_code=404)


class ValidationError(AppException):
    """Validation error."""
    def __init__(self, message: str):
        super().__init__(message, status_code=422)


class WorkflowError(AppException):
    """Workflow execution error."""
    def __init__(self, message: str):
        super().__init__(message, status_code=500)


# ------------------------------------------------------------------
# Calendar-specific exceptions (database-backed calendar)
# ------------------------------------------------------------------

class CalendarError(AppException):
    """Generic calendar operation error (bad input, invalid format)."""
    def __init__(self, message: str):
        super().__init__(f"Calendar error: {message}", status_code=422)


class CalendarEventNotFoundError(AppException):
    """Raised when a calendar event ID does not exist in the store."""
    def __init__(self, event_id: str):
        super().__init__(f"Calendar event '{event_id}' not found", status_code=404)


class CalendarConflictError(AppException):
    """Raised when a new event overlaps an existing one."""
    def __init__(self, title: str, date: str, time: str, conflicts: list | None = None):
        self.conflicts = conflicts or []
        if self.conflicts:
            others = "; ".join(
                f"'{c['title']}' ({c['time']}-{c.get('end_time', '?')})" for c in self.conflicts)
            msg = (f"Scheduling conflict: '{title}' at {time} on {date} overlaps with {others}. "
                   "The event was not scheduled.")
        else:
            msg = f"Scheduling conflict: '{title}' conflicts with an existing event on {date} at {time}"
        super().__init__(msg, status_code=409)


# ------------------------------------------------------------------
# FastAPI exception handlers — register both in main.py
# ------------------------------------------------------------------

async def app_exception_handler(request: Request, exc: AppException):
    """Handle all AppException subclasses (including calendar errors)."""
    logger.error(f"AppException: {exc.message} (status={exc.status_code})")
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "type": type(exc).__name__}
    )


async def generic_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    logger.exception(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "type": "InternalServerError"}
    )
