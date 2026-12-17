import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scriptwriter import cli
from scriptwriter.cli import result_to_markdown, run_script
from scriptwriter.crew import build_crew
from scriptwriter.research import SerperSearchError
from scriptwriter.game_evidence import GameEvidence
from scriptwriter.validation import (
    add_indie_eligibility_criteria_if_missing,
    add_research_date_if_missing,
    validate_script_content,
    ScriptValidationError,
)


TOPIC = "Melhores jogos de 2026"
EXAMPLE_TOPIC = "Best Games of 2026"
RESEARCH_DATE = date.today().isoformat()
FAKE_RESULTS = [
    {"title": "Game One release", "link": "https://example.com/game-one", "snippet": "Game One released on 2026-01-10."},
    {"title": "Game Two release", "link": "https://example.com/game-two", "snippet": "Game Two released on 2026-02-10."},
    {"title": "Game Three release", "link": "https://example.com/game-three", "snippet": "Game Three released on 2026-03-10."},
]
FAKE_CANDIDATES = [
    {"name": "Game One", "editorial_source_url": FAKE_RESULTS[0]["link"]},
    {"name": "Game Two", "editorial_source_url": FAKE_RESULTS[1]["link"]},
    {"name": "Game Three", "editorial_source_url": FAKE_RESULTS[2]["link"]},
]
FAKE_EVIDENCE = [
    GameEvidence("Game One", "2026-01-10", "Full release", "A tactical adventure.", "https://store.steampowered.com/app/1001/", "Jan 10, 2026", FAKE_RESULTS[0]["link"]),
    GameEvidence("Game Two", "2026-02-10", "Early Access", "A surprising world builder.", "https://store.steampowered.com/app/1002/", "Feb 10, 2026", FAKE_RESULTS[1]["link"]),
    GameEvidence("Game Three", "2026-03-10", "Full release", "An inventive exploration game.", "https://store.steampowered.com/app/1003/", "Mar 10, 2026", FAKE_RESULTS[2]["link"]),
]
FAKE_CANDIDATE_PROVIDER = lambda topic, results: {"games": FAKE_CANDIDATES}


def fake_game_evidence_provider(candidate):
    return next(item for item in FAKE_EVIDENCE if item.name == candidate["name"])
SIMULATED_ENGLISH_SCRIPT = f"""# Best Games of 2026

Research date: {RESEARCH_DATE}

## Hook
Which game defined the year?

## Ranking criteria
We ranked games by originality, critical response, and player reception.

### 1. Game One
Release date: 2026-01-10
Release status: Full release
Store date evidence: Jan 10, 2026
Gameplay: A tactical adventure.
Source: [Steam store page](https://store.steampowered.com/app/1001/)

### 2. Game Two
Release date: 2026-02-10
Release status: Early Access
Store date evidence: Feb 10, 2026
Gameplay: A surprising world builder.
Source: [Steam store page](https://store.steampowered.com/app/1002/)

### 3. Game Three
Release date: 2026-03-10
Release status: Full release
Store date evidence: Mar 10, 2026
Gameplay: An inventive exploration game.
Source: [Steam store page](https://store.steampowered.com/app/1003/)

## Sources
- [Game One](https://example.com/game-one)
- [Game Two](https://example.com/game-two)
- [Game Three](https://example.com/game-three)
"""
SIMULATED_RESEARCH = (
    "Pesquisa simulada em 16/12/2026. Jogo Exemplo lançado em 10/03/2026. "
    "Fonte: [Página oficial](https://example.com/release)."
)
SIMULATED_SCRIPT = f"""# Melhores jogos de 2026

Data da pesquisa: {RESEARCH_DATE}

## Gancho
Qual jogo marcou seu ano?

## Critérios do ranking
Consideramos criatividade, recepção da crítica e avaliação dos jogadores.

### 1. Game One
Data de lançamento: 2026-01-10
Status de lançamento: Full release
Evidência da data na loja: Jan 10, 2026
Descrição do gameplay: A tactical adventure.
Fonte: [Steam](https://store.steampowered.com/app/1001/)

### 2. Game Two
Data de lançamento: 2026-02-10
Status de lançamento: Early Access
Evidência da data na loja: Feb 10, 2026
Descrição do gameplay: A surprising world builder.
Fonte: [Steam](https://store.steampowered.com/app/1002/)

### 3. Game Three
Data de lançamento: 2026-03-10
Status de lançamento: Full release
Evidência da data na loja: Mar 10, 2026
Descrição do gameplay: An inventive exploration game.
Fonte: [Steam](https://store.steampowered.com/app/1003/)

## Fontes
- [Jogo Um](https://example.com/game-one)
- [Jogo Dois](https://example.com/game-two)
- [Jogo Três](https://example.com/game-three)
"""


