"""Small language heuristic for English and Brazilian Portuguese outputs."""

from __future__ import annotations

import re

PORTUGUESE_MARKERS = {
    "a", "ao", "as", "com", "como", "da", "das", "de", "do", "dos", "e", "em",
    "esta", "este", "mais", "melhores", "na", "nas", "no", "nos", "o", "os", "para",
    "por", "que", "se", "sobre", "um", "uma", "você", "jogos", "lançado", "pesquisa",
}
ENGLISH_MARKERS = {
    "a", "about", "and", "best", "by", "for", "from", "games", "how", "in", "is", "of",
    "on", "or", "the", "this", "to", "with", "released", "research", "sources", "what",
}


def detect_output_language(text: str) -> str:
    """Choose Brazilian Portuguese or English from a topic or script's wording."""
    words = re.findall(r"[\wÀ-ÿ]+", text.casefold())
    portuguese_score = sum(word in PORTUGUESE_MARKERS for word in words)
    english_score = sum(word in ENGLISH_MARKERS for word in words)
    return "Brazilian Portuguese" if portuguese_score > english_score else "English"
