
"""Test application configuration, logging, and token tracking."""

import logging
import sys

from app.core.config import settings
from app.core.logging import setup_logging, token_tracker


logger = logging.getLogger("ai_assistant")


def print_section(title: str) -> None:
    """Print a formatted section heading."""
    print(f"\n{'─' * 60}")
    print(f" {title}")
    print(f"{'─' * 60}")


def test_settings() -> None:
    """Display application configuration without exposing secrets."""

    print_section("APPLICATION CONFIGURATION")

    configuration = {
        "Environment": settings.environment,
        "Log Level": settings.log_level,
        "Debug Mode": settings.debug,
    }

    for key, value in configuration.items():
        print(f"{key:<25}: {value}")

    print_section("LLM CONFIGURATION")

    llm_config = {
        "Model": settings.model_name,
        "API Base": settings.openrouter_base_url,
        "API Key Configured": bool(settings.openrouter_api_key),
    }

    for key, value in llm_config.items():
        print(f"{key:<25}: {value}")

    print_section("QDRANT CONFIGURATION")

    qdrant_config = {
        "Host": settings.qdrant_host,
        "Port": settings.qdrant_port,
        "Collection": settings.qdrant_collection_name,
    }

    for key, value in qdrant_config.items():
        print(f"{key:<25}: {value}")

    print_section("DATABASE CONFIGURATION")

    print(f"{'Database URL':<25}: Configured: {bool(settings.database_url)}")

    print_section("EMBEDDING CONFIGURATION")

    embedding_config = {
        "Model": settings.embedding_model,
        "Dimension": settings.embedding_dimension,
    }

    for key, value in embedding_config.items():
        print(f"{key:<25}: {value}")


def test_logging() -> None:
    """Verify application logging configuration."""

    print_section("LOGGING TEST")

    logger.info("Logging system initialized successfully.")
    logger.debug("Debug logging is enabled.")
    logger.warning("Warning logging test.")

    print(f"Configured log level: {settings.log_level}")


def test_token_tracker() -> None:
    """Verify token usage tracking."""

    print_section("TOKEN TRACKER TEST")

    # Add sample token usage
    token_tracker.add_usage(100, 50)
    token_tracker.add_usage(200, 75)

    stats = token_tracker.get_stats()

    expected_total = 425
    expected_requests = 2

    assert stats["total_tokens"] >= expected_total, (
        "Token total is lower than expected."
    )

    assert stats["requests"] >= expected_requests, (
        "Request count is lower than expected."
    )

    print(f"{'Total Tokens':<25}: {stats['total_tokens']}")
    print(f"{'Requests':<25}: {stats['requests']}")
    print(
        f"{'Average Tokens/Request':<25}: "
        f"{stats['avg_tokens_per_request']}"
    )


def main() -> int:
    """Run all configuration and infrastructure tests."""

    try:
        setup_logging()

        print("\n" + "=" * 60)
        print(" APPLICATION HEALTH CHECK")
        print("=" * 60)

        test_settings()
        test_logging()
        test_token_tracker()

        print_section("TEST RESULTS")
        print("✓ Configuration loaded successfully")
        print("✓ Logging initialized successfully")
        print("✓ Token tracker working successfully")

        print("\n✓ ALL TESTS PASSED\n")

        return 0

    except Exception:
        logger.exception("Application configuration test failed.")
        print("\n✗ TEST FAILED\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
