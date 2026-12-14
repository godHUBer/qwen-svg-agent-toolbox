# Qwen-SVG-Inspired Modular Multimodal Engine

A standalone Python engine for representing language, images, video and audio as
executable, inspectable code documents. This repository implements **Phase 1** of
the Qwen-SVG-inspired plan: the shared project document, versioned schemas,
project initialization, asset management, timeline abstraction, semantic
validation and a machine-readable CLI.

This is **not** a reimplementation of the Qwen-SVG model or its trained weights.
The goal is a reusable local engine that an agent such as Arena can drive
through a small, stable command interface. The report's CodeAudio MDCT codec,
browser renderer and video pipeline are deliberately later phases.

## What is implemented

- A versioned `project.json` document with typed `Project`, `Scene`, `Asset`,
  `Animation`, `AudioEvent` and `Subtitle` models.
- Committed JSON Schema files (JSON Schema 2020-12) generated from the same
  Pydantic models.
- `init` for creating projects without overwriting existing work.
- An asset registry that copies files into `assets/<asset-id>/`, records MIME
  type, byte size and SHA-256, and supports JSON metadata.
- An integer-millisecond timeline with deterministic floor/ceil frame
  conversion and half-open scene intervals.
- Schema validation plus semantic validation of scene ordering, timeline
  bounds, audio cues, subtitles, animation keyframes, asset hashes and visual
  files.
- A JSON-first CLI (`init`, `validate`, `asset add`, `asset list`, `timeline`).
- A complete sample project (`projects/demo`) with a hand-authored, editable
  SVG scene.
- A 98-test pytest suite covering schemas, project I/O, assets, timeline,
  semantic validation and the CLI's JSON contract.

## Phase 1 boundary

The following are intentionally **not** implemented yet:

- SVG generation or editing of `CodeLanguage`/`CodeImage` content.
- CSS keyframe generation, animation execution, transitions or a browser
  renderer.
- FFmpeg/MP4 export, preview frames or contact sheets.
- TTS, sound-effect providers, music generation or the CodeAudio MDCT codec.
- The `plan`, `generate-image`, `generate-language`, `animate`,
  `generate-audio`, `render`, `preview`, `review` and `revise` commands.

Those names are not hidden behind placeholder commands. Adding a command that
returns an empty success would make the engine's status ambiguous. Each will
arrive with the subsystem that implements it.

The proposed tree's `engine/language`, `engine/image`, `engine/video`,
`engine/audio`, `engine/renderer` and `engine/review` directories are therefore
absent in Phase 1 rather than present as empty packages. The first real module
in each area will create the package.

## Architecture

```text
Arena / developer
        │
        │  python -m cli.main <command> --json
        ▼
cli/main.py  ──►  engine/core/schema.py
        │             Pydantic models + committed JSON Schemas
        │
        ├──► engine/core/project.py     project initialization
        ├──► engine/core/assets.py      copy + hash + metadata
        ├──► engine/core/timeline.py    milliseconds → frames
        └──► engine/validation/
                    schema_validator.py   shape + JSON Schema
                    project_validator.py  timeline, assets, SVG integrity
```

The document is the source of truth. The SVG file is a referenced asset, not an
implicit database. The timeline never stores floating-point seconds; it stores
integer milliseconds and derives frame numbers with integer arithmetic.

## Repository layout

```text
qwen-svg-agent/
├── agent/                         rules and phase briefs for agent use
├── cli/main.py                    stable JSON CLI
├── engine/
│   ├── core/
│   │   ├── schema.py              typed document model + schema loading
│   │   ├── document.py            atomic project load/save
│   │   ├── project.py             project initialization
│   │   ├── assets.py              asset registration and hashing
│   │   ├── timeline.py            timeline and frame conversion
│   │   └── events.py              media event records
│   └── validation/
│       ├── schema_validator.py    Pydantic + JSON Schema
│       ├── project_validator.py   semantic checks
│       └── report.py              structured errors/warnings
├── schemas/
│   ├── project.schema.json
│   ├── scene.schema.json
│   └── audio.schema.json
├── projects/demo/                 working sample project
├── tests/                         98 pytest tests
├── tools/generate_schemas.py      regenerate committed schemas
├── requirements.txt
└── README.md
```

## Document format

