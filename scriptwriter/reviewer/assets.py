"""Read and validate script and thumbnail assets for review."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scriptwriter.thumbnails.images import validate_png_aspect_ratio

SCRIPT_PATH = Path("outputs/script.md")
MANIFEST_PATH = Path("outputs/thumbnails/manifest.json")


def load_review_assets(
    *,
    script_path: Path = SCRIPT_PATH,
    manifest_path: Path = MANIFEST_PATH,
) -> tuple[str, list[dict[str, Any]]]:
    """Load a nonempty script and exactly three existing 16:9 PNG assets."""
    if not script_path.is_file():
        raise FileNotFoundError(f"Script not found: {script_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Thumbnail manifest not found: {manifest_path}")

    script = script_path.read_text(encoding="utf-8").strip()
    if not script:
        raise ValueError(f"Script is empty: {script_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Thumbnail manifest is not valid JSON: {manifest_path}") from error
    if not isinstance(manifest, list) or len(manifest) != 3:
        raise ValueError("Thumbnail manifest must contain exactly three image entries.")

    seen_paths: set[str] = set()
    for index, item in enumerate(manifest, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Thumbnail manifest entry {index} must be an object.")
        if any(not isinstance(item.get(field), str) or not item[field].strip() for field in (
            "path", "title", "inspiration", "prompt", "overlay_text"
        )):
            raise ValueError(f"Thumbnail manifest entry {index} is missing required metadata.")
        if item["path"] in seen_paths:
            raise ValueError("Thumbnail manifest contains duplicate image paths.")
        seen_paths.add(item["path"])
        image_path = Path(item["path"])
        if not image_path.is_file():
            raise FileNotFoundError(f"Thumbnail image not found: {image_path}")
        try:
            validate_png_aspect_ratio(image_path.read_bytes())
        except ValueError as error:
            raise ValueError(f"Invalid thumbnail image {image_path}: {error}") from error
    return script, manifest
