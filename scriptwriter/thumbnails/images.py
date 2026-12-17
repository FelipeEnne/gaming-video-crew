"""OpenAI image generation and PNG aspect-ratio validation."""

from __future__ import annotations

import base64
import struct
from typing import Any

IMAGE_SIZE = "1536x864"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def create_openai_client() -> Any:
    """Create an OpenAI client using OPENAI_API_KEY from the environment."""
    from openai import OpenAI

    return OpenAI()


def generate_png(prompt: str, *, client: Any, model: str) -> bytes:
    """Generate one 16:9 PNG through the OpenAI Images API."""
    response = client.images.generate(
        model=model,
        prompt=prompt,
        size=IMAGE_SIZE,
        quality="high",
        output_format="png",
        n=1,
    )
    encoded = response.data[0].b64_json
    if not encoded:
        raise ValueError("OpenAI image generation returned no PNG data.")
    image_bytes = base64.b64decode(encoded, validate=True)
    validate_png_aspect_ratio(image_bytes)
    return image_bytes


def validate_png_aspect_ratio(image_bytes: bytes) -> tuple[int, int]:
    """Validate PNG signature and exact 16:9 dimensions from its IHDR header."""
    if len(image_bytes) < 24 or image_bytes[:8] != PNG_SIGNATURE or image_bytes[12:16] != b"IHDR":
        raise ValueError("OpenAI image generation returned invalid PNG data.")
    width, height = struct.unpack(">II", image_bytes[16:24])
    if width * 9 != height * 16:
        raise ValueError(f"Generated PNG must be 16:9; received {width}x{height}.")
    return width, height
