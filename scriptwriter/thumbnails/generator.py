"""Generate thumbnail images and the manifest consumed by the Reviewer."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from scriptwriter.thumbnails.crew import build_thumbnail_crew
from scriptwriter.thumbnails.images import create_openai_client, generate_png
from scriptwriter.thumbnails.proposals import parse_proposals
from scriptwriter.validation import validate_script_content

SCRIPT_PATH = Path("outputs/script.md")
THUMBNAIL_DIR = Path("outputs/thumbnails")


def generate_thumbnails(
    *,
    script_path: Path = SCRIPT_PATH,
    output_dir: Path = THUMBNAIL_DIR,
    crew: Any | None = None,
    image_client: Any | None = None,
    image_model: str | None = None,
) -> list[Path]:
    """Read a script, create three images, and persist their review manifest."""
    if not script_path.is_file():
        raise FileNotFoundError(script_path)
    script = script_path.read_text(encoding="utf-8").strip()
    if not script:
        raise ValueError(f"Script is empty: {script_path}")
    validate_script_content(script)

    active_crew = crew if crew is not None else build_thumbnail_crew()
    proposals = parse_proposals(active_crew.kickoff(inputs={"script": script}))
    client = image_client if image_client is not None else create_openai_client()
    model = image_model or os.getenv("IMAGE_MODEL", "gpt-image-2.6-sunburst")

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_items: list[dict[str, str]] = []
    image_paths: list[Path] = []
    for index, proposal in enumerate(proposals, start=1):
        filename = f"thumbnail-{index:02d}.png"
        image_path = output_dir / filename
        image_path.write_bytes(generate_png(proposal["prompt"], client=client, model=model))
        image_paths.append(image_path)
        manifest_items.append(
            {
                "path": (output_dir / filename).as_posix(),
                "title": proposal["title"],
                "inspiration": proposal["inspiration"],
                "prompt": proposal["prompt"],
            }
        )

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest_items, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return image_paths
