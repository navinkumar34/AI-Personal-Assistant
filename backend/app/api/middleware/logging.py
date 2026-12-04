"""Request/response logging middleware."""
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import logging
import time
import uuid

logger = logging.getLogger("ai_assistant")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log all requests with timing and correlation IDs."""
    
    async def dispatch(self, request: Request, call_next):
        # Generate correlation ID
        correlation_id = str(uuid.uuid4())[:8]
        request.state.correlation_id = correlation_id
        
        start_time = time.time()
        
        logger.info(
            f"[{correlation_id}] {request.method} {request.url.path} - START"
        )
        
        try:
            response = await call_next(request)
            duration_ms = round((time.time() - start_time) * 1000)
            
            logger.info(
                f"[{correlation_id}] {request.method} {request.url.path} "
                f"- {response.status_code} ({duration_ms}ms)"
            )
            
            # Add correlation ID to response headers
            response.headers["X-Correlation-ID"] = correlation_id
            return response
            
        except Exception as e:
            duration_ms = round((time.time() - start_time) * 1000)
            logger.error(
                f"[{correlation_id}] {request.method} {request.url.path} "
                f"- ERROR ({duration_ms}ms): {e}"
            )
            raise
