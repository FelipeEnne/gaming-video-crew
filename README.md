# Gaming Video Crew

An AI agent workflow that turns a gaming topic into a researched YouTube script,
three thumbnail images, and a reviewed final document. The workflow includes the
Scriptwriter, Thumbnail Designer, and Reviewer.

## Requirements

- Docker Desktop with WSL 2 integration, or Docker Engine installed in WSL
- An OpenAI API key
- A Serper API key for web search

## Configure

Copy `.env.example` to `.env` and set `OPENAI_API_KEY` and `SERPER_API_KEY`.
The CrewAI model defaults to `openai/gpt-4o-mini`; set `MODEL` to use a different
CrewAI-supported model. The image model defaults to `gpt-image-2.6-sunburst`; set
`IMAGE_MODEL` to use a different OpenAI image generation model. The Reviewer
multimodal model defaults to `gpt-4o`; set `REVIEWER_MODEL` to use another
vision-capable OpenAI model.

## Run with Make

From the repository root in WSL, build the Docker image and generate the full
package (script, thumbnails, and reviewed document) with:

```bash
make
```

The default target is `run`, and the default topic is `Best Games of 2026`.
Set a different topic like this:

```bash
make run TOPIC="Best Indie Games of 2026"
```

To generate only the researched script, without generating thumbnails or
calling image services, use:

```bash
make script TOPIC="Best Indie Games of 2026"
```

Both targets build the `gaming-video-crew` Docker image and save generated files
under `outputs/`. You can build the image separately with `make build`.

Open the generated script in WSL with:

```bash
explorer.exe "$(wslpath -w outputs/script.md)"
```

The Scriptwriter researches the topic before drafting. For “Best Games of
2026”, it must cite sources for release dates, include only games already
released as of the research date, and explain the editorial criteria used for
the ranking. The Scriptwriter, Thumbnail Designer, and Reviewer follow the
topic's language: English for this example and Brazilian Portuguese for
Portuguese topics. The script includes a hook, introduction, narrative sections,
closing, and supporting image suggestions. It distinguishes verifiable facts
from editorial choices and cites consulted sources with links.

Running `make script` is useful for checking Serper credentials and research
before running the full workflow.

## Generate thumbnails

After generating `outputs/script.md`, run the Thumbnail Designer from the
repository root in WSL:

```bash
docker run --rm --env-file .env -v "$(pwd)/outputs:/app/outputs" gaming-video-crew --thumbnails
```

This reads the existing “Best Games of 2026” script, creates three PNG
thumbnails in `outputs/thumbnails/` at 16:9, and writes
`outputs/thumbnails/manifest.json` with the image path, short Brazilian
Portuguese title, inspiring script idea, and image prompt for each proposal.
Open the thumbnail folder in Windows Explorer with:

```bash
explorer.exe "$(wslpath -w outputs/thumbnails)"
```

## Review the existing package

To run only the Reviewer against the existing script, thumbnail manifest, and
PNG files, use:

```bash
docker run --rm --env-file .env -v "$(pwd)/outputs:/app/outputs" gaming-video-crew --review
```

The Reviewer examines all three images alongside the script and their metadata,
then writes `outputs/final.md` with the revised script, all three images, one
selected thumbnail, and a reason based on visible image details.

## Run individual stages with Docker

The Makefile provides `build`, `script`, and `run` targets. To rerun the
thumbnail or review stage individually against files already in `outputs/`,
use Docker directly from the repository root in WSL:

```bash
docker run --rm --env-file .env -v "$(pwd)/outputs:/app/outputs" gaming-video-crew --thumbnails
```

Run the Reviewer with:

```bash
docker run --rm --env-file .env -v "$(pwd)/outputs:/app/outputs" gaming-video-crew --review
```

`make run` executes Scriptwriter → Thumbnail Designer → Reviewer in order. It
reports the path to `outputs/final.md` when the full run completes. The
individual Scriptwriter, `--thumbnails`, and `--review` commands remain
available to rerun a single stage using the existing files.

## Run locally

```bash
python -m pip install -r requirements.txt
cp .env.example .env
python -m scriptwriter "Best Games of 2026"
python -m scriptwriter --thumbnails
python -m scriptwriter --review
python -m scriptwriter --full "Best Games of 2026"
```

The generated Markdown is saved to `outputs/script.md`; thumbnail images and
their manifest are saved to `outputs/thumbnails/`.
The reviewed document is saved to `outputs/final.md`.
