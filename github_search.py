import os
import re
import threading
import time
from typing import Any, Dict, List, Optional

import requests

GITHUB_API_URL = os.getenv("GITHUB_API_URL", "https://api.github.com")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
USER_AGENT = os.getenv("GITHUB_USER_AGENT", "Codebase-RAG-Assistant")
DEFAULT_TIMEOUT = 15
CACHE_TTL_SECONDS = int(os.getenv("GITHUB_SEARCH_CACHE_TTL", "300"))
MAX_RETRIES = max(1, int(os.getenv("GITHUB_SEARCH_MAX_RETRIES", "3")))
RETRY_SLEEP_SECONDS = float(os.getenv("GITHUB_SEARCH_RETRY_SLEEP", "1.5"))

STOP_WORDS = {
    "search",
    "find",
    "repo",
    "repository",
    "github",
    "where",
    "that",
    "project",
    "describe",
    "about",
    "please",
    "idea",
}


class GitHubSearchError(RuntimeError):
    """Raised when the GitHub search API fails."""


_SEARCH_CACHE: Dict[str, Dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()


def _cache_key(query: str, per_page: int) -> str:
    return f"{query.lower()}::{per_page}"


def _get_cached_results(key: str) -> Optional[List[Dict[str, Any]]]:
    if CACHE_TTL_SECONDS <= 0:
        return None

    with _CACHE_LOCK:
        record = _SEARCH_CACHE.get(key)
        if not record:
            return None
        if time.time() - record["timestamp"] > CACHE_TTL_SECONDS:
            _SEARCH_CACHE.pop(key, None)
            return None
        return record["results"]


def _set_cache(key: str, results: List[Dict[str, Any]]) -> None:
    if CACHE_TTL_SECONDS <= 0:
        return

    with _CACHE_LOCK:
        _SEARCH_CACHE[key] = {"timestamp": time.time(), "results": results}


def _build_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER_AGENT,
    }

    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    return headers


def _normalize_repo(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": item.get("id"),
        "full_name": item.get("full_name"),
        "description": item.get("description"),
        "html_url": item.get("html_url"),
        "language": item.get("language"),
        "stargazers_count": item.get("stargazers_count", 0),
        "topics": item.get("topics", []),
        "pushed_at": item.get("pushed_at"),
        "owner": (item.get("owner") or {}).get("login"),
    }


def _normalize_idea_text(idea: str) -> str:
    tokens = re.split(r"\s+", idea)
    filtered = [t for t in tokens if t and t.lower() not in STOP_WORDS]
    cleaned = " ".join(filtered).strip()
    return cleaned or idea.strip()


def _generate_queries(idea: str) -> List[str]:
    base = _normalize_idea_text(idea)
    base = base[:256]

    hints = [
        base,
        f"{base} github",
        f"{base} project",
        f"{base} open source",
        f"career guidance {base}",
        f"{base} career guidance",
        f"{base} career recommendation",
        f"{base} career counseling",
        f"{base} career advisor",
        f"{base} career path",
        f"{base} job recommendation",
        f"{base} job guidance",
        f"{base} career choice",
    ]

    queries = []
    seen = set()
    for hint in hints:
        candidate = " ".join(hint.split()).strip()
        if not candidate:
            continue
        lowered = candidate.lower()
        if lowered not in seen:
            seen.add(lowered)
            queries.append(candidate)
    return queries


def search_repositories(query: str, per_page: int = 5) -> List[Dict[str, Any]]:
    """Query the GitHub search API for repositories that match the idea."""
    if not query or not query.strip():
        return []

    per_page = max(1, min(per_page, 10))
    queries = _generate_queries(query)

    if not queries:
        return []

    last_error = None

    for candidate in queries:
        cache_key = _cache_key(candidate, per_page)
        cached = _get_cached_results(cache_key)
        if cached is not None:
            return cached

        params = {
            "q": candidate,
            "sort": "stars",
            "order": "desc",
            "per_page": per_page,
        }

        response = None
        for attempt in range(1, MAX_RETRIES + 1):
            response = requests.get(
                f"{GITHUB_API_URL}/search/repositories",
                params=params,
                headers=_build_headers(),
                timeout=DEFAULT_TIMEOUT,
            )

            if response.status_code == 200 or response.status_code == 422:
                break

            if response.status_code in {403, 429} and attempt < MAX_RETRIES:
                # Basic backoff to reduce rate-limit churn.
                time.sleep(RETRY_SLEEP_SECONDS * attempt)
                continue

            break

        if response is None:
            continue

        if response.status_code == 422:
            continue

        if response.status_code != 200:
            last_error = response
            continue

        data = response.json()
        items = data.get("items", [])
        if items:
            normalized = [_normalize_repo(item) for item in items]
            _set_cache(cache_key, normalized)
            return normalized

    if last_error is not None:
        raise GitHubSearchError(
            f"GitHub search failed with status {last_error.status_code}: {last_error.text[:200]}"
        )

    return []
