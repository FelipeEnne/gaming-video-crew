"""CrewAI setup for proposals based on the existing script."""

from __future__ import annotations

import os
from typing import Any


def build_thumbnail_crew(
    *,
    agent_class: Any | None = None,
    task_class: Any | None = None,
    crew_class: Any | None = None,
    process: Any | None = None,
) -> Any:
    """Create the Thumbnail Designer crew with optional offline-test doubles."""
    if agent_class is None or task_class is None or crew_class is None or process is None:
        from crewai import Agent, Crew, Process, Task

        agent_class = agent_class or Agent
        task_class = task_class or Task
        crew_class = crew_class or Crew
        process = process or Process

    designer = agent_class(
        role="Gaming YouTube Thumbnail Designer",
        goal="Turn a video script into exactly three distinct, clickable thumbnail concepts.",
        backstory=(
            "You are a visual designer for gaming channels. You find strong moments in a script, "
            "build varied compositions, and make the main subject unmistakable at a glance."
        ),
        llm=os.getenv("MODEL", "openai/gpt-4o-mini"),
        verbose=True,
    )
    task = task_class(
        description=(
            "Read the complete video script below and return exactly three thumbnail proposals.\n\n"
            "OUTPUT LANGUAGE: {language}. Use this language for every title, visual prompt, and "
            "any words that should appear in an image. Never put Portuguese text in an English image.\n\n"
            "SCRIPT:\n{script}\n\n"
            "Return only a valid JSON array containing exactly three objects. Each object must have "
            "exactly these string fields: title, inspiration, prompt, overlay_text. All four fields must use "
            "the OUTPUT LANGUAGE. Do not infer the language from examples or prior outputs. "
            "The title must be short. Inspiration "
            "must quote or clearly identify the script passage or idea that inspired the image. "
            "Prompt must be a detailed visual prompt. overlay_text must contain the exact words "
            "to render in the image, or the localized word for none if the image should contain no text.\n\n"
            "Make the three compositions visibly different (for example, a dramatic close-up, a "
            "split composition, and a cinematic wide scene). Every prompt must identify one clear "
            "dominant focal point, describe foreground/background placement, and specify a 16:9 "
            "gaming YouTube thumbnail. Do not return commentary or Markdown fences."
        ),
        expected_output=(
            "Only a valid JSON array with exactly three objects. Every object has exactly the "
            "string fields title, inspiration, prompt, and overlay_text in OUTPUT LANGUAGE; titles are short; "
            "prompts describe distinct 16:9 compositions with a clear focal point."
        ),
        agent=designer,
    )
    return crew_class(agents=[designer], tasks=[task], process=process.sequential, verbose=True)
