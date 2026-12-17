import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scriptwriter import cli
from scriptwriter.research import SerperSearchError, search_with_serper


TOPIC = "Best Indie Games of 2026"


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


class FakeHttpError(Exception):
    def __init__(self, status_code):
        self.response = FakeResponse(status_code)


class FailingSerperTool:
    def __init__(self, status_code):
        self.status_code = status_code
        self.calls = []

    def run(self, *, search_query):
        self.calls.append(search_query)
        raise FakeHttpError(self.status_code)


class ResearchFailureTests(unittest.TestCase):
    def test_serper_403_fails_before_scriptwriter_or_image_generation(self):
        events = []
        search_tool = FailingSerperTool(403)

        class UnexpectedCrew:
            def kickoff(self, **kwargs):
                events.append("scriptwriter")
                raise AssertionError("The Scriptwriter must not run after Serper 403.")

        def make_crew():
            events.append("crew_created")
            return UnexpectedCrew()

        def image_generator(**kwargs):
            events.append("image_generator")
            return []

        def search_provider(query):
            events.append("serper")
            return search_with_serper(search_tool, query)

        with tempfile.TemporaryDirectory() as directory:
            script_path = Path(directory) / "script.md"
            with patch.object(cli, "OUTPUT_PATH", script_path):
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    exit_code = cli.main(
                        ["--full", TOPIC],
                        crew_factory=make_crew,
                        thumbnail_runner=image_generator,
                        research_provider=search_provider,
                    )

        self.assertNotEqual(exit_code, 0)
        self.assertEqual(events, ["serper"])
        self.assertEqual(search_tool.calls, [TOPIC])
        self.assertEqual(stdout.getvalue(), "")
        self.assertNotIn("Full run complete", stdout.getvalue())
        self.assertIn("HTTP 403", stderr.getvalue())
        self.assertIn("SERPER_API_KEY", stderr.getvalue())
        self.assertIn("credential was not accepted", stderr.getvalue())
        self.assertFalse(script_path.exists())

    def test_serper_401_also_stops_on_first_failure(self):
        with self.assertRaisesRegex(SerperSearchError, "HTTP 401") as raised:
            search_with_serper(FailingSerperTool(401), TOPIC)
        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
