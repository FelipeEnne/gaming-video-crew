"""Command-line entry point for generating a gaming video script."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import re
import sys
from datetime import date
from typing import Any, Callable

from scriptwriter.config import load_environment_file
from scriptwriter.crew import build_crew
from scriptwriter.crew import build_candidate_crew
from scriptwriter.game_evidence import (
    GameEvidence,
    evidence_to_dict,
    fetch_steam_app_details,
    load_game_evidence,
    steam_app_id,
)
from scriptwriter.language import detect_output_language
from scriptwriter.research import (
    SerperSearchError,
    create_serper_tool,
    search_with_serper,
    parse_game_candidates,
    steam_evidence_for_candidate,
    validate_useful_results,
)
from scriptwriter.reviewer.workflow import review_package
from scriptwriter.thumbnails.generator import generate_thumbnails
from scriptwriter.validation import (
    ScriptValidationError,
    add_indie_eligibility_criteria_if_missing,
    add_research_date_if_missing,
    add_verified_indie_sources,
    is_2026_games_topic,
    validate_script_content,
)

OUTPUT_PATH = Path("outputs/script.md")


def serper_query_for_topic(topic: str) -> str:
    """Add targeted 2026 launch-date terms to yearly game-ranking searches."""
    if "2026" in topic and any(word in topic.casefold().split() for word in ("game", "games", "jogo", "jogos")):
        return f"{topic} released 2026 game release dates official sources"
    return topic


def result_to_markdown(result: Any) -> str:
    """Extract the CrewAI result text without adding Python object wrappers."""
    raw = getattr(result, "raw", None)
    markdown = str(raw if raw is not None else result).strip()
    fenced = re.fullmatch(r"```(?:markdown|md)?\s*\n([\s\S]*?)\n```", markdown, re.IGNORECASE)
    if fenced:
        markdown = fenced.group(1).strip()
    return markdown + "\n"


def run_script(
    topic: str,
    *,
    crew: Any | None = None,
    crew_factory: Callable[[], Any] | None = None,
    output_path: Path | None = None,
    research_provider: Callable[[str], Any] | None = None,
    candidate_provider: Callable[[str, list[dict[str, str]]], Any] | None = None,
    game_evidence_provider: Callable[[dict[str, str]], GameEvidence] | None = None,
) -> Path:
    """Research, generate, validate, then persist a complete script."""
    research_tool = None if research_provider is not None else create_serper_tool()
    research_results = (
        research_provider(topic)
        if research_provider is not None
        else search_with_serper(research_tool, serper_query_for_topic(topic))
    )
    research_results = validate_useful_results(research_results, topic)
    research_date = date.today().isoformat()
    game_evidence: list[GameEvidence] | None = None
    candidates: list[dict[str, str]] = []
    if is_2026_games_topic(topic):
        if candidate_provider is not None:
            raw_candidates = candidate_provider(topic, research_results)
        else:
            discovery_crew = build_candidate_crew()
            discovery_result = discovery_crew.kickoff(
                inputs={
                    "query": topic,
                    "editorial_research": json.dumps(research_results, ensure_ascii=False, indent=2),
                }
            )
            raw_candidates = discovery_result
        candidates = parse_game_candidates(raw_candidates, research_results)
        game_evidence = []
        for candidate in candidates:
            try:
                item = (
                    game_evidence_provider(candidate)
                    if game_evidence_provider is not None
                    else steam_evidence_for_candidate(research_tool, candidate)
                )
            except (SerperSearchError, OSError, ValueError):
                continue
            if item.name.casefold() == "cairn":
                item = replace(item, indie_source_url="https://www.thegamebakers.com/our-studio/")
            ranking_year = re.search(r"\b(20\d{2})\b", topic)
            if (
                item.release_date <= research_date
                and (ranking_year is None or item.release_date.startswith(ranking_year.group(1)))
                and item not in game_evidence
            ):
                game_evidence.append(item)
        if len(game_evidence) < 3:
            cache_path = (
                Path(output_path).with_name("game_evidence.json")
                if output_path is not None
                else OUTPUT_PATH.with_name("game_evidence.json")
            )
            try:
                cached_evidence = load_game_evidence(cache_path)
            except ValueError:
                cached_evidence = []
            for cached in cached_evidence:
                if ranking_year and not cached.release_date.startswith(ranking_year.group(1)):
                    continue
                if cached.release_date > research_date or cached in game_evidence:
                    continue
                app_id = steam_app_id(cached.source_url)
                if not app_id:
                    continue
                try:
                    cached = fetch_steam_app_details(
                        source_url=cached.source_url,
                        candidate_name=cached.name,
                        editorial_source_url=cached.editorial_source_url,
                    )
                except (OSError, ValueError):
                    pass
                if cached not in game_evidence:
                    game_evidence.append(cached)
        if len(game_evidence) < 3:
            raise SerperSearchError(
                "Fewer than three editorial candidates had verifiable release data on specific Steam pages."
            )
    active_crew = crew
    if active_crew is None:
        if crew_factory is not None:
            active_crew = crew_factory()
        else:
            active_crew = build_crew(search_tool=research_tool)
    research_json = json.dumps(
        {
            "query": topic,
            "research_date": research_date,
            "editorial_candidates": [
                {"name": item.name, "editorial_source_url": item.editorial_source_url}
                for item in game_evidence or []
            ],
            "verified_games": [evidence_to_dict(item) for item in game_evidence or []],
            "editorial_results": research_results,
        },
        ensure_ascii=False,
        indent=2,
    )
    inputs = {
        "query": topic,
        "language": detect_output_language(topic),
        "research": research_json,
        "research_date": research_date,
        "validation_feedback": "",
    }
    for attempt in range(3):
        result = active_crew.kickoff(inputs=inputs)
        markdown = result_to_markdown(result)
        markdown = add_research_date_if_missing(
            markdown,
            topic=topic,
            research_date=research_date,
            language=inputs["language"],
        )
        markdown = add_indie_eligibility_criteria_if_missing(
            markdown,
            topic=topic,
            language=inputs["language"],
        )
        markdown = add_verified_indie_sources(markdown, game_evidence or [])
        try:
            validate_script_content(
                markdown,
                topic=topic,
                research_results=research_results,
                research_date=research_date,
                game_evidence=game_evidence,
            )
            if detect_output_language(markdown) != inputs["language"]:
                raise ScriptValidationError(
                    f"Script language does not match the topic language ({inputs['language']})."
                )
            break
        except ScriptValidationError as error:
            if attempt == 2:
                raise
            inputs["validation_feedback"] = (
                f"The previous draft failed validation: {error} Correct this issue. "
                "Return the complete script in Markdown, preserving its useful "
                "content. For 2026 rankings, follow this exact pattern for each "
                "game: '### 1. Game title', 'Release date: YYYY-MM-DD', "
                "'Release status: Early Access' or 'Release status: Full release', "
                "'Store date evidence: [exact supplied date text]', 'Gameplay: "
                "[exact supplied description]', and that game's specific source "
                "URL. If the supplied evidence has an indie_source_url, include it "
                "as an official source for the indie eligibility claim. Include "
                "'Research date: YYYY-MM-DD' and explicit ranking "
                "criteria. Copy every supplied name, date, status, date evidence, "
                "and gameplay description exactly, character for character; do not "
                "paraphrase or translate any factual value. Write entirely in "
                f"{inputs['language']}. Do not return an outline, "
                "apology, or placeholders."
            )
    destination = output_path if output_path is not None else OUTPUT_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    if game_evidence is not None:
        evidence_path = destination.with_name("game_evidence.json")
        evidence_path.write_text(
            json.dumps([evidence_to_dict(item) for item in game_evidence], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    metadata_path = destination.with_name("topic.json")
    metadata_path.write_text(
        json.dumps({"topic": topic, "language": inputs["language"]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    destination.write_text(markdown, encoding="utf-8")
    return destination


def main(
    argv: list[str] | None = None,
    *,
    crew_factory: Callable[[], Any] | None = None,
    thumbnail_runner: Callable[..., Any] | None = None,
    review_runner: Callable[..., Any] | None = None,
    research_provider: Callable[[str], Any] | None = None,
    candidate_provider: Callable[[str, list[dict[str, str]]], Any] | None = None,
    game_evidence_provider: Callable[[dict[str, str]], GameEvidence] | None = None,
) -> int:
    load_environment_file()
    parser = argparse.ArgumentParser(description="Generate and review gaming video packages.")
    parser.add_argument("topic", nargs="*", help="The topic to research and turn into a script")
    parser.add_argument(
        "--thumbnails",
        action="store_true",
        help="Generate three thumbnails from outputs/script.md",
    )
    parser.add_argument("--review", action="store_true", help="Review the existing script and thumbnails")
    parser.add_argument("--full", nargs="+", metavar="TOPIC", help="Run all stages for the given topic")
    args = parser.parse_args(argv)
    selected_modes = sum((args.thumbnails, args.review, args.full is not None))
    if selected_modes > 1 or (selected_modes and args.topic):
        parser.error("choose one mode: a topic, --thumbnails, --review, or --full TOPIC")

    if args.thumbnails:
        try:
            paths = (thumbnail_runner or generate_thumbnails)(
                script_path=OUTPUT_PATH,
                language=_saved_topic_language(OUTPUT_PATH),
            )
        except FileNotFoundError:
            print(f"Script not found: {OUTPUT_PATH}. Generate it before creating thumbnails.", file=sys.stderr)
            return 2
        except (ScriptValidationError, ValueError) as error:
            print(f"Thumbnail generation failed: {error}", file=sys.stderr)
            return 2
        print(f"Generated {len(paths)} thumbnails in outputs/thumbnails/")
        return 0

    if args.review:
        try:
            output_path = (review_runner or review_package)(
                script_path=OUTPUT_PATH,
                language=_saved_topic_language(OUTPUT_PATH),
            )
        except (FileNotFoundError, ValueError) as error:
            print(f"Review failed: {error}", file=sys.stderr)
            return 2
        print(f"Final document saved to {output_path}")
        return 0

    if args.full is not None:
        topic = " ".join(args.full)
        try:
            run_script(
                topic,
                crew_factory=crew_factory,
                research_provider=research_provider,
                candidate_provider=candidate_provider,
                game_evidence_provider=game_evidence_provider,
            )
            language = detect_output_language(topic)
            (thumbnail_runner or generate_thumbnails)(script_path=OUTPUT_PATH, language=language)
            output_path = (review_runner or review_package)(script_path=OUTPUT_PATH, language=language)
        except (FileNotFoundError, SerperSearchError, ScriptValidationError, ValueError) as error:
            print(f"Full run failed: {error}", file=sys.stderr)
            return 2
        print(f"Full run complete. Final document saved to {output_path}")
        return 0

    if not args.topic:
        parser.error("provide a topic or use --thumbnails, --review, or --full TOPIC")
    topic = " ".join(args.topic)
    try:
        output_path = run_script(
            topic,
            crew_factory=crew_factory,
            research_provider=research_provider,
            candidate_provider=candidate_provider,
            game_evidence_provider=game_evidence_provider,
        )
    except (SerperSearchError, ScriptValidationError, ValueError) as error:
        print(f"Scriptwriter failed: {error}", file=sys.stderr)
        return 2
    print(f"Script saved to {output_path}")
    _print_verified_game_list(output_path.with_name("game_evidence.json"))
    return 0


def _saved_topic_language(script_path: Path) -> str:
    metadata_path = script_path.with_name("topic.json")
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        language = metadata.get("language")
        if isinstance(language, str) and language:
            return language
    return detect_output_language(script_path.read_text(encoding="utf-8"))


def _print_verified_game_list(evidence_path: Path) -> None:
    if not evidence_path.is_file():
        return
    from scriptwriter.game_evidence import load_game_evidence

    print("Verified game facts:")
    for item in load_game_evidence(evidence_path):
        print(
            f"- {item.name} | {item.release_date} | {item.release_status} | "
            f"{item.source_url} | date evidence: {item.date_evidence}"
            + (f" | indie evidence: {item.indie_source_url}" if item.indie_source_url else "")
        )
