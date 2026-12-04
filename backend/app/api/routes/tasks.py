"""Task management endpoints."""
from fastapi import APIRouter, HTTPException
from typing import List, Optional
from sqlalchemy import select
from datetime import datetime
import logging

from app.api.schemas import CreateTaskRequest, UpdateTaskRequest, TaskResponse
from app.core.database import AsyncSessionLocal
from app.core.models import Task, TaskStatus, TaskPriority

router = APIRouter()
logger = logging.getLogger("ai_assistant")


@router.get("", response_model=List[TaskResponse])
async def get_tasks(
    user_id: int = 1,
    status: Optional[str] = None,
    priority: Optional[str] = None
):
    """Get all tasks for a user with optional filters."""
    async with AsyncSessionLocal() as session:
        query = select(Task).where(Task.user_id == user_id)
        
        if status:
            try:
                query = query.where(Task.status == TaskStatus[status.upper()])
            except KeyError:
                raise HTTPException(status_code=422, detail=f"Invalid status: {status}")
        
        if priority:
            try:
                query = query.where(Task.priority == TaskPriority[priority.upper()])
            except KeyError:
                raise HTTPException(status_code=422, detail=f"Invalid priority: {priority}")
        
        result = await session.execute(query.order_by(Task.created_at.desc()))
        tasks = result.scalars().all()
        
        return [
            TaskResponse(
                id=t.id,
                title=t.title,
                description=t.description,
                priority=t.priority.value,
                status=t.status.value,
                due_date=t.due_date,
                created_at=t.created_at
            )
            for t in tasks
        ]


@router.post("", response_model=TaskResponse, status_code=201)
async def create_task(request: CreateTaskRequest, user_id: int = 1):
    """Create a new task."""
    async with AsyncSessionLocal() as session:
        task = Task(
            user_id=user_id,
            title=request.title,
            description=request.description,
            priority=TaskPriority[request.priority.value.upper()],
            due_date=request.due_date
        )
        session.add(task)
        await session.commit()
        await session.refresh(task)
        
        logger.info(f"Task created: {task.title}")
        
        return TaskResponse(
            id=task.id,
            title=task.title,
            description=task.description,
            priority=task.priority.value,
            status=task.status.value,
            due_date=task.due_date,
            created_at=task.created_at
        )


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(task_id: int, request: UpdateTaskRequest, user_id: int = 1):
    """Update an existing task."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Task).where(Task.id == task_id, Task.user_id == user_id)
        )
        task = result.scalar_one_or_none()
        
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        
        if request.title is not None:
            task.title = request.title
        if request.description is not None:
            task.description = request.description
        if request.priority is not None:
            task.priority = TaskPriority[request.priority.value.upper()]
        if request.status is not None:
            task.status = TaskStatus[request.status.value.upper()]
            task.completed_at = datetime.utcnow() if task.status == TaskStatus.COMPLETED else None
        if request.due_date is not None:
            task.due_date = request.due_date
        
        await session.commit()
        await session.refresh(task)
        
        return TaskResponse(
            id=task.id,
            title=task.title,
            description=task.description,
            priority=task.priority.value,
            status=task.status.value,
            due_date=task.due_date,
            created_at=task.created_at
        )


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: int, user_id: int = 1):
    """Delete a task."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Task).where(Task.id == task_id, Task.user_id == user_id)
        )
        task = result.scalar_one_or_none()
        
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        
        await session.delete(task)
        await session.commit()
        logger.info(f"Task deleted: {task_id}")
