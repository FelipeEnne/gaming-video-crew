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
from unittest.mock import patch

from scriptwriter import cli
from scriptwriter.thumbnails.crew import build_thumbnail_crew
from scriptwriter.thumbnails.generator import generate_thumbnails
from scriptwriter.thumbnails.images import validate_png_aspect_ratio
from scriptwriter.thumbnails.proposals import parse_proposals
from scriptwriter.game_evidence import GameEvidence, evidence_to_dict


TODAY = date.today().isoformat()
SIMULATED_SCRIPT = f"""# Melhores jogos de 2026

Data da pesquisa: {TODAY}

## Gancho
Um jogo surpreendente mudou o rumo do ano.

## Critérios do ranking
Consideramos originalidade, recepção da crítica e dos jogadores.

### 1. Jogo Um
Data de lançamento: 2026-01-10
Status de lançamento: Full release
Evidência da data na loja: Jan 10, 2026
Descrição do gameplay: Uma jornada épica por mundos desconhecidos.
Fonte: [Página Steam](https://example.com/one)

### 2. Jogo Dois
Data de lançamento: 2026-02-10
Status de lançamento: Early Access
Evidência da data na loja: Feb 10, 2026
Descrição do gameplay: Uma aventura visual surpreendente.
Fonte: [Página Steam](https://example.com/two)

### 3. Jogo Três
Data de lançamento: 2026-03-10
Status de lançamento: Full release
Evidência da data na loja: Mar 10, 2026
Descrição do gameplay: Mecânicas criativas tornam o jogo único.
Fonte: [Página Steam](https://example.com/three)

## Fontes
- [Jogo Um](https://example.com/one)
- [Jogo Dois](https://example.com/two)
- [Jogo Três](https://example.com/three)
"""
SIMULATED_PROPOSALS = [
    {
        "title": "O jogo que virou o ano",
        "inspiration": "Um jogo surpreendente mudou o rumo do ano.",
        "prompt": "Close-up dramático de um herói à esquerda, mundo vibrante ao fundo, ponto focal claro, thumbnail de games para YouTube em 16:9.",
        "overlay_text": "O jogo do ano",
    },
    {
        "title": "Dois mundos, uma escolha",
        "inspiration": "Uma jornada épica por mundos desconhecidos.",
        "prompt": "Composição dividida entre dois mundos de jogo, com um portal brilhante como ponto focal, thumbnail de games para YouTube em 16:9.",
        "overlay_text": "Dois jogos, uma escolha",
    },
    {
        "title": "A jornada que marcou o ano",
        "inspiration": "Uma jornada épica por mundos desconhecidos.",
        "prompt": "Cena cinematográfica ampla com uma pequena aventureira diante de uma paisagem colossal, pico iluminado como ponto focal, thumbnail de games para YouTube em 16:9.",
        "overlay_text": "A jornada do ano",
    },
]