class FakeSearchTool:
    name = "simulated_web_search"

    def run(self, query: str) -> str:
        self.query = query
        return SIMULATED_RESEARCH


class FakeAgent:
    def __init__(self, **kwargs):
        self.tools = kwargs["tools"]


class FakeTask:
    def __init__(self, **kwargs):
        self.description = kwargs["description"]
        self.agent = kwargs["agent"]


class FakeCrew:
    def __init__(self, *, agents, tasks, **kwargs):
        self.agent = agents[0]
        self.task = tasks[0]
        self.inputs = None

    def kickoff(self, *, inputs):
        self.inputs = inputs
        self.research = inputs["research"]
        return type("FakeResult", (), {"raw": SIMULATED_SCRIPT})()


class FakeProcess:
    sequential = "sequential"


class ScriptwriterTests(unittest.TestCase):
    def test_theme_reaches_crew_and_simulated_research_and_script_are_saved(self):
        search_tool = FakeSearchTool()
        crew = build_crew(
            search_tool=search_tool,
            agent_class=FakeAgent,
            task_class=FakeTask,
            crew_class=FakeCrew,
            process=FakeProcess,
        )
        self.assertIn("no unsourced game", crew.task.description)
        self.assertIn("Release date: YYYY-MM-DD", crew.task.description)
        self.assertIn("specific Steam page", crew.task.description)
        self.assertIn("explicit ranking criteria", crew.task.description)
        self.assertIn("VALIDATION FEEDBACK FROM A PRIOR DRAFT", crew.task.description)
        self.assertIn("OUTPUT LANGUAGE: {language}", crew.task.description)
        self.assertIn("Brazilian Portuguese", crew.task.description)
        # Use the simulated crew to exercise input forwarding, tool access, and file output.
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "outputs" / "script.md"
            saved_path = run_script(
                TOPIC,
                crew=crew,
                output_path=output,
                research_provider=lambda query: FAKE_RESULTS,
                candidate_provider=FAKE_CANDIDATE_PROVIDER,
                game_evidence_provider=fake_game_evidence_provider,
            )

            self.assertEqual(crew.inputs["query"], TOPIC)
            self.assertEqual(crew.inputs["research_date"], RESEARCH_DATE)
            self.assertIn("Game One", crew.inputs["research"])
            self.assertIn("2026-03-10", crew.research)
            self.assertEqual(saved_path.read_text(encoding="utf-8"), SIMULATED_SCRIPT)

    def test_cli_uses_the_english_example_topic(self):
        class RecordingCrew:
            def kickoff(self, *, inputs):
                self.inputs = inputs
                return SIMULATED_ENGLISH_SCRIPT

        crew = RecordingCrew()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "script.md"
            with patch.object(cli, "OUTPUT_PATH", output):
                exit_code = cli.main(
                    EXAMPLE_TOPIC.split(),
                    crew_factory=lambda: crew,
                    research_provider=lambda query: FAKE_RESULTS,
                    candidate_provider=FAKE_CANDIDATE_PROVIDER,
                    game_evidence_provider=fake_game_evidence_provider,
                )
            self.assertEqual(exit_code, 0)
            self.assertEqual(crew.inputs["query"], EXAMPLE_TOPIC)
            self.assertEqual(output.read_text(encoding="utf-8"), SIMULATED_ENGLISH_SCRIPT)
            self.assertIn("natural English", build_crew(
                search_tool=FakeSearchTool(),
                agent_class=FakeAgent,
                task_class=FakeTask,
                crew_class=FakeCrew,
                process=FakeProcess,
            ).task.description)

    def test_missing_research_stops_before_calling_the_model(self):
        class UnusedCrew:
            def kickoff(self, **kwargs):
                raise AssertionError("The model must not run without research results.")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "script.md"
            with self.assertRaisesRegex(SerperSearchError, "no useful organic results"):
                run_script(
                    TOPIC,
                    crew=UnusedCrew(),
                    output_path=output,
                    research_provider=lambda query: [],
                )
            self.assertFalse(output.exists())

    def test_invalid_draft_is_retried_with_validation_feedback(self):
        class CorrectingCrew:
            def __init__(self):
                self.calls = []

            def kickoff(self, *, inputs):
                self.calls.append(dict(inputs))
                if len(self.calls) == 1:
                    return "I am unable to access the internet. [Insert game title]"
                return SIMULATED_ENGLISH_SCRIPT

        crew = CorrectingCrew()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "script.md"
            run_script(
                EXAMPLE_TOPIC,
                crew=crew,
                output_path=output,
                research_provider=lambda query: FAKE_RESULTS,
                candidate_provider=FAKE_CANDIDATE_PROVIDER,
                game_evidence_provider=fake_game_evidence_provider,
            )

        self.assertEqual(len(crew.calls), 2)
        self.assertEqual(crew.calls[0]["validation_feedback"], "")
        self.assertIn("unresolved placeholders", crew.calls[1]["validation_feedback"])

    def test_wrong_language_is_retried_in_the_topic_language(self):
        portuguese_draft = "# Melhores jogos\n\n## Gancho\nQual jogo mudou tudo?\n\n[Fontes](https://example.com/source)"
        english_draft = "# Best Games\n\n## Hook\nWhich game changed everything?\n\n[Sources](https://example.com/game-one)"
        class CorrectingCrew:
            def __init__(self):
                self.calls = []

            def kickoff(self, *, inputs):
                self.calls.append(dict(inputs))
                return portuguese_draft if len(self.calls) == 1 else english_draft

        crew = CorrectingCrew()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "script.md"
            run_script(
                "Best Games",
                crew=crew,
                output_path=output,
                research_provider=lambda query: FAKE_RESULTS,
            )

        self.assertEqual(len(crew.calls), 2)
        self.assertEqual(crew.calls[0]["language"], "English")
        self.assertIn("does not match the topic language", crew.calls[1]["validation_feedback"])

    def test_known_research_date_is_added_when_writer_omits_it(self):
        script = add_research_date_if_missing(
            "# Best Indie Games of 2026\n\n## Ranking criteria",
            topic=EXAMPLE_TOPIC,
            research_date=RESEARCH_DATE,
            language="English",
        )
        self.assertIn(f"Research date: {RESEARCH_DATE}", script)

    def test_indie_eligibility_rules_are_inserted_after_complete_date_line(self):
        script = add_indie_eligibility_criteria_if_missing(
            f"# Best Indie Games of 2026\n\n**Research date: {RESEARCH_DATE}**\n\n## Hook\nHello.",
            topic="Best Indie Games of 2026",
            language="English",
        )
        self.assertIn("**Research date: " + RESEARCH_DATE + "**\n\n## Eligibility Criteria", script)
        self.assertIn("independently owned at the time", script)
        self.assertIn("Early Access launch in 2026 qualifies", script)

    def test_result_to_markdown_removes_outer_markdown_fence(self):
        self.assertEqual(result_to_markdown("```markdown\n# Script\n```").strip(), "# Script")

    def test_mewgenics_steam_date_mismatch_blocks_script(self):
        source = "https://store.steampowered.com/app/686060/Mewgenics/"
        evidence = GameEvidence(
            "Mewgenics", "2026-02-10", "Full release", "Build and command a cat army.",
            source, "Feb 10, 2026", "https://example.com/editorial-list",
        )
        more_evidence = [
            evidence,
            GameEvidence("Game Two", "2026-02-10", "Full release", "Build and command a cat army.", "https://store.steampowered.com/app/1002/", "Feb 10, 2026", "https://example.com/editorial-list"),
            GameEvidence("Game Three", "2026-02-10", "Full release", "Build and command a cat army.", "https://store.steampowered.com/app/1003/", "Feb 10, 2026", "https://example.com/editorial-list"),
        ]
        script = f"""# Best Indie Games of 2026

Research date: {RESEARCH_DATE}

## Ranking criteria
We rank by design, gameplay, and reception.

### 1. Mewgenics
Release date: 2026-04-20
Release status: Full release
Store date evidence: Feb 10, 2026
Gameplay: Build and command a cat army.
Source: [Steam](https://store.steampowered.com/app/686060/Mewgenics/)

### 2. Game Two
Release date: 2026-02-10
Release status: Full release
Store date evidence: Feb 10, 2026
Gameplay: Build and command a cat army.
Source: [Steam](https://store.steampowered.com/app/686060/Mewgenics/)

### 3. Game Three
Release date: 2026-02-10
Release status: Full release
Store date evidence: Feb 10, 2026
Gameplay: Build and command a cat army.
Source: [Steam](https://store.steampowered.com/app/686060/Mewgenics/)
"""
        with self.assertRaisesRegex(ScriptValidationError, "Release date mismatch for Mewgenics"):
            validate_script_content(script, topic=EXAMPLE_TOPIC, game_evidence=more_evidence)

    def test_editorial_list_url_cannot_substitute_for_a_game_page(self):
        script = SIMULATED_ENGLISH_SCRIPT.replace(
            "https://store.steampowered.com/app/1001/", "https://example.com/editorial-list", 1
        )
        with self.assertRaisesRegex(ScriptValidationError, "Specific store page source is missing for Game One"):
            validate_script_content(script, topic=EXAMPLE_TOPIC, game_evidence=FAKE_EVIDENCE)

    def test_date_evidence_accepts_an_equivalent_written_calendar_format(self):
        script = SIMULATED_ENGLISH_SCRIPT.replace("Jan 10, 2026", "January 10, 2026")
        validate_script_content(script, topic=EXAMPLE_TOPIC, game_evidence=FAKE_EVIDENCE)

    def test_game_name_casing_mismatch_blocks_script(self):
        script = SIMULATED_ENGLISH_SCRIPT.replace("### 1. Game One", "### 1. game one")
        with self.assertRaisesRegex(ScriptValidationError, "preserve the Steam name exactly"):
            validate_script_content(script, topic=EXAMPLE_TOPIC, game_evidence=FAKE_EVIDENCE)

    def test_2026_ranking_excludes_a_game_released_in_another_year(self):
        older_game = GameEvidence(
            "Game One", "2022-12-13", "Full release", "A tactical adventure.",
            FAKE_EVIDENCE[0].source_url, "Dec 13, 2022", FAKE_EVIDENCE[0].editorial_source_url,
        )
        script = SIMULATED_ENGLISH_SCRIPT.replace("2026-01-10", "2022-12-13").replace(
            "Jan 10, 2026", "Dec 13, 2022"
        )
        with self.assertRaisesRegex(ScriptValidationError, "expected a 2026 release"):
            validate_script_content(
                script,
                topic=EXAMPLE_TOPIC,
                game_evidence=[older_game, *FAKE_EVIDENCE[1:]],
            )


if __name__ == "__main__":
    unittest.main()
