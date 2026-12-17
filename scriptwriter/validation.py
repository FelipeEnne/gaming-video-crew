"""Validation gates for researched scripts and Reviewer edits."""

from __future__ import annotations

import re
from typing import Any

PLACEHOLDER_PATTERN = re.compile(
    r"\[\s*(?:insert\b[^\]]*|placeholder\b[^\]]*|fill\s+in\b[^\]]*|provide\b[^\]]*|(?:source|game\s+title|release\s+date)\s+(?:for|goes\s+here)\b[^\]]*)\]"
    r"|\b(?:TODO|TBD|lorem ipsum)\b|\bunable to access the internet\b|\blast known data\b",
    re.IGNORECASE,
)
GAME_HEADING_PATTERN = re.compile(r"(?m)^###\s*(\d+)[.)]\s+(.+?)\s*$")
RELEASE_DATE_PATTERN = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:release date|data de lançamento)(?:\*\*)?\s*:\s*(\d{4}-\d{2}-\d{2})\b"
)
MARKDOWN_URL_PATTERN = re.compile(r"\[[^\]]+\]\((https?://[^)]+)\)")
RESEARCH_DATE_PATTERN = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:research date|data da pesquisa)(?:\*\*)?\s*:\s*(\d{4}-\d{2}-\d{2})\b"
)


class ScriptValidationError(ValueError):
    """A generated or revised script is incomplete or lost verified content."""


def _game_entries(script: str) -> list[dict[str, Any]]:
    headings = list(GAME_HEADING_PATTERN.finditer(script))
    entries: list[dict[str, Any]] = []
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(script)
        block = script[match.end():end]
        title = re.sub(r"[*_`\[\]]", "", match.group(2)).strip()
        dates = RELEASE_DATE_PATTERN.findall(block)
        urls = MARKDOWN_URL_PATTERN.findall(block)
        entries.append({"number": int(match.group(1)), "title": title, "dates": dates, "urls": urls})
    return entries


def _is_2026_games_topic(topic: str, script: str) -> bool:
    text = f"{topic}\n{script}".casefold()
    return "2026" in text and bool(re.search(r"\b(games?|jogos?)\b", text))


def validate_script_content(
    script: str,
    *,
    topic: str = "",
    research_results: list[dict[str, str]] | None = None,
    research_date: str | None = None,
) -> None:
    """Reject placeholders and enforce sourced 2026 game-ranking structure."""
    if not script.strip():
        raise ScriptValidationError("Script is empty; no thumbnails can be generated.")
    if PLACEHOLDER_PATTERN.search(script):
        raise ScriptValidationError("Script contains unresolved placeholders; thumbnails were not generated.")
    if not MARKDOWN_URL_PATTERN.search(script):
        raise ScriptValidationError("Script has no linked sources; thumbnails were not generated.")

    if not _is_2026_games_topic(topic, script):
        return

    date_match = RESEARCH_DATE_PATTERN.search(script)
    if not date_match:
        raise ScriptValidationError("2026 ranking is missing its research date.")
    stated_research_date = date_match.group(1)
    if research_date is not None and stated_research_date != research_date:
        raise ScriptValidationError(
            f"2026 ranking research date must match the actual research date ({research_date})."
        )
    if not re.search(r"\b(criteria|crit[eé]rios)\b", script, re.IGNORECASE):
        raise ScriptValidationError("2026 ranking is missing its ranking criteria.")

    entries = _game_entries(script)
    if len(entries) < 3:
        raise ScriptValidationError("2026 ranking must identify at least three games in numbered sections.")
    source_urls = {result["link"] for result in (research_results or []) if result.get("link")}
    for entry in entries:
        if not entry["title"] or PLACEHOLDER_PATTERN.search(entry["title"]):
            raise ScriptValidationError(f"Ranking entry {entry['number']} has no identified game title.")
        if not entry["dates"]:
            raise ScriptValidationError(
                f"Ranking entry {entry['number']} ({entry['title']}) is missing an ISO release date."
            )
        if any(release_date > stated_research_date for release_date in entry["dates"]):
            raise ScriptValidationError(
                f"Ranking entry {entry['number']} ({entry['title']}) includes a game released after the research date."
            )
        if not entry["urls"]:
            raise ScriptValidationError(
                f"Ranking entry {entry['number']} ({entry['title']}) has no linked release-date source."
            )
        if source_urls and not any(url in source_urls for url in entry["urls"]):
            raise ScriptValidationError(
                f"Ranking entry {entry['number']} ({entry['title']}) cites no URL from the Serper research results."
            )


def validate_reviewed_script(original_script: str, revised_script: str) -> None:
    """Ensure Reviewer retained game names, release dates, source URLs, and research context."""
    validate_script_content(revised_script)
    original_entries = _game_entries(original_script)
    revised_entries = {entry["title"].casefold(): entry for entry in _game_entries(revised_script)}
    for entry in original_entries:
        revised_entry = revised_entries.get(entry["title"].casefold())
        if revised_entry is None:
            raise ScriptValidationError(f"Reviewer removed game name '{entry['title']}'.")
        if not set(entry["dates"]).issubset(set(revised_entry["dates"])):
            missing_date = next(date for date in entry["dates"] if date not in revised_entry["dates"])
            raise ScriptValidationError(
                f"Reviewer removed release date {missing_date} for '{entry['title']}'."
            )
        if not set(entry["urls"]).issubset(set(revised_entry["urls"])):
            raise ScriptValidationError(f"Reviewer removed a source link for '{entry['title']}'.")

    original_research_date = RESEARCH_DATE_PATTERN.search(original_script)
    if original_research_date and original_research_date.group(1) not in revised_script:
        raise ScriptValidationError("Reviewer removed the research date.")
