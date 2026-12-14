# Phase 1 assignment

Implement the foundation of a modular, standalone SVG multimodal engine. The
project document is the source of truth; generated SVG, CSS, audio and rendered
video are outputs of later phases.

## Deliverables

1. A modular Python package with separate document, schema, project, asset,
   timeline and validation modules.
2. Versioned Pydantic models and committed JSON Schema files.
3. `init` for creating project directories without overwriting existing work.
4. Asset registration with content hashing and project-relative paths.
5. An integer-millisecond timeline with deterministic frame conversion.
6. A JSON-first CLI with structured success and error responses.
7. Schema and semantic validation, including scene ordering, bounds, audio and
   subtitle placement, animation keyframes and asset integrity.
8. A working sample project under `projects/demo`.
9. A passing pytest suite and honest documentation of unfinished functionality.

## Required commands

```bash
python -m cli.main init --project projects/demo --json
python -m cli.main validate --project projects/demo --json
python -m cli.main timeline --project projects/demo --json
python -m cli.main asset add --project projects/demo --file ./example.txt --json
python -m cli.main asset list --project projects/demo --json
```

`validate` must exit 0 for a valid project and 1 for a project with errors.
Warnings may be present without failing validation. Every `--json` response must
be a single parseable object; do not mix logs or tracebacks into stdout.

## Explicitly out of scope

Do not implement the CodeAudio MDCT encoder/decoder, TTS, browser rendering,
FFmpeg export, CSS animation execution or the later `plan`, `generate-*`,
`render`, `preview`, `review` and `revise` commands in this phase. Do not add
commands that return success without doing the work. Keep those subsystems
replaceable behind adapters when they are added.

## Completion criteria

- `python -m pytest -q` passes.
- The included sample validates with no errors.
- A deliberately invalid document produces a useful path-specific error.
- A missing asset or hash mismatch fails validation.
- The CLI's JSON output is stable and machine-readable.
- The README states the implemented scope, limitations and next phase
  accurately.
