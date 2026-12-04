"""FastAPI application entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from app.core.config import settings
from app.core.logging import setup_logging
from app.core.database import init_db
from app.core.exceptions import AppException, app_exception_handler, generic_exception_handler
from app.api.routes import chat, tasks, documents, calendar, workflow, health, stream
from app.api.middleware.logging import RequestLoggingMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    # Startup
    setup_logging()
    logger = logging.getLogger("ai_assistant")
    logger.info("Starting AI Personal Assistant...")
    
    # Initialize database
    await init_db()
    
    logger.info("✅ Application started successfully")
    
    yield
    
    # Shutdown
    from app.graph.checkpointer import close_checkpointer
    await close_checkpointer()
    logger.info("Shutting down...")


# Create FastAPI app
app = FastAPI(
    title="AI Personal Assistant",
    description="Multi-agent AI assistant with LangGraph orchestration",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware - allow frontend origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost",
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logging Middleware
app.add_middleware(RequestLoggingMiddleware)

# Exception handlers
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["Tasks"])
app.include_router(documents.router, prefix="/api/documents", tags=["Documents"])
app.include_router(calendar.router, prefix="/api/calendar", tags=["Calendar"])  # ← added
app.include_router(workflow.router, prefix="/api/workflow", tags=["Workflow"])
app.include_router(stream.router, prefix="/api/stream", tags=["Streaming"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
