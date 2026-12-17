import base64
import contextlib
import io
import json
import struct
import tempfile
import unittest
import zlib
from datetime import date
from pathlib import Path

from scriptwriter import cli
from scriptwriter.reviewer.crew import build_reviewer_crew
from scriptwriter.reviewer.document import parse_review
from scriptwriter.reviewer.workflow import review_package
from scriptwriter.game_evidence import GameEvidence, evidence_to_dict
from unittest.mock import patch


TODAY = date.today().isoformat()
SCRIPT = f"""# Melhores jogos de 2026

Data da pesquisa: {TODAY}

## Gancho
Qual jogo marcou seu ano?

## Critérios do ranking
Consideramos inovação, recepção crítica e opinião dos jogadores.

### 1. Jogo Um
Data de lançamento: 2026-01-10
Status de lançamento: Full release
Evidência da data na loja: Jan 10, 2026
Descrição do gameplay: Uma aventura memorável.
Fonte: [Página Steam](https://example.com/game-one)

### 2. Jogo Dois
Data de lançamento: 2026-02-10
Status de lançamento: Early Access
Evidência da data na loja: Feb 10, 2026
Descrição do gameplay: Um mundo visualmente marcante.
Fonte: [Página Steam](https://example.com/game-two)

### 3. Jogo Três
Data de lançamento: 2026-03-10
Status de lançamento: Full release
Evidência da data na loja: Mar 10, 2026
Descrição do gameplay: Mecânicas inventivas fazem a diferença.
Fonte: [Página Steam](https://example.com/game-three)

## Fontes
- [Jogo Um](https://example.com/game-one)
- [Jogo Dois](https://example.com/game-two)
- [Jogo Três](https://example.com/game-three)
"""
GAME_EVIDENCE = [
    GameEvidence("Jogo Um", "2026-01-10", "Full release", "Uma aventura memorável.", "https://example.com/game-one", "Jan 10, 2026", "https://example.com/editorial-one"),
    GameEvidence("Jogo Dois", "2026-02-10", "Early Access", "Um mundo visualmente marcante.", "https://example.com/game-two", "Feb 10, 2026", "https://example.com/editorial-two"),
    GameEvidence("Jogo Três", "2026-03-10", "Full release", "Mecânicas inventivas fazem a diferença.", "https://example.com/game-three", "Mar 10, 2026", "https://example.com/editorial-three"),
]
VISUAL_ANALYSIS = "A opção dois tem um portal brilhante no centro e alto contraste."
REVIEW = {
    "revised_script": SCRIPT.replace("Qual jogo marcou seu ano?", "Qual jogo definiu este ano?").strip(),
    "selected_image_path": "",
    "reason": "O portal brilhante no centro cria um ponto focal claro e contrasta com o fundo.",
}


