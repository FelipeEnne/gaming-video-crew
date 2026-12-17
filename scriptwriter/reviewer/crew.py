"""CrewAI Reviewer agent setup."""

from __future__ import annotations

import os
from typing import Any


def build_reviewer_crew(
    *,
    model: str | None = None,
    agent_class: Any | None = None,
    task_class: Any | None = None,
    crew_class: Any | None = None,
    process: Any | None = None,
) -> Any:
    """Create the Reviewer crew with optional test doubles."""
    if agent_class is None or task_class is None or crew_class is None or process is None:
        from crewai import Agent, Crew, Process, Task

        agent_class = agent_class or Agent
        task_class = task_class or Task
        crew_class = crew_class or Crew
        process = process or Process

    reviewer_model = model or os.getenv("REVIEWER_MODEL", "gpt-4o")
    llm = reviewer_model if "/" in reviewer_model else f"openai/{reviewer_model}"
    reviewer = agent_class(
        role="Gaming YouTube Script Reviewer",
        goal=(
            "Polish the script in its source language without losing verified facts or citations, "
            "and select the strongest matching thumbnail based on visual evidence."
        ),
        backstory=(
            "You are a careful gaming video editor. You preserve cited facts and source links, "
            "make only clarity and flow edits, and justify visual choices with observable details."
        ),
        llm=llm,
        verbose=True,
    )
    task = task_class(
        description=(
            "Review this gaming video package. Return only a valid JSON object with exactly these "
            "string fields: revised_script, selected_image_path, reason.\n\n"
            "Use {language} throughout all human-readable text, including the revised script, "
            "thumbnail captions, headings, and reason. Keep JSON field names unchanged.\n\n"
            "SCRIPT:\n{script}\n\nTHUMBNAIL METADATA:\n{manifest}\n\n"
            "VERIFIED PER-GAME STORE FACTS:\n{game_evidence}\n\n"
            "MULTIMODAL VISUAL COMPARISON OF ALL THREE PNGS:\n{visual_analysis}\n\n"
            "Revise the script in its topic language for clarity, pacing, and spoken delivery. "
            "Preserve every verified game name, release date, release status, exact store date "
            "evidence, gameplay description, ranking order, and specific page URL exactly. "
            "The verified per-game store facts are authoritative. Preserve every source URL. "
            "Do not add unsupported facts. Keep the hook, introduction, narrative "
            "sections, closing, and image suggestions. Compare all three thumbnails for relation "
            "to the topic, a clear focal point, and legibility when small. Choose exactly one "
            "selected_image_path value copied exactly from the manifest. In the topic language, "
            "justify the choice using specific visible characteristics reported in the visual "
            "comparison (such as subject placement, contrast, silhouette, or clutter)."
        ),
        expected_output=(
            "One JSON object with revised_script, selected_image_path, and reason. The selected "
            "path matches exactly one manifest entry; reason cites visible image characteristics; "
            "all human-readable output matches the source language and retains sources and claims."
        ),
        agent=reviewer,
    )
    return crew_class(agents=[reviewer], tasks=[task], process=process.sequential, verbose=True)
