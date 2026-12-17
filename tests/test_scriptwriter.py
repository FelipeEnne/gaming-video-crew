import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from scriptwriter import cli
from scriptwriter.cli import run_script
from scriptwriter.crew import build_crew
from scriptwriter.research import SerperSearchError


TOPIC = "Melhores jogos de 2026"
EXAMPLE_TOPIC = "Best Games of 2026"
RESEARCH_DATE = date.today().isoformat()
FAKE_RESULTS = [
    {"title": "Game One release", "link": "https://example.com/game-one", "snippet": "Game One released on 2026-01-10."},
    {"title": "Game Two release", "link": "https://example.com/game-two", "snippet": "Game Two released on 2026-02-10."},
    {"title": "Game Three release", "link": "https://example.com/game-three", "snippet": "Game Three released on 2026-03-10."},
]
SIMULATED_ENGLISH_SCRIPT = f"""# Best Games of 2026

Research date: {RESEARCH_DATE}

## Hook
Which game defined the year?

## Ranking criteria
We ranked games by originality, critical response, and player reception.

### 1. Game One
Release date: 2026-01-10
Game One is an inventive adventure.
Source: [Release announcement](https://example.com/game-one)

### 2. Game Two
Release date: 2026-02-10
Game Two offers a memorable world.
Source: [Release announcement](https://example.com/game-two)

### 3. Game Three
Release date: 2026-03-10
Game Three experiments with its mechanics.
Source: [Release announcement](https://example.com/game-three)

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

### 1. Jogo Um
Data de lançamento: 2026-01-10
Jogo Um apresenta uma aventura original.
Fonte: [Anúncio de lançamento](https://example.com/game-one)

### 2. Jogo Dois
Data de lançamento: 2026-02-10
Jogo Dois traz um mundo memorável.
Fonte: [Anúncio de lançamento](https://example.com/game-two)

### 3. Jogo Três
Data de lançamento: 2026-03-10
Jogo Três experimenta com suas mecânicas.
Fonte: [Anúncio de lançamento](https://example.com/game-three)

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
        research = self.agent.tools[0].run(inputs["query"])
        self.research = research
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
        self.assertIn("already released by that date", crew.task.description)
        self.assertIn("Release date: YYYY-MM-DD", crew.task.description)
        self.assertIn("Markdown source link", crew.task.description)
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
            )

            self.assertEqual(crew.inputs["query"], TOPIC)
            self.assertEqual(crew.inputs["research_date"], RESEARCH_DATE)
            self.assertIn("Game One", crew.inputs["research"])
            self.assertEqual(search_tool.query, TOPIC)
            self.assertIn("lançado em 10/03/2026", crew.research)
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
            )

        self.assertEqual(len(crew.calls), 2)
        self.assertEqual(crew.calls[0]["validation_feedback"], "")
        self.assertIn("unresolved placeholders", crew.calls[1]["validation_feedback"])

    def test_wrong_language_is_retried_in_the_topic_language(self):
        class CorrectingCrew:
            def __init__(self):
                self.calls = []

            def kickoff(self, *, inputs):
                self.calls.append(dict(inputs))
                return SIMULATED_SCRIPT if len(self.calls) == 1 else SIMULATED_ENGLISH_SCRIPT

        crew = CorrectingCrew()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "script.md"
            run_script(
                EXAMPLE_TOPIC,
                crew=crew,
                output_path=output,
                research_provider=lambda query: FAKE_RESULTS,
            )

        self.assertEqual(len(crew.calls), 2)
        self.assertEqual(crew.calls[0]["language"], "English")
        self.assertIn("does not match the topic language", crew.calls[1]["validation_feedback"])


if __name__ == "__main__":
    unittest.main()
