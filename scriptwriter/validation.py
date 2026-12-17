"""Validation gates for researched scripts and Reviewer edits."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from scriptwriter.game_evidence import GameEvidence, normalize_game_name

PLACEHOLDER_PATTERN = re.compile(
    r"\[\s*(?:insert\b[^\]]*|placeholder\b[^\]]*|fill\s+in\b[^\]]*|provide\b[^\]]*|(?:source|game\s+title|release\s+date)\s+(?:for|goes\s+here)\b[^\]]*)\]"
    r"|\b(?:TODO|TBD|lorem ipsum)\b|\bunable to access the internet\b|\blast known data\b",
    re.IGNORECASE,
)
GAME_HEADING_PATTERN = re.compile(r"(?m)^###\s*(?:\*\*)?(\d+)[.)]\s+(.+?)\s*(?:\*\*)?\s*$")
RELEASE_DATE_PATTERN = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:release date|released on|data de lançamento|lançado em)(?:\*\*)?\s*:?\s*(?:\*\*)?\s*(\d{4}-\d{2}-\d{2})\b"
)
MARKDOWN_URL_PATTERN = re.compile(r"\[[^\]]+\]\((https?://[^)]+)\)")
RESEARCH_DATE_PATTERN = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:research date|data da pesquisa)(?:\*\*)?\s*:\s*(\d{4}-\d{2}-\d{2})\b"
)
RELEASE_STATUS_PATTERN = re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:release status|status de lançamento)(?:\*\*)?\s*:?\s*(?:\*\*)?\s*(Early Access|Full release)\s*(?:\*\*)?\s*$")
STORE_DATE_EVIDENCE_PATTERN = re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:store date evidence|evidência da data na loja)(?:\*\*)?\s*:?\s*(?:\*\*)?\s*(.+?)\s*(?:\*\*)?\s*$")
GAMEPLAY_PATTERN = re.compile(r"(?ims)^\s*(?:[-*]\s*)?(?:\*\*)?(?:gameplay|descrição do gameplay)(?:\*\*)?\s*:?\s*(?:\*\*)?\s*(.+?)(?=^\s*(?:[-*]\s*)?(?:\*\*)?(?:release date|released on|data de lançamento|lançado em|release status|status de lançamento|store date evidence|evidência da data na loja|source|fonte)(?:\*\*)?\s*:?|^\s*\[[^\]]+\]\(https?://|^\s*---\s*$|\Z)")


class ScriptValidationError(ValueError):
    """A generated or revised script is incomplete or lost verified content."""


def add_research_date_if_missing(
    script: str,
    *,
    topic: str,
    research_date: str,
    language: str,
) -> str:
    """Add the known research date to a 2026 games script when the model omitted it."""
    if not _is_2026_games_topic(topic, script) or RESEARCH_DATE_PATTERN.search(script):
        return script
    label = "Data da pesquisa" if language == "Brazilian Portuguese" else "Research date"
    lines = script.splitlines()
    heading_index = next(
        (index for index, line in enumerate(lines) if re.match(r"^\s*#\s+", line)),
        -1,
    )
    lines.insert(heading_index + 1, f"\n{label}: {research_date}")
    return "\n".join(lines)


def add_indie_eligibility_criteria_if_missing(
    script: str,
    *,
    topic: str,
    language: str,
) -> str:
    """Make the independently-owned and Early Access inclusion rules explicit."""
    if not re.search(r"\bindie\b", topic, re.IGNORECASE):
        return script
    indie_criteria = re.search(
        r"independently owned at the time|independent studio at launch|"
        r"est[uú]dio (?:era|foi|[ée]) independente no momento|"
        r"independ[eê]ncia do est[uú]dio no momento",
        script,
        re.IGNORECASE,
    )
    early_access_criteria = re.search(
        r"public steam early access launch in 2026 qualifies|"
        r"early access.{0,180}(?:qualif|count|includ|eligib)|"
        r"(?:qualif|count|includ|eligib).{0,180}early access|"
        r"lan[cç]amento p[uú]blico de early access em 2026 conta",
        script,
        re.IGNORECASE | re.DOTALL,
    )
    if indie_criteria and early_access_criteria:
        return script
    if language == "Brazilian Portuguese":
        criteria = (
            "## Critérios de elegibilidade\n\n"
            "Indie significa que o estúdio desenvolvedor era independente no momento do primeiro lançamento público do jogo; jogos cujo estúdio era controlado por uma grande publicadora nessa data ficam de fora.\n\n"
            "Um lançamento público de Early Access na Steam em 2026 conta; usamos a data de lançamento de Early Access da Steam como a data de lançamento e mantemos o status Early Access até a Steam indicar lançamento completo."
        )
    else:
        criteria = (
            "## Eligibility Criteria\n\n"
            "Indie means the developer studio was independently owned at the time of the game's first public launch; games whose developer was controlled by a major publisher at that date are excluded.\n\n"
            "A public Steam Early Access launch in 2026 qualifies; count Steam's Early Access release date as the launch date and label the game Early Access until Steam lists a full release."
        )
    research_date_match = RESEARCH_DATE_PATTERN.search(script)
    insert_at = research_date_match.end() if research_date_match else 0
    if research_date_match:
        line_end = script.find("\n", insert_at)
        if line_end >= 0:
            insert_at = line_end
    return script[:insert_at] + "\n\n" + criteria + "\n\n" + script[insert_at:].lstrip("\n")


def add_verified_indie_sources(script: str, game_evidence: list[GameEvidence]) -> str:
    """Put supplied official studio-independence evidence in that game's section."""
    headings = list(GAME_HEADING_PATTERN.finditer(script))
    additions: list[tuple[int, str]] = []
    for index, heading in enumerate(headings):
        title = re.sub(r"[*_`\[\]]", "", heading.group(2)).strip()
        evidence = next(
            (item for item in game_evidence if normalize_game_name(item.name) == normalize_game_name(title)),
            None,
        )
        if not evidence or not evidence.indie_source_url:
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(script)
        block = script[heading.start():end]
        if evidence.indie_source_url in block:
            continue
        additions.append((end, f"- **Official indie eligibility source:** [Independent studio information](%s)\n\n" % evidence.indie_source_url))
    for position, addition in reversed(additions):
        script = script[:position] + addition + script[position:]
    return script


