
"""Logging configuration with structured output and token tracking."""

import json
import logging
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any

from .config import settings


# --------------------------------------------------
# Structured JSON Formatter
# --------------------------------------------------

class StructuredFormatter(logging.Formatter):
    """Format log records as structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        """Convert a log record into a JSON string."""

        log_data: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Include additional structured fields.
        extra_data = getattr(record, "extra_data", None)

        if isinstance(extra_data, dict):
            log_data.update(extra_data)

        # Include exception details when available.
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Include stack trace information when available.
        if record.stack_info:
            log_data["stack"] = self.formatStack(record.stack_info)

        return json.dumps(log_data, default=str)


# --------------------------------------------------
# Logging Configuration
# --------------------------------------------------

def setup_logging() -> None:
    """Configure application-wide logging."""

    # Get the application logger.
    logger = logging.getLogger("ai_assistant")

    # Validate the configured logging level.
    log_level = settings.log_level.upper()
    numeric_level = numeric_level = getattr(logging, log_level.upper(), None)

    if not isinstance(numeric_level, int):
        raise ValueError(f"Invalid logging level: {log_level}")

    logger.setLevel(numeric_level)

    # Prevent duplicate handlers during repeated initialization.
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()

    # Create a console handler.
    console_handler = logging.StreamHandler(sys.stdout)

    # Select formatter based on environment.
    if settings.environment.lower() == "production":
        formatter = StructuredFormatter()
    else:
        formatter = logging.Formatter(
            fmt=(
                "%(asctime)s | %(levelname)s | "
                "%(name)s | %(message)s"
            ),
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    console_handler.setFormatter(formatter)

    # Attach the handler to the application logger.
    logger.addHandler(console_handler)

    # Prevent logs from being propagated to the root logger.
    logger.propagate = False


# --------------------------------------------------
# Token Usage Tracker
# --------------------------------------------------

@dataclass
class TokenUsageTracker:
    """Thread-safe tracker for LLM token consumption."""

    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    requests: int = 0

    # Lock protects counters during concurrent requests.
    _lock: Lock = field(
        default_factory=Lock,
        init=False,
        repr=False,
        compare=False,
    )

    def add_usage(self, prompt: int, completion: int) -> None:
        """Record token usage for an LLM request."""

        if prompt < 0 or completion < 0:
            raise ValueError("Token counts cannot be negative.")

        with self._lock:
            self.prompt_tokens += prompt
            self.completion_tokens += completion
            self.total_tokens += prompt + completion
            self.requests += 1

    def get_stats(self) -> dict[str, int]:
        """Return a snapshot of token usage statistics."""

        with self._lock:
            average = (
                self.total_tokens // self.requests
                if self.requests > 0
                else 0
            )

            return {
                "total_tokens": self.total_tokens,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "requests": self.requests,
                "avg_tokens_per_request": average,
            }

    def reset(self) -> None:
        """Reset all token usage counters."""

        with self._lock:
            self.total_tokens = 0
            self.prompt_tokens = 0
            self.completion_tokens = 0
            self.requests = 0


# --------------------------------------------------
# Global Instances
# --------------------------------------------------

logger = logging.getLogger("ai_assistant")

token_tracker = TokenUsageTracker()
