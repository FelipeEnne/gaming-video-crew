"""CrewAI setup for the researched YouTube script."""

from __future__ import annotations

import os
from typing import Any


def build_crew(
    *,
    search_tool: Any | None = None,
    agent_class: Any | None = None,
    task_class: Any | None = None,
    crew_class: Any | None = None,
    process: Any | None = None,
) -> Any:
    """Build the Scriptwriter from the verified research passed to its task."""
    if agent_class is None or task_class is None or crew_class is None or process is None:
        from crewai import Agent, Crew, Process, Task

        agent_class = agent_class or Agent
        task_class = task_class or Task
        crew_class = crew_class or Crew
        process = process or Process
    if search_tool is None:
        from crewai_tools import SerperDevTool

        search_tool = SerperDevTool()

    scriptwriter = agent_class(
        role="Gaming YouTube Scriptwriter",
        goal=(
            "Research the requested gaming topic and write an engaging, accurate, "
            "fully sourced YouTube script in the language of the topic."
        ),
        backstory=(
            "You are an experienced gaming journalist and video scriptwriter. "
            "You separate checkable facts from editorial judgments and never "
            "present an opinion-based ranking as objective fact."
        ),
        tools=[],
        llm=os.getenv("MODEL", "openai/gpt-4o-mini"),
        verbose=True,
    )
    task = task_class(
        description=(
            "Research and write a complete YouTube script for this topic: {query}.\n\n"
            "OUTPUT LANGUAGE: {language}. Write every section in this language.\n\n"
            "RESEARCH DATE: {research_date}\n"
            "EDITORIAL CANDIDATES AND VERIFIED GAME-PAGE EVIDENCE: {research}\n\n"
            "VALIDATION FEEDBACK FROM A PRIOR DRAFT: {validation_feedback}\n"
            "If feedback is present, correct every listed problem in the new draft. "
            "Use only the supplied research results and retain their source URLs.\n\n"
            "Use editorial lists only to discover candidates. For each included "
            "game, treat the structured evidence from its specific Steam page as "
            "the only authority for its name, release date, release status, and "
            "gameplay description. Copy those four supplied values verbatim; do "
            "not paraphrase, translate, shorten, or normalize their wording. Do "
            "not use a listicle or a generic search page "
            "to support those facts. Cite every "
            "important factual claim with an inline Markdown link and include a "
            "Sources section listing the consulted pages. Clearly label "
            "verifiable facts separately from editorial choices. For rankings, "
            "explain the selection criteria and frame the order as an editorial "
            "judgment.\n\n"
            "Special rule for a 2026 games ranking: establish and state the date "
            "as 'Research date: YYYY-MM-DD' (or 'Data da pesquisa: YYYY-MM-DD'); "
            "When the topic is about indie games, include this precise eligibility "
            "definition in the script: 'Indie means the developer studio was "
            "independently owned at the time of the game's first public launch; "
            "games whose developer was controlled by a major publisher at that "
            "date are excluded.' Also state: 'A public Steam Early Access launch "
            "in 2026 qualifies; count Steam's Early Access release date as the "
            "launch date and label the game Early Access until Steam lists a full "
            "release.' Never call an Early Access release a full release. "
            "include every supplied verified game and no unsourced game. Use this "
            "exact format for every entry: '### 1. Game title', 'Release date: "
            "YYYY-MM-DD', 'Release status: Early Access' or 'Release status: "
            "Full release', 'Store date evidence: [exact supplied date text]', "
            "'Gameplay: [exact supplied gameplay description]', and a Markdown "
            "link to that game's specific Steam page. For Portuguese scripts, "
            "translate the labels but preserve the supplied values verbatim. Do "
            "not substitute natural-language dates or level-two headings. Do not "
            "include announced or unreleased games. Add explicit ranking criteria. "
            "Never output placeholders or a framework for someone else to complete.\n\n"
            "Write in the same language as the topic throughout. For Portuguese "
            "topics, use natural Brazilian Portuguese; for English topics, use "
            "natural English. Deliver a complete script "
            "with a compelling hook, introduction, clearly organized narrative "
            "sections, closing, and supporting-image suggestions throughout. "
            "Return polished Markdown ready to save as a script."
        ),
        expected_output=(
            "A complete YouTube script in the topic's language (Brazilian Portuguese "
            "for Portuguese topics, English for English topics), in Markdown, "
            "with hook, introduction, narrative sections, closing, supporting "
            "image suggestions, inline source links, and a Sources section. "
            "For 2026 game rankings, include the research date, cited release "
            "dates, released games only, and transparent editorial criteria."
        ),
        agent=scriptwriter,
    )
    return crew_class(agents=[scriptwriter], tasks=[task], process=process.sequential, verbose=True)


def build_candidate_crew(
    *,
    agent_class: Any | None = None,
    task_class: Any | None = None,
    crew_class: Any | None = None,
    process: Any | None = None,
) -> Any:
    """Create the editorial-list candidate extractor."""
    if agent_class is None or task_class is None or crew_class is None or process is None:
        from crewai import Agent, Crew, Process, Task

        agent_class = agent_class or Agent
        task_class = task_class or Task
        crew_class = crew_class or Crew
        process = process or Process
    candidate_agent = agent_class(
        role="Gaming Editorial Researcher",
        goal="Extract game candidates from editorial lists without asserting game facts.",
        backstory="You identify titles in gaming editorial roundups and keep their list source attached.",
        llm=os.getenv("MODEL", "openai/gpt-4o-mini"),
        verbose=True,
    )
    task = task_class(
        description=(
            "From the supplied editorial search results, return up to ten distinct "
            "indie game candidates for {query}. Return only JSON shaped as "
            '{"games":[{"name":"...","editorial_source_url":"https://..."}]}. '
            "Each editorial_source_url must be copied exactly from the supplied "
            "results. Lists are for candidate discovery only; do not infer release "
            "dates, release status, or gameplay descriptions.\n\n"
            "EDITORIAL SEARCH RESULTS:\n{editorial_research}"
        ),
        expected_output="JSON containing up to ten game names and their editorial list source URLs.",
        agent=candidate_agent,
    )
    return crew_class(agents=[candidate_agent], tasks=[task], process=process.sequential, verbose=True)