def _game_entries(script: str) -> list[dict[str, Any]]:
    headings = list(GAME_HEADING_PATTERN.finditer(script))
    entries: list[dict[str, Any]] = []
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(script)
        block = script[match.end():end]
        title = re.sub(r"[*_`\[\]]", "", match.group(2)).strip()
        dates = RELEASE_DATE_PATTERN.findall(block)
        urls = MARKDOWN_URL_PATTERN.findall(block)
        statuses = RELEASE_STATUS_PATTERN.findall(block)
        date_evidence = STORE_DATE_EVIDENCE_PATTERN.findall(block)
        gameplay_match = GAMEPLAY_PATTERN.search(block)
        gameplay = re.sub(r"\s+", " ", gameplay_match.group(1)).strip() if gameplay_match else ""
        entries.append({
            "number": int(match.group(1)),
            "title": title,
            "dates": dates,
            "urls": urls,
            "statuses": statuses,
            "date_evidence": [value.strip() for value in date_evidence],
            "gameplay": gameplay,
        })
    return entries


def _is_2026_games_topic(topic: str, script: str) -> bool:
    text = f"{topic}\n{script}".casefold()
    return "2026" in text and bool(re.search(r"\b(games?|jogos?)\b", text))


def is_2026_games_topic(topic: str = "", script: str = "") -> bool:
    return _is_2026_games_topic(topic, script)


def _ranking_year(topic: str) -> str | None:
    match = re.search(r"\b(20\d{2})\b", topic)
    return match.group(1) if match else None


def _date_evidence_matches(values: list[str], release_date: str) -> bool:
    if len(values) != 1:
        return False
    for pattern in ("%d %b, %Y", "%b %d, %Y", "%B %d, %Y", "%d %B, %Y"):
        try:
            parsed = datetime.strptime(values[0].strip(), pattern).date().isoformat()
        except ValueError:
            continue
        if parsed == release_date:
            return True
    return False


