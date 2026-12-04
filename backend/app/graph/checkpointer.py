"""Persistent async SQLite checkpointer for LangGraph."""
from __future__ import annotations

import logging
from pathlib import Path
import asyncio
import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.core.config import settings

logger = logging.getLogger("ai_assistant")
_connection: aiosqlite.Connection | None = None
_checkpointer: AsyncSqliteSaver | None = None
_lock = asyncio.Lock()


async def get_checkpointer() -> AsyncSqliteSaver:
    """Return one initialized checkpointer for this application process."""
    global _connection, _checkpointer
    if _checkpointer is not None:
        return _checkpointer
    async with _lock:
        if _checkpointer is not None:
            return _checkpointer
        # Keep checkpoints beside the configured application database.
        db_url = settings.database_url
        prefix = "sqlite+aiosqlite:///"
        db_path = db_url.removeprefix(prefix) if db_url.startswith(prefix) else "./data/checkpoints.db"
        checkpoint_path = Path(db_path).with_name("checkpoints.db")
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Initializing LangGraph SQLite checkpointer: %s", checkpoint_path)
        _connection = await aiosqlite.connect(str(checkpoint_path))
        _checkpointer = AsyncSqliteSaver(_connection)
        await _checkpointer.setup()
        return _checkpointer


async def close_checkpointer() -> None:
    """Close the persistent SQLite connection during application shutdown."""
    global _connection, _checkpointer
    async with _lock:
        if _connection is not None:
            await _connection.close()
        _connection = None
        _checkpointer = None
