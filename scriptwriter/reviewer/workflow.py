"""End-to-end review orchestration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scriptwriter.language import detect_output_language
from scriptwriter.game_evidence import evidence_to_dict, load_game_evidence
from scriptwriter.reviewer.assets import MANIFEST_PATH, SCRIPT_PATH, load_review_assets
from scriptwriter.reviewer.crew import build_reviewer_crew
from scriptwriter.reviewer.document import build_final_markdown, parse_review
from scriptwriter.reviewer.vision import analyze_thumbnails, configured_vision_model, create_openai_client
from scriptwriter.validation import is_2026_games_topic, validate_script_content

FINAL_PATH = Path("outputs/final.md")
GAME_EVIDENCE_PATH = Path("outputs/game_evidence.json")


def review_package(
    *,
    script_path: Path = SCRIPT_PATH,
    manifest_path: Path = MANIFEST_PATH,
    output_path: Path = FINAL_PATH,
    vision_client: Any | None = None,
    reviewer_crew: Any | None = None,
    reviewer_model: str | None = None,
    language: str | None = None,
    game_evidence_path: Path | None = None,
) -> Path:
    """Examine all image assets, review the script, and write final.md."""
    script, manifest = load_review_assets(script_path=script_path, manifest_path=manifest_path)
    evidence_path = game_evidence_path or script_path.with_name("game_evidence.json")
    if game_evidence_path is None and not evidence_path.is_file():
        evidence_path = GAME_EVIDENCE_PATH
    game_evidence = load_game_evidence(evidence_path) if is_2026_games_topic(script=script) else None
    validate_script_content(script, game_evidence=game_evidence)
    language = language or detect_output_language(script)
    model = reviewer_model or configured_vision_model()
    client = vision_client if vision_client is not None else create_openai_client()
    visual_analysis = analyze_thumbnails(script, manifest, client=client, model=model, language=language)
    crew = reviewer_crew if reviewer_crew is not None else build_reviewer_crew(model=model)
    result = crew.kickoff(
        inputs={
            "script": script,
            "manifest": json.dumps(manifest, ensure_ascii=False, indent=2),
            "visual_analysis": visual_analysis,
            "language": language,
            "game_evidence": json.dumps(
                [evidence_to_dict(item) for item in game_evidence or []],
                ensure_ascii=False,
                indent=2,
            ),
        }
    )
    review = parse_review(result, manifest, script, game_evidence=game_evidence)
    final_markdown = build_final_markdown(review, manifest, output_path=output_path, language=language)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(final_markdown, encoding="utf-8")
    return output_path
