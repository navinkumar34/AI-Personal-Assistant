"""Timezone-aware "now" helpers so 'today' / 'tomorrow' match the user's day, not the server's."""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone

try:  # zoneinfo needs system tzdata; fall back to UTC instead of crashing
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

logger = logging.getLogger("ai_assistant")
_tz = None


def _get_tz():
    global _tz
    if _tz is None:
        from app.core.config import settings
        try:
            _tz = ZoneInfo(settings.app_timezone)
        except Exception:
            logger.warning("Unknown/unavailable APP_TIMEZONE %r - falling back to UTC", settings.app_timezone)
            _tz = timezone.utc
    return _tz


def now_local() -> datetime:
    """Current wall-clock time in APP_TIMEZONE as a naive datetime."""
    return datetime.now(_get_tz()).replace(tzinfo=None)


def today_local() -> date:
    return now_local().date()
