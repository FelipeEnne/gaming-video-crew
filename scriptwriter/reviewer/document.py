"""Review result parsing and final Markdown assembly."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from scriptwriter.validation import validate_reviewed_script
from scriptwriter.game_evidence import GameEvidence

REQUIRED_FIELDS = {"revised_script", "selected_image_path", "reason"}


def parse_review(
    result: Any,
    manifest: list[dict[str, Any]],
    original_script: str,
    *,
    game_evidence: list[GameEvidence] | None = None,
) -> dict[str, str]:
    """Validate Reviewer output, selected manifest path, and preserved source URLs."""
    raw = getattr(result, "raw", result)
    text = str(raw).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    try:
        review = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("Reviewer must return a valid JSON object.") from error
    if not isinstance(review, dict) or set(review) != REQUIRED_FIELDS:
        raise ValueError("Reviewer output must contain exactly revised_script, selected_image_path, and reason.")
    for field in REQUIRED_FIELDS:
        if not isinstance(review[field], str) or not review[field].strip():
            raise ValueError(f"Reviewer output field '{field}' must be a non-empty string.")

    valid_paths = {item["path"] for item in manifest}
    if review["selected_image_path"] not in valid_paths:
        raise ValueError(
            "Reviewer selected an image path that is not present in the thumbnail manifest: "
            f"{review['selected_image_path']}"
        )
    source_urls = set(re.findall(r"https?://[^\s)>]+", original_script))
    revised_urls = set(re.findall(r"https?://[^\s)>]+", review["revised_script"]))
    if not source_urls.issubset(revised_urls):
        raise ValueError("Reviewer removed one or more source URLs from the original script.")
    validate_reviewed_script(original_script, review["revised_script"], game_evidence=game_evidence)
    return {field: review[field].strip() for field in REQUIRED_FIELDS}


def build_final_markdown(
    review: dict[str, str],
    manifest: list[dict[str, Any]],
    *,
    output_path: Path,
    language: str,
) -> str:
    """Combine the reviewed script, relative thumbnail links, and one selection."""
    image_sections: list[str] = []
    selected_option = ""
    is_portuguese = language == "Brazilian Portuguese"
    for index, item in enumerate(manifest, start=1):
        image_path = Path(item["path"])
        if not image_path.is_absolute():
            image_path = image_path.resolve()
        relative_image = Path(os.path.relpath(image_path, start=output_path.parent.resolve())).as_posix()
        option_label = "Opção" if is_portuguese else "Option"
        image_sections.extend([f"### {option_label} {index} — {item['title']}", "", f"![{item['title']}]({relative_image})", ""])
        if item["path"] == review["selected_image_path"]:
            selected_option = f"{option_label} {index} — {item['title']}"

    if not selected_option:
        raise ValueError("Selected thumbnail does not map to a manifest option.")
    title = "# Roteiro revisado para YouTube" if is_portuguese else "# Reviewed YouTube Script"
    options_heading = "## Opções de thumbnail" if is_portuguese else "## Thumbnail options"
    selected_heading = "## Thumbnail escolhida" if is_portuguese else "## Selected thumbnail"
    reason_label = "**Motivo:**" if is_portuguese else "**Reason:**"
    return (
        title
        + "\n\n"
        + review["revised_script"].strip()
        + "\n\n"
        + options_heading
        + "\n\n"
        + "\n".join(image_sections).rstrip()
        + "\n\n"
        + selected_heading
        + "\n\n"
        + f"**{selected_option}**\n\n"
        + reason_label
        + " "
        + review["reason"].strip()
        + "\n"
    )
