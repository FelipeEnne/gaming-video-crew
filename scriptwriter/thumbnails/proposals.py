"""Parsing and validation for structured thumbnail proposals."""

from __future__ import annotations

import json
import re
from typing import Any

from scriptwriter.language import detect_output_language

REQUIRED_FIELDS = {"title", "inspiration", "prompt", "overlay_text"}


def _result_text(result: Any) -> str:
    raw = getattr(result, "raw", None)
    if raw is None:
        raw = result
    text = str(raw).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    return text


def parse_proposals(result: Any, *, language: str | None = None) -> list[dict[str, str]]:
    """Parse a CrewAI result and require exactly three complete proposals."""
    try:
        proposals = json.loads(_result_text(result))
    except json.JSONDecodeError as error:
        raise ValueError("Thumbnail Designer must return a valid JSON array.") from error
    if not isinstance(proposals, list) or len(proposals) != 3:
        raise ValueError("Thumbnail Designer must return exactly three proposals.")

    normalized: list[dict[str, str]] = []
    for index, proposal in enumerate(proposals, start=1):
        if not isinstance(proposal, dict) or set(proposal) != REQUIRED_FIELDS:
            raise ValueError(
                f"Thumbnail proposal {index} must contain exactly title, inspiration, prompt, and overlay_text."
            )
        if any(not isinstance(proposal[field], str) or not proposal[field].strip() for field in REQUIRED_FIELDS):
            raise ValueError(f"Thumbnail proposal {index} has an empty or invalid field.")
        normalized.append({field: proposal[field].strip() for field in ("title", "inspiration", "prompt", "overlay_text")})

    if language is not None:
        for index, proposal in enumerate(normalized, start=1):
            for field in ("title", "inspiration", "prompt", "overlay_text"):
                if detect_output_language(proposal[field]) != language:
                    raise ValueError(f"Thumbnail proposal {index} {field} must be in {language}.")

    if len({item["prompt"].casefold() for item in normalized}) != 3:
        raise ValueError("Thumbnail proposals must use three distinct visual prompts.")
    return normalized
