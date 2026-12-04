"""Health check endpoints."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient
import redis
import logging

from app.core.config import settings
from app.core.logging import token_tracker
from app.api.schemas import HealthResponse

router = APIRouter()
logger = logging.getLogger("ai_assistant")


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Check health of all services."""
    services = {}
    
    # Check Qdrant
    try:
        client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
        client.get_collections()
        services["qdrant"] = "healthy"
    except Exception:
        services["qdrant"] = "unhealthy"
    
    # Check Redis
    try:
        r = redis.from_url(settings.redis_url)
        r.ping()
        services["redis"] = "healthy"
    except Exception:
        services["redis"] = "unhealthy"
    
    # Overall status
    all_healthy = all(s == "healthy" for s in services.values())
    
    return HealthResponse(
        status="healthy" if all_healthy else "degraded",
        version="0.1.0",
        services=services
    )


@router.get("/metrics")
async def metrics():
    """Token usage and performance metrics."""
    return {
        "token_usage": token_tracker.get_stats(),
    }
