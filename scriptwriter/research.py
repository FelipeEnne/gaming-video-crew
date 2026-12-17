"""Serper preflight research and safe error reporting."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from scriptwriter.game_evidence import GameEvidence, fetch_steam_app_details, steam_app_id


class SerperSearchError(RuntimeError):
    """A Serper failure with an optional HTTP status and safe diagnostic."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def create_serper_tool() -> Any:
    """Create the CrewAI Serper tool after checking its credential is configured."""
    if not os.getenv("SERPER_API_KEY"):
        raise SerperSearchError("SERPER_API_KEY is missing; configure it in .env.")
    from crewai_tools import SerperDevTool

    return SerperDevTool()


def _response_status(error: Exception) -> int | None:
    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)
    if status is not None:
        return int(status)
    for attribute in ("__cause__", "__context__"):
        nested = getattr(error, attribute, None)
        response = getattr(nested, "response", None)
        status = getattr(response, "status_code", None)
        if status is not None:
            return int(status)
    return None


def search_with_serper(search_tool: Any, query: str) -> list[dict[str, str]]:
    """Call Serper once, normalize useful organic results, and stop on auth errors."""
    tool_logger = logging.getLogger("crewai_tools.tools.serper_dev_tool.serper_dev_tool")
    previous_logger_state = tool_logger.disabled
    tool_logger.disabled = True
    try:
        raw_results = search_tool.run(search_query=query)
    except Exception as error:
        status = _response_status(error)
        if status in (401, 403):
            raise SerperSearchError(
                "Serper rejected SERPER_API_KEY with HTTP "
                f"{status}; confirm the value is an active Serper API key from the correct account. "
                "The variable is configured, but the credential was not accepted.",
                status_code=status,
            ) from None
        if status is not None:
            raise SerperSearchError(f"Serper request failed with HTTP {status}.", status_code=status) from None
        if isinstance(error, KeyError) and error.args == ("SERPER_API_KEY",):
            raise SerperSearchError("SERPER_API_KEY is missing; configure it in .env.") from None
        raise SerperSearchError("Serper request failed before returning search results.") from None
    finally:
        tool_logger.disabled = previous_logger_state

    if isinstance(raw_results, str):
        try:
            raw_results = json.loads(raw_results)
        except json.JSONDecodeError:
            raise SerperSearchError("Serper returned results that could not be parsed.") from None
    if not isinstance(raw_results, dict):
        raise SerperSearchError("Serper returned no usable search results.")

    organic = raw_results.get("organic", [])
    if not isinstance(organic, list):
        raise SerperSearchError("Serper returned no usable search results.")
    results = []
    for item in organic:
        if not isinstance(item, dict):
            continue
        title, link, snippet = (item.get(key) for key in ("title", "link", "snippet"))
        if all(isinstance(value, str) and value.strip() for value in (title, link, snippet)):
            results.append({"title": title.strip(), "link": link.strip(), "snippet": snippet.strip()})
    if not results:
        raise SerperSearchError("Serper returned no useful organic results.")
    return results


def validate_useful_results(results: Any, topic: str) -> list[dict[str, str]]:
    """Require enough well-formed sources to support the requested script."""
    if not isinstance(results, list):
        raise SerperSearchError("Serper returned no usable search results.")
    normalized = []
    for result in results:
        if not isinstance(result, dict):
            continue
        title, link, snippet = (result.get(key) for key in ("title", "link", "snippet"))
        if (
            isinstance(title, str)
            and title.strip()
            and isinstance(link, str)
            and re.match(r"^https?://", link.strip())
            and isinstance(snippet, str)
            and snippet.strip()
        ):
            normalized.append({"title": title.strip(), "link": link.strip(), "snippet": snippet.strip()})
    if not normalized:
        raise SerperSearchError("Serper returned no useful organic results.")

    topic_words = topic.casefold()
    is_2026_games_topic = "2026" in topic_words and bool(
        re.search(r"\b(games?|jogos?)\b", topic_words)
    )
    minimum_results = 3 if is_2026_games_topic else 1
    if len({result["link"] for result in normalized}) < minimum_results:
        raise SerperSearchError(
            f"Serper returned fewer than {minimum_results} useful sources for this topic."
        )
    return normalized


def parse_game_candidates(raw: Any, editorial_results: list[dict[str, str]]) -> list[dict[str, str]]:
    """Accept only candidate names traceable to one of the editorial search results."""
    text = getattr(raw, "raw", raw)
    text = str(text).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    try:
        payload = raw if isinstance(raw, dict) else json.loads(text)
    except json.JSONDecodeError as error:
        raise SerperSearchError("Candidate discovery did not return valid JSON.") from error
    if isinstance(payload, list):
        payload = {"games": payload}
    if not isinstance(payload, dict) or not isinstance(payload.get("games"), list):
        raise SerperSearchError("Candidate discovery did not return a games list.")
    editorial_urls = {item["link"] for item in editorial_results}
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in payload["games"][:10]:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        source = item.get("editorial_source_url")
        if not isinstance(name, str) or not name.strip() or source not in editorial_urls:
            continue
        key = re.sub(r"[^a-z0-9]+", "", name.casefold())
        if key and key not in seen:
            candidates.append({"name": name.strip(), "editorial_source_url": source})
            seen.add(key)
    if len(candidates) < 3:
        raise SerperSearchError("Editorial research did not produce at least three traceable game candidates.")
    return candidates


def steam_evidence_for_candidate(search_tool: Any, candidate: dict[str, str]) -> GameEvidence:
    """Resolve a candidate to its specific Steam page and extract page facts."""
    results = search_with_serper(
        search_tool,
        f'site:store.steampowered.com/app/ "{candidate["name"]}" Steam game',
    )
    urls: list[str] = []
    for result in results:
        app_id = steam_app_id(result["link"])
        if app_id:
            url = f"https://store.steampowered.com/app/{app_id}/"
            if url not in urls:
                urls.append(url)
    for url in urls:
        try:
            return fetch_steam_app_details(
                source_url=url,
                candidate_name=candidate["name"],
                editorial_source_url=candidate["editorial_source_url"],
            )
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    raise SerperSearchError(f"No matching Steam game page with verified release data for {candidate['name']}.")
