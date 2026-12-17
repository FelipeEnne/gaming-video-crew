"""Command-line entry point for generating a gaming video script."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from datetime import date
from typing import Any, Callable

from scriptwriter.config import load_environment_file
from scriptwriter.crew import build_crew
from scriptwriter.language import detect_output_language
from scriptwriter.research import (
    SerperSearchError,
    create_serper_tool,
    search_with_serper,
    validate_useful_results,
)
from scriptwriter.reviewer.workflow import review_package
from scriptwriter.thumbnails.generator import generate_thumbnails
from scriptwriter.validation import ScriptValidationError, validate_script_content

OUTPUT_PATH = Path("outputs/script.md")


def serper_query_for_topic(topic: str) -> str:
    """Add targeted 2026 launch-date terms to yearly game-ranking searches."""
    if "2026" in topic and any(word in topic.casefold().split() for word in ("game", "games", "jogo", "jogos")):
        return f"{topic} released 2026 game release dates official sources"
    return topic


def result_to_markdown(result: Any) -> str:
    """Extract the CrewAI result text without adding Python object wrappers."""
    raw = getattr(result, "raw", None)
    return str(raw if raw is not None else result).strip() + "\n"


def run_script(
    topic: str,
    *,
    crew: Any | None = None,
    crew_factory: Callable[[], Any] | None = None,
    output_path: Path | None = None,
    research_provider: Callable[[str], Any] | None = None,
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
    active_crew = crew
    if active_crew is None:
        if crew_factory is not None:
            active_crew = crew_factory()
        else:
            active_crew = build_crew(search_tool=research_tool)
    research_json = json.dumps(
        {"query": topic, "research_date": research_date, "results": research_results},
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
        try:
            validate_script_content(
                markdown,
                topic=topic,
                research_results=research_results,
                research_date=research_date,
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
                "game: '### 1. Game title', then 'Release date: YYYY-MM-DD', "
                "then a Markdown source link copied from the supplied research. "
                "Include 'Research date: YYYY-MM-DD' and explicit ranking "
                f"criteria. Write entirely in {inputs['language']}. Do not return an outline, "
                "apology, or placeholders."
            )
    destination = output_path if output_path is not None else OUTPUT_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(markdown, encoding="utf-8")
    return destination


def main(
    argv: list[str] | None = None,
    *,
    crew_factory: Callable[[], Any] | None = None,
    thumbnail_runner: Callable[..., Any] | None = None,
    review_runner: Callable[..., Any] | None = None,
    research_provider: Callable[[str], Any] | None = None,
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
            paths = (thumbnail_runner or generate_thumbnails)(script_path=OUTPUT_PATH)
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
            output_path = (review_runner or review_package)(script_path=OUTPUT_PATH)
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
            )
            (thumbnail_runner or generate_thumbnails)(script_path=OUTPUT_PATH)
            output_path = (review_runner or review_package)(script_path=OUTPUT_PATH)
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
        )
    except (SerperSearchError, ScriptValidationError, ValueError) as error:
        print(f"Scriptwriter failed: {error}", file=sys.stderr)
        return 2
    print(f"Script saved to {output_path}")
    return 0
