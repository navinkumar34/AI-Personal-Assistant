"""Web search integration using DuckDuckGo.
It preserves the SearchTool.web_search() interface used by ResearchAgent.
"""
from __future__ import annotations

import logging
from typing import Any

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS

from app.core.config import settings

logger = logging.getLogger("ai_assistant")


class SearchUnavailableError(RuntimeError):
    """Raised when DuckDuckGo cannot be reached through available backends."""


class SearchTool:
    """DuckDuckGo web search. No API key or paid account is required."""

    def __init__(self) -> None:
        self.timeout = settings.search_timeout

    @staticmethod
    def _is_recent_query(query: str) -> bool:
        q = query.lower()
        return any(term in q for term in (
            "latest", "recent", "today", "this week", "this month",
            "currently", "2026",
        ))

    def web_search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[dict[str, Any]]:
        """Return normalized search results with title, URL and snippet.

        Tries multiple DuckDuckGo backends because availability can vary by
        network/provider. A provider failure is distinguished from zero results.
        """
        if not query or not query.strip():
            return []

        query = query.strip()
        max_results = max(1, min(int(max_results), 20))
        timelimit = "y" if self._is_recent_query(query) else None
        errors: list[str] = []

        for backend in ("auto", "html", "lite"):
            try:
                logger.info(
                    "DuckDuckGo search started (backend=%s, query=%r)",
                    backend,
                    query,
                )
                with DDGS(timeout=self.timeout) as ddgs:
                    raw_results = list(
                        ddgs.text(
                            query,
                            max_results=max_results,
                            backend=backend,
                            timelimit=timelimit,
                        )
                    )

                results: list[dict[str, str]] = []
                seen_urls: set[str] = set()
                for item in raw_results:
                    url = str(item.get("href") or item.get("url") or "").strip()
                    title = str(item.get("title") or "Untitled").strip()
                    snippet = str(item.get("body") or item.get("snippet") or "").strip()

                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)
                    results.append({
                        "title": title,
                        "url": url,
                        "snippet": snippet,
                    })

                logger.info(
                    "DuckDuckGo returned %d results (backend=%s)",
                    len(results),
                    backend,
                )
                # An empty successful response is a valid result; don't keep
                # hammering other backends for the same query.
                return results

            except Exception as exc:
                errors.append(f"{backend}: {type(exc).__name__}: {exc}")
                logger.warning(
                    "DuckDuckGo backend %s failed: %s",
                    backend,
                    exc,
                    exc_info=True,
                )

        raise SearchUnavailableError(
            "DuckDuckGo search failed on all available backends. "
            + " | ".join(errors)
        )

    def extract_content(self, url: str) -> str:
        """Fetch and extract readable page text (best-effort, no paid API)."""
        if not url or not url.startswith(("http://", "https://")):
            return ""

        try:
            response = requests.get(
                url,
                timeout=self.timeout,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (compatible; AIPersonalAssistant/1.0)"
                    )
                },
            )
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")

            for element in soup(("script", "style", "noscript", "header", "footer")):
                element.decompose()

            return " ".join(soup.get_text(" ").split())[:10000]

        except Exception:
            logger.exception("Failed to extract page content from %s", url)
            return ""


_search_tool: SearchTool | None = None


def get_search_tool() -> SearchTool:
    """Return the process-wide SearchTool instance."""
    global _search_tool
    if _search_tool is None:
        _search_tool = SearchTool()
    return _search_tool
