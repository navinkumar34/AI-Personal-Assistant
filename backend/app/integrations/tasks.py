"""Database-backed task operations."""
from datetime import datetime
from typing import Any, Iterable, Optional
import logging
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.models import Task, TaskPriority, TaskStatus

logger = logging.getLogger("ai_assistant")

_PRIORITY_RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


def _serialize(task: Task) -> dict[str, Any]:
    return {"id": task.id, "title": task.title, "description": task.description,
            "priority": task.priority.value, "status": task.status.value,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            "created_at": task.created_at.isoformat() if task.created_at else None}


class TaskTool:
    async def create_task(self, user_id: int, title: str, description: Optional[str] = None,
                          priority: str = "medium", due_date: Optional[datetime] = None) -> dict[str, Any]:
        if not title or not title.strip():
            raise ValueError("Task title cannot be empty")
        try:
            priority_value = TaskPriority[(priority or "medium").upper()]
        except KeyError as exc:
            raise ValueError(f"Invalid priority: {priority}") from exc
        async with AsyncSessionLocal() as session:
            task = Task(user_id=user_id, title=title.strip(), description=description,
                        priority=priority_value, due_date=due_date)
            session.add(task)
            await session.commit()
            await session.refresh(task)
            return _serialize(task)

    async def get_tasks(self, user_id: int, status: Optional[str] = None,
                        priority: Optional[str] = None, statuses: Optional[Iterable[str]] = None,
                        sort: str = "created") -> list[dict[str, Any]]:
        """List tasks. `statuses` filters on several statuses; sort = created | priority | due."""
        try:
            query = select(Task).where(Task.user_id == user_id)
            wanted = list(statuses) if statuses else ([status] if status else [])
            if wanted:
                query = query.where(Task.status.in_([TaskStatus[s.upper()] for s in wanted]))
            if priority:
                query = query.where(Task.priority == TaskPriority[priority.upper()])
            async with AsyncSessionLocal() as session:
                result = await session.execute(query.order_by(Task.created_at.desc(), Task.id.desc()))
                tasks = [_serialize(t) for t in result.scalars().all()]
        except Exception:
            logger.exception("Failed to retrieve tasks for user %s", user_id)
            raise
        if sort == "priority":
            tasks.sort(key=lambda t: (_PRIORITY_RANK.get(t["priority"], 9), t["due_date"] or "9999", -t["id"]))
        elif sort == "due":
            tasks.sort(key=lambda t: (t["due_date"] is None, t["due_date"] or "", -t["id"]))
        return tasks

    async def update_task(self, task_id: int, user_id: int, **updates) -> Optional[dict[str, Any]]:
        allowed = {"title", "description", "priority", "status", "due_date"}
        unknown = set(updates) - allowed
        if unknown:
            raise ValueError(f"Unsupported task fields: {', '.join(sorted(unknown))}")
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            task = result.scalar_one_or_none()
            if task is None:
                return None
            for key, value in updates.items():
                if key == "priority" and isinstance(value, str):
                    value = TaskPriority[value.upper()]
                if key == "status" and isinstance(value, str):
                    value = TaskStatus[value.upper()]
                    task.completed_at = datetime.utcnow() if value == TaskStatus.COMPLETED else None
                setattr(task, key, value)
            await session.commit()
            await session.refresh(task)
            return _serialize(task)

    async def delete_task(self, task_id: int, user_id: int) -> bool:
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Task).where(Task.id == task_id, Task.user_id == user_id))
            task = result.scalar_one_or_none()
            if task is None:
                return False
            await session.delete(task)
            await session.commit()
            return True


_task_tool: TaskTool | None = None


def get_task_tool() -> TaskTool:
    global _task_tool
    if _task_tool is None:
        _task_tool = TaskTool()
    return _task_tool
