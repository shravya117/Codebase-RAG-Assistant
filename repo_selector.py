import json
import re
from typing import Any, Dict, List

from llm import run_llm

JSON_FALLBACK = {
    "best_index": 1,
    "reason": "Defaulted to the top search result due to parsing issues.",
    "alternatives": [],
}


def _format_repo(idx: int, repo: Dict[str, Any]) -> str:
    description = repo.get("description") or "No description provided."
    language = repo.get("language") or "Unknown"
    stars = repo.get("stargazers_count", 0)
    topics = ", ".join(repo.get("topics") or []) or "No topics"
    return (
        f"{idx}. {repo.get('full_name')}\n"
        f"   Description: {description}\n"
        f"   Language: {language} | ⭐ {stars}\n"
        f"   Topics: {topics}"
    )


def _extract_json_block(text: str) -> Dict[str, Any]:
    candidate = text.strip()
    if not candidate.startswith("{"):
        match = re.search(r"\{.*\}", candidate, re.S)
        candidate = match.group(0) if match else candidate

    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        return JSON_FALLBACK.copy()


def _build_ranked_indexes(best_index: int, alternatives: List[int], total: int, limit: int = 3) -> List[int]:
    ranked = []

    def add_index(idx: int):
        if 1 <= idx <= total and idx not in ranked:
            ranked.append(idx)

    add_index(best_index)

    for alt in alternatives or []:
        if isinstance(alt, int):
            add_index(alt)

    if len(ranked) < limit:
        for idx in range(1, total + 1):
            if len(ranked) >= limit:
                break
            add_index(idx)

    return ranked


def select_repository(idea: str, repos: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not repos:
        raise ValueError("No repositories available for selection.")

    if len(repos) == 1:
        return {
            "selected": repos[0],
            "selected_index": 1,
            "reason": "Only one repository was returned by the search.",
            "alternatives": [],
            "candidates": repos,
            "recommendations": [repos[0]],
        }

    repo_descriptions = "\n".join(_format_repo(idx, repo) for idx, repo in enumerate(repos, start=1))

    prompt = f"""
You will receive a user idea and a list of GitHub repositories returned by a search.
Choose the single repository that best matches the idea.

Idea:
{idea}

Candidate repositories:
{repo_descriptions}

Respond ONLY with valid JSON using this format:
{{
  "best_index": <1-based index of the best match>,
  "reason": "short explanation",
  "alternatives": [<indexes of other promising repos>]
}}
"""

    llm_response = run_llm(prompt)
    parsed = _extract_json_block(llm_response)

    best_index = parsed.get("best_index")

    if not isinstance(best_index, int) or not (1 <= best_index <= len(repos)):
        best_index = 1

    alternative_indexes = [idx for idx in parsed.get("alternatives") or [] if isinstance(idx, int)]
    ranked_indexes = _build_ranked_indexes(best_index, alternative_indexes, len(repos))

    alt_repos = []
    for idx in ranked_indexes[1:]:
        alt_repos.append(repos[idx - 1])

    recommendations = [repos[idx - 1] for idx in ranked_indexes]

    return {
        "selected": repos[best_index - 1],
        "selected_index": best_index,
        "reason": parsed.get("reason") or "LLM did not provide a reason.",
        "alternatives": alt_repos,
        "candidates": repos,
        "recommendations": recommendations,
    }