All timing fields are integer milliseconds. Scene-local event times are relative
to the scene start; absolute times are derived by `Timeline` and are never
duplicated in the document.

```json
{
  "version": "1.0",
  "project": {
    "name": "neon-city-demo",
    "width": 1920,
    "height": 1080,
    "fps": 30,
    "duration_ms": 12000
  },
  "assets": [],
  "scenes": [
    {
      "id": "scene_01",
      "start_ms": 0,
      "duration_ms": 12000,
      "visual": {
        "file": "scene_01.svg",
        "description": "A neon-lit street at dusk."
      },
      "animations": [],
      "audio_events": [],
      "subtitles": []
    }
  ]
}
```

Key rules:

- `version` is currently exactly `"1.0"`; unsupported versions fail closed.
- `project.duration_ms` is positive. `scene.start_ms >= 0` and
  `scene.duration_ms > 0`.
- `scene.visual.file` is a project-relative `.svg` path. The visual must exist
  and contain a parseable SVG root element.
- `scene.animations[].keyframes[].time_ms` is relative to the scene and must be
  ordered, unique and inside the scene.
- `scene.audio_events[].start_ms` is relative to the scene. `duration_ms` is
  positive. `kind` is one of `tts`, `sfx`, `music`, `code_audio`.
- `scene.subtitles[].start_ms`/`end_ms` are relative to the scene and
  `end_ms > start_ms`.
- `Asset.path` is project-relative; `bytes` and `sha256` are content metadata
  rechecked by validation. `Asset.metadata` may contain arbitrary JSON values.

The JSON Schema files describe the document's shape. Some constraints are
inherently model-level and are enforced by Pydantic rather than JSON Schema:
duplicate IDs within a scene, `code_audio` requiring `code_file`, `sfx`/`music`
requiring an audio asset, and subtitle interval ordering. The validator runs
both layers, so an invalid document fails either way.

## Quick start

```bash
cd qwen-svg-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Create a project (does not overwrite an existing project)
python -m cli.main init --project projects/demo-copy --json

# Validate the included sample
python -m cli.main validate --project projects/demo --json

# Inspect scene and media timing
python -m cli.main timeline --project projects/demo --json
```

`init` defaults to 1920×1080, 30 fps and 10 seconds. Use `--width`,
`--height`, `--fps` and `--duration` (milliseconds) to override them. The
command creates `project.json` and an `assets/` directory; it refuses to
overwrite an existing `project.json`.

### Assets

```bash
python -m cli.main asset add \
  --project projects/demo \
  --file ./voice-note.wav \
  --asset-id voice-note \
  --kind audio \
  --metadata '{"license":"CC-BY-4.0"}' \
  --json

python -m cli.main asset list --project projects/demo --json
```

The file is copied to `assets/voice-note/voice-note.wav`; its SHA-256 and byte
size are written into the document. If `--kind` is omitted, the MIME type is
inferred (`image/*`, `audio/*`, `font/*`, `video/*`, otherwise `other`). Asset
IDs use letters, digits, underscores and hyphens and may not contain path
separators.

### Timeline inspection

`timeline` is read-only. It reports each scene's absolute start/end, frame span,
visual file and event counts, plus audio and subtitle cues with absolute
milliseconds. It does not render or encode anything.

## CLI contract

Every command accepts `--json` and emits exactly one JSON object on stdout. A
successful validation looks like:

```json
{
  "status": "success",
  "operation": "validate",
  "project_file": "/path/to/project/project.json",
  "valid": true,
  "errors": [],
  "warnings": [],
  "summary": {"assets": 0, "scenes": 1, "duration_ms": 12000, "fps": 30}
}
```

A semantic failure exits with status 1 and returns structured errors:

```json
{
  "status": "error",
  "operation": "validate",
  "project_file": "/path/to/project/project.json",
  "valid": false,
  "errors": [
    {
      "code": "SCENE_OUT_OF_BOUNDS",
      "message": "scene 'scene_01' ends at 1200 ms, beyond project duration 1000 ms",
      "path": "/scenes/0/duration_ms"
    }
  ],
  "warnings": [],
  "error_code": "VALIDATION_FAILED",
  "message": "project failed validation with 1 error(s)"
}
```

