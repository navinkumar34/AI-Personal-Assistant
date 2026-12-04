"""Pydantic request/response schemas."""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


# ==================
# Chat Schemas
# ==================

class MessageRequest(BaseModel):
    """Incoming chat message."""
    content: str = Field(..., min_length=1, max_length=5000)
    user_id: int = Field(default=1)  # Default for MVP


class MessageResponse(BaseModel):
    """Single chat message."""
    id: int
    role: str  # 'user' or 'assistant'
    content: str
    created_at: datetime
    metadata: Dict[str, Any] = {}


class ConversationResponse(BaseModel):
    """Conversation with messages."""
    id: int
    title: Optional[str]
    messages: List[MessageResponse] = []
    created_at: datetime


class HumanFeedbackRequest(BaseModel):
    """Human-in-the-loop feedback."""
    feedback: str = Field(..., min_length=1)
    approved: bool = True


# ==================
# Task Schemas
# ==================

class TaskPriorityEnum(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class TaskStatusEnum(str, Enum):
    todo = "todo"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"


class CreateTaskRequest(BaseModel):
    """Create a new task."""
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    priority: TaskPriorityEnum = TaskPriorityEnum.medium
    due_date: Optional[datetime] = None


class UpdateTaskRequest(BaseModel):
    """Update an existing task."""
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[TaskPriorityEnum] = None
    status: Optional[TaskStatusEnum] = None
    due_date: Optional[datetime] = None


class TaskResponse(BaseModel):
    """Task response."""
    id: int
    title: str
    description: Optional[str]
    priority: str
    status: str
    due_date: Optional[datetime]
    created_at: datetime


# ==================
# Document Schemas
# ==================

class DocumentResponse(BaseModel):
    """Document response."""
    id: int
    filename: str
    file_type: str
    file_size: int
    chunk_count: int
    created_at: datetime


class SearchRequest(BaseModel):
    """Semantic search request."""
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class SearchResult(BaseModel):
    """Single search result."""
    text: str
    score: float
    metadata: Dict[str, Any] = {}


# ==================
# Calendar Schemas
# ==================

class CreateCalendarEventRequest(BaseModel):
    """Create a new calendar event."""
    title: str = Field(..., min_length=1, max_length=200)
    date: str = Field(..., description="Date in YYYY-MM-DD format")
    time: str = Field(..., description="Time in HH:MM (24-hour) format")
    duration_minutes: int = Field(default=60, ge=5, le=480)
    description: Optional[str] = None
    attendees: Optional[List[str]] = None


class UpdateCalendarEventRequest(BaseModel):
    """Reschedule / edit a calendar event (all fields optional)."""
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    date: Optional[str] = Field(default=None, description="YYYY-MM-DD")
    time: Optional[str] = Field(default=None, description="HH:MM (24-hour)")
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    description: Optional[str] = None


class CalendarEventResponse(BaseModel):
    """Single calendar event response."""
    id: str
    title: str
    date: str
    time: str
    end_time: Optional[str] = None
    duration_minutes: int
    description: Optional[str]
    attendees: Optional[List[str]]
    created_at: str


# ==================
# Workflow Schemas
# ==================

class WorkflowStatusResponse(BaseModel):
    """Workflow run status."""
    run_id: str
    status: str  # 'running', 'paused', 'completed', 'error'
    current_agent: Optional[str]
    requires_human_input: bool
    last_message: Optional[str]


# ==================
# Health Schemas
# ==================

class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    services: Dict[str, str]
