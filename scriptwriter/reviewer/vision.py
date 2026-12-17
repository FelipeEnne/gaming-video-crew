"""Multimodal visual comparison using the OpenAI Responses API."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any


def create_openai_client() -> Any:
    from openai import OpenAI

    return OpenAI()


def analyze_thumbnails(
    script: str,
    manifest: list[dict[str, Any]],
    *,
    client: Any,
    model: str,
    language: str,
) -> str:
    """Send script, metadata, and all three PNGs together to a vision model."""
    content: list[dict[str, Any]] = [
        {
            "type": "input_text",
            "text": (
                "Review these three gaming-video thumbnails in context of the script and metadata. "
                "Compare each by relevance to the topic, clarity of its single focal point, and "
                "legibility at small size. Describe only visible image characteristics. Return "
                f"concise comparative observations in {language}. Metadata follows:\n"
                + json.dumps(manifest, ensure_ascii=False, indent=2)
                + "\n\nSCRIPT:\n"
                + script
            ),
        }
    ]
    for index, item in enumerate(manifest, start=1):
        image_path = Path(item["path"])
        encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
        content.append(
            {
                "type": "input_text",
                "text": f"Image {index}: {item['title']} ({item['path']})",
            }
        )
        content.append(
            {
                "type": "input_image",
                "image_url": f"data:image/png;base64,{encoded}",
                "detail": "high",
            }
        )
    response = client.responses.create(
        model=model,
        input=[{"role": "user", "content": content}],
    )
    analysis = getattr(response, "output_text", None)
    if not isinstance(analysis, str) or not analysis.strip():
        raise ValueError("Multimodal reviewer returned no visual analysis.")
    return analysis.strip()


def configured_vision_model() -> str:
    return os.getenv("REVIEWER_MODEL", "gpt-4o")