def validate_script_content(
    script: str,
    *,
    topic: str = "",
    research_results: list[dict[str, str]] | None = None,
    research_date: str | None = None,
    game_evidence: list[GameEvidence] | None = None,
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
    if not re.search(
        r"\b(criteria|crit[eé]rios)\b|how we ranked|how we selected|como classificamos|como selecionamos|ranking factors",
        script,
        re.IGNORECASE,
    ):
        raise ScriptValidationError("2026 ranking is missing its ranking criteria.")
    if re.search(r"\bindie\b", topic, re.IGNORECASE):
        indie_criteria = re.search(
            r"independently owned at the time|independent studio at launch|"
            r"est[uú]dio (?:era|foi|[ée]) independente no momento|"
            r"independ[eê]ncia do est[uú]dio no momento",
            script,
            re.IGNORECASE,
        )
        early_access_criteria = re.search(
            r"public steam early access launch in 2026 qualifies|"
            r"early access.{0,180}(?:qualif|count|includ|eligib)|"
            r"(?:qualif|count|includ|eligib).{0,180}early access|"
            r"lan[cç]amento p[uú]blico de early access em 2026 conta",
            script,
            re.IGNORECASE | re.DOTALL,
        )
        if not indie_criteria or not early_access_criteria:
            raise ScriptValidationError(
                "Indie ranking must define studio independence at launch and state when an Early Access launch qualifies."
            )

    entries = _game_entries(script)
    if len(entries) < 3:
        raise ScriptValidationError("2026 ranking must identify at least three games in numbered sections.")
    source_urls = {result["link"] for result in (research_results or []) if result.get("link")}
    verified_by_name = {
        normalize_game_name(item.name): item for item in (game_evidence or [])
    }
    ranking_year = _ranking_year(topic)
    if game_evidence is not None and len(entries) != len(verified_by_name):
        raise ScriptValidationError("Script game entries do not match the verified game evidence set.")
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
        if source_urls and game_evidence is None and not any(url in source_urls for url in entry["urls"]):
            raise ScriptValidationError(
                f"Ranking entry {entry['number']} ({entry['title']}) cites no URL from the Serper research results."
            )
        if game_evidence is not None:
            evidence = verified_by_name.get(normalize_game_name(entry["title"]))
            if evidence is None:
                raise ScriptValidationError(f"Ranking entry {entry['number']} is not in the verified game evidence.")
            if entry["title"] != evidence.name:
                raise ScriptValidationError(
                    f"Game name mismatch for {evidence.name}: preserve the Steam name exactly."
                )
            if entry["dates"] != [evidence.release_date]:
                raise ScriptValidationError(
                    f"Release date mismatch for {evidence.name}: expected {evidence.release_date}."
                )
            if ranking_year is not None and evidence.release_date[:4] != ranking_year:
                raise ScriptValidationError(
                    f"Release year mismatch for {evidence.name}: expected a {ranking_year} release."
                )
            if entry["statuses"] != [evidence.release_status]:
                raise ScriptValidationError(
                    f"Release status mismatch or omission for {evidence.name}: expected {evidence.release_status}."
                )
            if not _date_evidence_matches(entry["date_evidence"], evidence.release_date):
                raise ScriptValidationError(f"Store date evidence mismatch or omission for {evidence.name}.")
            if entry["gameplay"] != evidence.gameplay_description:
                raise ScriptValidationError(f"Gameplay description mismatch or omission for {evidence.name}.")
            if evidence.source_url not in entry["urls"]:
                raise ScriptValidationError(f"Specific store page source is missing for {evidence.name}.")
            if evidence.indie_source_url and evidence.indie_source_url not in entry["urls"]:
                raise ScriptValidationError(f"Official indie eligibility source is missing for {evidence.name}.")


def validate_reviewed_script(
    original_script: str,
    revised_script: str,
    *,
    game_evidence: list[GameEvidence] | None = None,
) -> None:
    """Ensure Reviewer retained game names, release dates, source URLs, and research context."""
    validate_script_content(revised_script, game_evidence=game_evidence)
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