Schema violations use `SCHEMA_VALIDATION_FAILED`; malformed JSON uses
`INVALID_JSON`; a missing project uses `PROJECT_NOT_FOUND`. Human-readable
output is used when `--json` is omitted. Unexpected exceptions are converted to
`INTERNAL_ERROR` rather than leaking a traceback into machine-readable output.

## Validation model

Validation is layered:

1. **JSON parsing** — the file must be valid UTF-8 JSON.
2. **Schema** — the committed JSON Schema and Pydantic models must accept the
   document. Unknown fields are rejected.
3. **Semantic checks** — the validator then checks the rules that JSON Schema
   cannot express cleanly:
   - scene IDs and asset IDs are unique; scene order is non-decreasing;
   - scenes do not overlap; gaps are reported as warnings;
   - scenes fit inside `project.duration_ms`;
   - audio events and subtitles fit inside their scenes;
   - animation keyframes are ordered, unique and inside the scene;
   - opacity keyframes are numbers in `[0, 1]`, visibility keyframes use
     `visible`/`hidden`, transform keyframes are strings;
   - referenced assets exist, are files, and match their recorded byte size and
     SHA-256;
   - visual files exist, are non-empty, are well-formed XML and have an SVG
     root element;
   - asset and visual paths cannot escape the project root (including via
     symlinks).

A gap between scenes is a warning, not an error: a renderer may intentionally
hold the previous frame or show a background. Overlap is an error because the
Phase 1 document has no defined compositing rule for it.

The SVG check is deliberately modest. It verifies well-formed XML and the SVG
root; it does **not** prove that every `url(#id)` reference exists, that every
gradient is valid, or that the image is aesthetically correct. Full CodeImage
validation belongs to Phase 2.

## Security and determinism

Phase 1 does not execute SVG, JavaScript or CSS. SVG files are parsed with
`lxml` using entity resolution and external-network loading disabled. Asset and
visual paths are constrained to the project directory; symlink escapes are
rejected. A future browser renderer must still isolate generated SVG and CSS in
a sandbox; parsing well-formed XML is not equivalent to safe rendering.

JSON output is deterministic: no timestamps or random values are written into
the project document, and `ProjectDocument.save` uses an atomic replace. The
sample project contains no external fonts, images or scripts.

## Tests

```bash
python -m pytest -q
```

The suite covers:

- committed schemas and Pydantic model rejection paths;
- project initialization, non-overwrite behavior and atomic round trips;
- asset copying, MIME inference, collision handling and SHA-256 mismatch
  detection;
- frame conversion and scene/media-event timing;
- overlap, bounds, gap warnings, keyframe and subtitle validation;
- SVG well-formedness and symlink/path-escape checks;
- CLI success and failure JSON, exit codes and subprocess behavior.

The current suite passes with **98 tests**.

## Phase 1 completion checklist

| Requirement | Status |
| --- | --- |
| Repository and modular package structure | Implemented |
| Project and scene JSON schemas | Implemented and committed |
| Project initialization and asset management | Implemented |
| Shared timeline abstraction | Implemented |
| CLI with JSON input/output | Implemented |
| Schema and timeline validation | Implemented |
| Automated pytest coverage | Implemented |
| Sample project and CLI documentation | Implemented |

## Known limitations

- Visual content is hand-authored; the engine does not yet generate or revise
  SVG.
- Animation tracks are validated as data but are not compiled to CSS or executed.
- `audio_events` is a scheduling envelope. No TTS, audio decoding or CodeAudio
  codec is implemented; `code_audio` files are not parsed in Phase 1.
- No renderer, encoder, preview extraction or quality report exists.
- Scene overlap is rejected rather than composited; transitions and crossfades
  require a later renderer contract.
- Asset dimension probing is not performed; `width`/`height` on an asset are
  metadata only.
- The project document is local-file based; remote asset URLs are not part of
  the schema.

## Next steps (Phase 2)

The next phase should add CodeLanguage and CodeImage generation while keeping
the document and validation contracts stable: editable SVG text, semantic
groups, gradients, reusable `<defs>`/`<use>` objects, and a stronger SVG
validator that resolves internal references. Animation target resolution and
CSS generation can then build on the timeline without changing the document
model. The audio track should remain behind an adapter so the renderer and
CodeAudio work can proceed independently.