def make_png(width=160, height=90):
    def chunk(name, data):
        checksum = zlib.crc32(name + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    scanline = b"\x00" + bytes(width * 3)
    pixels = zlib.compress(scanline * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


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
        return json.dumps(SIMULATED_PROPOSALS, ensure_ascii=False)


class FakeProcess:
    sequential = "sequential"


class FakeImages:
    def __init__(self, png_bytes):
        self.png_bytes = png_bytes
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        image = base64.b64encode(self.png_bytes).decode("ascii")
        return type("FakeResponse", (), {"data": [type("FakeImage", (), {"b64_json": image})()]})()


class FakeImageClient:
    def __init__(self, png_bytes):
        self.images = FakeImages(png_bytes)


class ThumbnailTests(unittest.TestCase):
    def make_crew(self):
        return build_thumbnail_crew(
            agent_class=FakeAgent,
            task_class=FakeTask,
            crew_class=FakeCrew,
            process=FakeProcess,
        )

    def test_reads_script_and_saves_three_16_by_9_pngs_and_matching_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script_path = root / "outputs" / "script.md"
            script_path.parent.mkdir()
            script_path.write_text(SIMULATED_SCRIPT, encoding="utf-8")
            output_dir = root / "outputs" / "thumbnails"
            client = FakeImageClient(make_png())
            crew = self.make_crew()

            self.assertIn("OUTPUT LANGUAGE", crew.task.config["description"])
            evidence = [
                GameEvidence("Jogo Um", "2026-01-10", "Full release", "Uma jornada épica por mundos desconhecidos.", "https://example.com/one", "Jan 10, 2026", "https://example.com/editorial-one"),
                GameEvidence("Jogo Dois", "2026-02-10", "Early Access", "Uma aventura visual surpreendente.", "https://example.com/two", "Feb 10, 2026", "https://example.com/editorial-two"),
                GameEvidence("Jogo Três", "2026-03-10", "Full release", "Mecânicas criativas tornam o jogo único.", "https://example.com/three", "Mar 10, 2026", "https://example.com/editorial-three"),
            ]
            evidence_path = root / "outputs" / "game_evidence.json"
            evidence_path.write_text(json.dumps([evidence_to_dict(item) for item in evidence]), encoding="utf-8")
            paths = generate_thumbnails(
                script_path=script_path,
                output_dir=output_dir,
                crew=crew,
                image_client=client,
                image_model="simulated-image-model",
                language="Brazilian Portuguese",
                game_evidence_path=evidence_path,
            )

            self.assertEqual(crew.inputs, {"script": SIMULATED_SCRIPT.strip(), "language": "Brazilian Portuguese"})
            self.assertIn("exactly three", crew.task.config["description"])
            self.assertIn("one clear", crew.task.config["description"])
            self.assertEqual([path.name for path in paths], [
                "thumbnail-01.png", "thumbnail-02.png", "thumbnail-03.png"
            ])
            self.assertEqual(len(client.images.calls), 3)
            for call, path in zip(client.images.calls, paths):
                self.assertEqual(call["model"], "simulated-image-model")
                self.assertEqual(call["size"], "1536x864")
                self.assertEqual(call["output_format"], "png")
                self.assertEqual(path.read_bytes(), make_png())
                self.assertEqual(validate_png_aspect_ratio(path.read_bytes()), (160, 90))

            manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest), 3)
            for item, proposal, path in zip(manifest, SIMULATED_PROPOSALS, paths):
                self.assertEqual(item["path"], path.as_posix())
                self.assertEqual(item["title"], proposal["title"])
                self.assertEqual(item["inspiration"], proposal["inspiration"])
                self.assertEqual(item["prompt"], proposal["prompt"])
                self.assertEqual(item["overlay_text"], proposal["overlay_text"])

    def test_cli_reports_missing_script_clearly(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_script = Path(directory) / "script.md"
            with patch.object(cli, "OUTPUT_PATH", missing_script):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    exit_code = cli.main(["--thumbnails"])

            self.assertEqual(exit_code, 2)
            self.assertIn("Script not found", stderr.getvalue())
            self.assertIn(str(missing_script), stderr.getvalue())

    def test_incomplete_script_blocks_image_api_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            script_path = Path(directory) / "script.md"
            script_path.write_text(
                "# Best Adventure\n\n### 1. [Insert Game Title]\n[Insert source for release date]",
                encoding="utf-8",
            )
            client = FakeImageClient(make_png())
            with self.assertRaisesRegex(ValueError, "unresolved placeholders"):
                generate_thumbnails(
                    script_path=script_path,
                    output_dir=Path(directory) / "thumbnails",
                    crew=self.make_crew(),
                    image_client=client,
                )
            self.assertEqual(client.images.calls, [])

    def test_english_manifest_titles_reject_portuguese_copy(self):
        proposals = [dict(item) for item in SIMULATED_PROPOSALS]
        proposals[0]["title"] = "Os jogos do ano"
        with self.assertRaisesRegex(ValueError, "title must be in English"):
            parse_proposals(json.dumps(proposals, ensure_ascii=False), language="English")

    def test_missing_release_status_blocks_image_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script_path = root / "script.md"
            script_path.write_text(SIMULATED_SCRIPT, encoding="utf-8")
            evidence = [
                GameEvidence("Jogo Um", "2026-01-10", "Full release", "Uma jornada épica por mundos desconhecidos.", "https://example.com/one", "Jan 10, 2026", "https://example.com/editorial-one"),
                GameEvidence("Jogo Dois", "2026-02-10", "Early Access", "Uma aventura visual surpreendente.", "https://example.com/two", "Feb 10, 2026", "https://example.com/editorial-two"),
                GameEvidence("Jogo Três", "2026-03-10", "Full release", "Mecânicas criativas tornam o jogo único.", "https://example.com/three", "Mar 10, 2026", "https://example.com/editorial-three"),
            ]
            evidence_path = root / "game_evidence.json"
            evidence_path.write_text(json.dumps([evidence_to_dict(item) for item in evidence]), encoding="utf-8")
            script_path.write_text(SIMULATED_SCRIPT.replace("Status de lançamento: Early Access\n", "", 1), encoding="utf-8")
            client = FakeImageClient(make_png())
            with self.assertRaisesRegex(ValueError, "Release status mismatch or omission"):
                generate_thumbnails(
                    script_path=script_path,
                    output_dir=root / "thumbnails",
                    crew=self.make_crew(),
                    image_client=client,
                    game_evidence_path=evidence_path,
                )
            self.assertEqual(client.images.calls, [])


if __name__ == "__main__":
    unittest.main()
