import base64
import json
import struct
import tempfile
import unittest
import zlib
from datetime import date
from pathlib import Path

from scriptwriter.crew import build_crew
from scriptwriter.reviewer.crew import build_reviewer_crew
from scriptwriter.reviewer.workflow import review_package
from scriptwriter.thumbnails.crew import build_thumbnail_crew
from scriptwriter.thumbnails.generator import generate_thumbnails
from scriptwriter.cli import run_script
from scriptwriter.game_evidence import GameEvidence


TOPIC = "Best Games of 2026"
TODAY = date.today().isoformat()
SEARCH_RESULTS = [
    {"title": f"Game One date {TODAY}", "link": "https://example.com/one", "snippet": "Game One released on 2026-01-10."},
    {"title": f"Game Two date {TODAY}", "link": "https://example.com/two", "snippet": "Game Two released on 2026-02-10."},
    {"title": f"Game Three date {TODAY}", "link": "https://example.com/three", "snippet": "Game Three released on 2026-03-10."},
]
EVIDENCE = [
    GameEvidence("Game One", "2026-01-10", "Full release", "A tactical adventure.", "https://store.steampowered.com/app/1001/", "Jan 10, 2026", SEARCH_RESULTS[0]["link"]),
    GameEvidence("Game Two", "2026-02-10", "Early Access", "A surprising world builder.", "https://store.steampowered.com/app/1002/", "Feb 10, 2026", SEARCH_RESULTS[1]["link"]),
    GameEvidence("Game Three", "2026-03-10", "Full release", "An inventive exploration game.", "https://store.steampowered.com/app/1003/", "Mar 10, 2026", SEARCH_RESULTS[2]["link"]),
]
CANDIDATES = [
    {"name": item.name, "editorial_source_url": item.editorial_source_url}
    for item in EVIDENCE
]
SCRIPT = f"""# Best Games of 2026

Research date: {TODAY}

## Hook
Which game changed the year?

## Ranking criteria
We ranked games by originality, critical response, and player reception.

### 1. Game One
Release date: 2026-01-10
Release status: Full release
Store date evidence: Jan 10, 2026
Gameplay: A tactical adventure.
Source: [Steam page](https://store.steampowered.com/app/1001/)

### 2. Game Two
Release date: 2026-02-10
Release status: Early Access
Store date evidence: Feb 10, 2026
Gameplay: A surprising world builder.
Source: [Steam page](https://store.steampowered.com/app/1002/)

### 3. Game Three
Release date: 2026-03-10
Release status: Full release
Store date evidence: Mar 10, 2026
Gameplay: An inventive exploration game.
Source: [Steam page](https://store.steampowered.com/app/1003/)

## Sources
- [Game One](https://example.com/one)
- [Game Two](https://example.com/two)
- [Game Three](https://example.com/three)
"""
PROPOSALS = [
    {
        "title": "The Year-Changing Game",
        "inspiration": "Which game changed the year?",
        "prompt": "Close-up hero portrait, one clear focal point, 16:9 gaming thumbnail.",
        "overlay_text": "Best Games",
    },
    {
        "title": "Two Worlds Collide",
        "inspiration": "The final release delivered a memorable journey.",
        "prompt": "Split-screen worlds with a bright central portal as focal point, 16:9 gaming thumbnail.",
        "overlay_text": "Two Worlds",
    },
    {
        "title": "The Final Journey",
        "inspiration": "a memorable journey",
        "prompt": "Wide cinematic landscape with one adventurer facing a bright mountain, 16:9 gaming thumbnail.",
        "overlay_text": "Final Journey",
    },
]


