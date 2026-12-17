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
    """Build the Scriptwriter crew, allowing tool injection for offline tests."""
    if agent_class is None or task_class is None or crew_class is None or process is None:
        from crewai import Agent, Crew, Process, Task

        agent_class = agent_class or Agent
        task_class = task_class or Task
        crew_class = crew_class or Crew
        process = process or Process
    if search_tool is None:
        from crewai_tools import SerperDevTool

        search_tool = SerperDevTool()

    web_search = search_tool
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
        tools=[web_search],
        llm=os.getenv("MODEL", "openai/gpt-4o-mini"),
        verbose=True,
    )
    task = task_class(
        description=(
            "Research and write a complete YouTube script for this topic: {query}.\n\n"
            "OUTPUT LANGUAGE: {language}. Write every section in this language.\n\n"
            "RESEARCH DATE: {research_date}\n"
            "SERPER RESEARCH RESULTS: {research}\n\n"
            "VALIDATION FEEDBACK FROM A PRIOR DRAFT: {validation_feedback}\n"
            "If feedback is present, correct every listed problem in the new draft. "
            "Use only the supplied research results and retain their source URLs.\n\n"
            "SerperDevTool has already been called for this topic. Do not issue "
            "another search request; use the supplied search results as your "
            "evidence. Cite every "
            "important factual claim with an inline Markdown link and include a "
            "Sources section listing the consulted pages. Clearly label "
            "verifiable facts separately from editorial choices. For rankings, "
            "explain the selection criteria and frame the order as an editorial "
            "judgment.\n\n"
            "Special rule for a 2026 games ranking: establish and state the date "
            "as 'Research date: YYYY-MM-DD' (or 'Data da pesquisa: YYYY-MM-DD'); "
            "include at least three identified games already released by that date. "
            "Use this exact format for every entry: '### 1. Game title', followed "
            "by a separate line 'Release date: YYYY-MM-DD' and a Markdown source "
            "link from the supplied Serper results. Use the Portuguese label "
            "'Data de lançamento: YYYY-MM-DD' for Portuguese scripts. Do not "
            "substitute natural-language dates or level-two headings. Do not "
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