def make_png(width=160, height=90):
    def chunk(name, data):
        checksum = zlib.crc32(name + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = zlib.compress((b"\x00" + bytes(width * 3)) * height)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


class FakeVisionClient:
    def __init__(self):
        self.calls = []

    @property
    def responses(self):
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return type("FakeResponse", (), {"output_text": VISUAL_ANALYSIS})()


class FakeAgent:
    def __init__(self, **kwargs):
        self.config = kwargs


class FakeTask:
    def __init__(self, **kwargs):
        self.config = kwargs


class FakeCrew:
    def __init__(self, *, agents, tasks, **kwargs):
        self.agent = agents[0]
        self.task = tasks[0]
        self.inputs = None

    def kickoff(self, *, inputs):
        self.inputs = inputs
        return json.dumps(REVIEW, ensure_ascii=False)


class FakeProcess:
    sequential = "sequential"


class ReviewerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.output_dir = self.root / "outputs"
        self.thumbnail_dir = self.output_dir / "thumbnails"
        self.thumbnail_dir.mkdir(parents=True)
        self.script_path = self.output_dir / "script.md"
        self.script_path.write_text(SCRIPT, encoding="utf-8")
        (self.output_dir / "game_evidence.json").write_text(
            json.dumps([evidence_to_dict(item) for item in GAME_EVIDENCE]), encoding="utf-8"
        )
        self.manifest = []
        for index, title in enumerate(("O grande vencedor", "Dois mundos", "A jornada épica"), start=1):
            image_path = self.thumbnail_dir / f"thumbnail-{index:02d}.png"
            image_path.write_bytes(make_png())
            self.manifest.append(
                {
                    "path": image_path.as_posix(),
                    "title": title,
                    "inspiration": f"Ideia {index} do roteiro",
                    "prompt": f"Prompt visual {index}",
                    "overlay_text": f"Jogo {index}",
                }
            )
        self.manifest_path = self.thumbnail_dir / "manifest.json"
        self.manifest_path.write_text(json.dumps(self.manifest, ensure_ascii=False), encoding="utf-8")
        REVIEW["selected_image_path"] = self.manifest[1]["path"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_crew(self):
        return build_reviewer_crew(
            agent_class=FakeAgent,
            task_class=FakeTask,
            crew_class=FakeCrew,
            process=FakeProcess,
        )

    def test_reviews_all_pngs_and_writes_final_markdown_with_one_selection(self):
        vision_client = FakeVisionClient()
        crew = self.make_crew()
        output_path = self.output_dir / "final.md"

        result_path = review_package(
            script_path=self.script_path,
            manifest_path=self.manifest_path,
            output_path=output_path,
            vision_client=vision_client,
            reviewer_crew=crew,
            reviewer_model="simulated-vision-model",
        )

        self.assertEqual(result_path, output_path)
        self.assertEqual(len(vision_client.calls), 1)
        vision_call = vision_client.calls[0]
        self.assertEqual(vision_call["model"], "simulated-vision-model")
        content = vision_call["input"][0]["content"]
        self.assertEqual(sum(part["type"] == "input_image" for part in content), 3)
        self.assertIn(SCRIPT.strip(), content[0]["text"])
        for image in (part for part in content if part["type"] == "input_image"):
            self.assertTrue(image["image_url"].startswith("data:image/png;base64,"))
            self.assertTrue(base64.b64decode(image["image_url"].split(",", 1)[1]))
        self.assertEqual(crew.inputs["visual_analysis"], VISUAL_ANALYSIS)
        self.assertEqual(crew.inputs["language"], "Brazilian Portuguese")
        self.assertIn("Preserve every verified game name", crew.task.config["description"])
        self.assertIn("legibility", crew.task.config["description"])

        final_text = output_path.read_text(encoding="utf-8")
        self.assertIn("https://example.com/game", final_text)
        self.assertEqual(final_text.count("!["), 3)
        self.assertIn("(thumbnails/thumbnail-01.png)", final_text)
        self.assertIn("(thumbnails/thumbnail-02.png)", final_text)
        self.assertIn("(thumbnails/thumbnail-03.png)", final_text)
        self.assertIn("**Opção 2 — Dois mundos**", final_text)
        self.assertIn("portal brilhante no centro", final_text)
        self.assertNotIn("**Opção 1 —", final_text)
        self.assertNotIn("**Opção 3 —", final_text)

    def test_invalid_selected_image_path_fails_with_clear_error(self):
        invalid_review = {**REVIEW, "selected_image_path": "/not/in/manifest.png"}
        with self.assertRaisesRegex(ValueError, "not present in the thumbnail manifest"):
            parse_review(json.dumps(invalid_review), self.manifest, SCRIPT)

    def test_reviewer_cannot_remove_a_validated_game_or_its_date(self):
        revised = SCRIPT.replace("### 1. Jogo Um", "### 1. Título removido").replace(
            "Data de lançamento: 2026-01-10", "Data de lançamento: 2026-01-10"
        )
        invalid_review = {
            "revised_script": revised,
            "selected_image_path": self.manifest[1]["path"],
            "reason": "A imagem tem um portal central claramente visível.",
        }
        with self.assertRaisesRegex(ValueError, "Reviewer removed game name"):
            parse_review(json.dumps(invalid_review, ensure_ascii=False), self.manifest, SCRIPT)

    def test_reviewer_cannot_change_the_verified_steam_release_date(self):
        revised = SCRIPT.replace("2026-01-10", "2026-04-20")
        invalid_review = {
            "revised_script": revised,
            "selected_image_path": self.manifest[1]["path"],
            "reason": "A imagem mostra um ponto focal claro.",
        }
        with self.assertRaisesRegex(ValueError, "Release date mismatch for Jogo Um"):
            parse_review(
                json.dumps(invalid_review, ensure_ascii=False),
                self.manifest,
                SCRIPT,
                game_evidence=GAME_EVIDENCE,
            )

    def test_full_cli_runs_scriptwriter_then_thumbnail_designer_then_reviewer(self):
        events = []

        class ScriptCrew:
            def kickoff(self, *, inputs):
                events.append("scriptwriter")
                self.inputs = inputs
                return SCRIPT

        def make_thumbnails(*, script_path, language):
            self.assertTrue(script_path.is_file())
            events.append("thumbnail_designer")
            return []

        def review(*, script_path, language):
            self.assertTrue(script_path.is_file())
            events.append("reviewer")
            return self.output_dir / "final.md"

        output_path = self.output_dir / "script.md"
        with patch.object(cli, "OUTPUT_PATH", output_path):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                exit_code = cli.main(
                    ["--full", "Melhores", "jogos", "de", "2026"],
                    crew_factory=ScriptCrew,
                    thumbnail_runner=make_thumbnails,
                    review_runner=review,
                    research_provider=lambda query: [
                        {"title": "Jogo Um", "link": "https://example.com/game-one", "snippet": "Data de lançamento 2026-01-10"},
                        {"title": "Jogo Dois", "link": "https://example.com/game-two", "snippet": "Data de lançamento 2026-02-10"},
                        {"title": "Jogo Três", "link": "https://example.com/game-three", "snippet": "Data de lançamento 2026-03-10"},
                    ],
                    candidate_provider=lambda topic, results: {"games": [
                        {"name": item.name, "editorial_source_url": results[index]["link"]}
                        for index, item in enumerate(GAME_EVIDENCE)
                    ]},
                    game_evidence_provider=lambda candidate: next(
                        item for item in GAME_EVIDENCE if item.name == candidate["name"]
                    ),
                )

        self.assertEqual(exit_code, 0)
        self.assertEqual(events, ["scriptwriter", "thumbnail_designer", "reviewer"])
        self.assertIn("outputs/final.md", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
