"""Structured facts extracted from a game's specific official store page."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class GameEvidence:
    name: str
    release_date: str
    release_status: str
    gameplay_description: str
    source_url: str
    date_evidence: str
    editorial_source_url: str
    indie_source_url: str = ""


def evidence_to_dict(evidence: GameEvidence) -> dict[str, str]:
    return asdict(evidence)


def evidence_from_dict(value: dict[str, Any]) -> GameEvidence:
    fields = GameEvidence.__dataclass_fields__
    if set(value) != set(fields) or any(not isinstance(value[key], str) for key in fields):
        raise ValueError("Game evidence must contain all verified string fields.")
    return GameEvidence(**value)


def load_game_evidence(path: Path) -> list[GameEvidence]:
    if not path.is_file():
        raise ValueError(f"Verified game evidence is missing: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Verified game evidence is invalid JSON: {path}") from error
    if not isinstance(payload, list) or not payload:
        raise ValueError(f"Verified game evidence is empty or invalid: {path}")
    return [evidence_from_dict(item) for item in payload if isinstance(item, dict)]


def normalize_game_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.casefold())


def steam_app_id(url: str) -> str | None:
    match = re.match(r"https?://store\.steampowered\.com/app/(\d+)(?:/|$|\?)", url.strip(), re.I)
    return match.group(1) if match else None


def _parse_steam_date(value: str) -> str:
    for pattern in ("%d %b, %Y", "%b %d, %Y", "%B %d, %Y", "%d %B, %Y"):
        try:
            return datetime.strptime(value.strip(), pattern).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Steam release date has an unsupported format: {value!r}")


def _plain_text(value: str) -> str:
    from html import unescape

    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def parse_steam_app_details(
    payload: dict[str, Any],
    *,
    app_id: str,
    source_url: str,
    candidate_name: str,
    editorial_source_url: str,
    early_access_date: str | None = None,
) -> GameEvidence:
    app = payload.get(app_id)
    if not isinstance(app, dict) or not app.get("success") or not isinstance(app.get("data"), dict):
        raise ValueError("Steam did not return public game details for this app.")
    data = app["data"]
    release = data.get("release_date") or {}
    if not isinstance(release, dict):
        raise ValueError("Steam page is missing release date data.")
    raw_date = release.get("date")
    if release.get("coming_soon") or not isinstance(raw_date, str) or not raw_date.strip():
        raise ValueError("Steam page does not confirm an already released game.")
    release_date = _parse_steam_date(raw_date)
    categories = data.get("categories") or []
    descriptions = {
        item.get("description", "").casefold()
        for item in categories
        if isinstance(item, dict)
    }
    early_access_date_matches = False
    if early_access_date:
        try:
            early_access_date_matches = _parse_steam_date(early_access_date) == release_date
        except ValueError:
            # An unrecognized optional EA label cannot override the parsed release date.
            early_access_date_matches = False
    release_status = (
        "Early Access"
        if "early access" in descriptions or early_access_date_matches
        else "Full release"
    )
    name = str(data.get("name", "")).strip()
    gameplay = _plain_text(str(data.get("short_description", "")))
    if not name or not gameplay:
        raise ValueError("Steam page is missing the game name or gameplay description.")
    if normalize_game_name(name) != normalize_game_name(candidate_name):
        raise ValueError(f"Steam result is for {name!r}, not candidate {candidate_name!r}.")
    return GameEvidence(
        name=name,
        release_date=release_date,
        release_status=release_status,
        gameplay_description=gameplay,
        source_url=source_url,
        date_evidence=raw_date.strip(),
        editorial_source_url=editorial_source_url,
    )


def fetch_steam_app_details(
    *,
    source_url: str,
    candidate_name: str,
    editorial_source_url: str,
    opener=urlopen,
) -> GameEvidence:
    app_id = steam_app_id(source_url)
    if not app_id:
        raise ValueError("A specific Steam game page URL is required.")
    api_url = f"https://store.steampowered.com/api/appdetails?appids={app_id}&l=english&cc=us"
    request = Request(api_url, headers={"User-Agent": "GamingVideoCrew/1.0"})
    with opener(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    page_request = Request(
        f"https://store.steampowered.com/app/{app_id}/?l=english",
        headers={"User-Agent": "GamingVideoCrew/1.0"},
    )
    with opener(page_request, timeout=20) as response:
        page_text = response.read().decode("utf-8", errors="replace")
    plain_page = _plain_text(page_text)
    early_access_match = re.search(
        r"Early Access Release Date\s*:?\s*((?:\d{1,2} [A-Za-z]{3},? \d{4})|(?:[A-Za-z]+ \d{1,2},? \d{4}))",
        plain_page,
        re.IGNORECASE,
    )
    return parse_steam_app_details(
        payload,
        app_id=app_id,
        source_url=f"https://store.steampowered.com/app/{app_id}/",
        candidate_name=candidate_name,
        editorial_source_url=editorial_source_url,
        early_access_date=early_access_match.group(1) if early_access_match else None,
    )