def make_png(width=160, height=90):
    def chunk(name, data):
        checksum = zlib.crc32(name + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = zlib.compress((b"\x00" + bytes(width * 3)) * height)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


class FakeAgent:
    def __init__(self, **kwargs):
        self.config = kwargs


class FakeTask:
    def __init__(self, **kwargs):
        self.config = kwargs


class FakeProcess:
    sequential = "sequential"


class WriterCrew:
    def __init__(self, *, agents, tasks, **kwargs):
        self.task = tasks[0]

    def kickoff(self, *, inputs):
        self.inputs = inputs
        return SCRIPT


class ThumbnailCrew:
    def __init__(self, *, agents, tasks, **kwargs):
        self.task = tasks[0]

    def kickoff(self, *, inputs):
        self.inputs = inputs
        return json.dumps(PROPOSALS)


class ReviewerCrew:
    def __init__(self, *, agents, tasks, **kwargs):
        self.task = tasks[0]

    def kickoff(self, *, inputs):
        self.inputs = inputs
        self.reviewed_inputs = inputs
        return json.dumps(
            {
                "revised_script": SCRIPT.replace("changed the year", "defined the year").strip(),
                "selected_image_path": json.loads(inputs["manifest"])[1]["path"],
                "reason": "The bright central portal stands out against the two darker worlds, creating a clear focal point at small size.",
            }
        )


class FakeImageClient:
    def __init__(self):
        self.calls = []

    @property
    def images(self):
        return self

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        encoded = base64.b64encode(make_png()).decode("ascii")
        return type("ImageResponse", (), {"data": [type("Image", (), {"b64_json": encoded})()]})()


class FakeVisionClient:
    def __init__(self):
        self.calls = []

    @property
    def responses(self):
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return type(
            "VisionResponse",
            (),
            {"output_text": "Image two shows a bright centered portal between contrasting dark worlds."},
        )()


class EnglishWorkflowTests(unittest.TestCase):
    def test_english_topic_stays_english_through_all_three_stages(self):
        with tempfile.TemporaryDirectory() as directory:
            output_root = Path(directory) / "outputs"
            script_path = output_root / "script.md"
            writer = build_crew(
                search_tool=object(),
                agent_class=FakeAgent,
                task_class=FakeTask,
                crew_class=WriterCrew,
                process=FakeProcess,
            )
            run_script(
                TOPIC,
                crew=writer,
                output_path=script_path,
                research_provider=lambda query: SEARCH_RESULTS,
                candidate_provider=lambda topic, results: {"games": CANDIDATES},
                game_evidence_provider=lambda candidate: next(item for item in EVIDENCE if item.name == candidate["name"]),
            )
            self.assertEqual(writer.inputs["query"], TOPIC)
            self.assertEqual(writer.inputs["research_date"], TODAY)
            self.assertIn("for English topics, use natural English", writer.task.config["description"])

            thumbnail_crew = build_thumbnail_crew(
                agent_class=FakeAgent,
                task_class=FakeTask,
                crew_class=ThumbnailCrew,
                process=FakeProcess,
            )
            self.assertIn("OUTPUT LANGUAGE", thumbnail_crew.task.config["description"])
            image_client = FakeImageClient()
            image_dir = output_root / "thumbnails"
            image_paths = generate_thumbnails(
                script_path=script_path,
                output_dir=image_dir,
                crew=thumbnail_crew,
                image_client=image_client,
                image_model="simulated-image-model",
                language="English",
            )
            self.assertEqual(thumbnail_crew.inputs, {"script": SCRIPT.strip(), "language": "English"})
            manifest = json.loads((image_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual([item["title"] for item in manifest], [item["title"] for item in PROPOSALS])
            self.assertEqual(len(image_paths), 3)

            reviewer_crew = build_reviewer_crew(
                agent_class=FakeAgent,
                task_class=FakeTask,
                crew_class=ReviewerCrew,
                process=FakeProcess,
            )
            vision_client = FakeVisionClient()
            final_path = output_root / "final.md"
            review_package(
                script_path=script_path,
                manifest_path=image_dir / "manifest.json",
                output_path=final_path,
                vision_client=vision_client,
                reviewer_crew=reviewer_crew,
                reviewer_model="simulated-vision-model",
            )
            self.assertEqual(reviewer_crew.inputs["language"], "English")
            self.assertIn("in English", vision_client.calls[0]["input"][0]["content"][0]["text"])
            self.assertEqual(
                sum(part["type"] == "input_image" for part in vision_client.calls[0]["input"][0]["content"]),
                3,
            )
            self.assertIn("(thumbnails/thumbnail-01.png)", final_path.read_text(encoding="utf-8"))
            final_text = final_path.read_text(encoding="utf-8")
            self.assertIn("# Reviewed YouTube Script", final_text)
            self.assertIn("## Selected thumbnail", final_text)
            self.assertIn("**Option 2 — Two Worlds Collide**", final_text)
            self.assertIn("The bright central portal stands out", final_text)
            self.assertIn("https://example.com/one", final_text)


if __name__ == "__main__":
    unittest.main()
