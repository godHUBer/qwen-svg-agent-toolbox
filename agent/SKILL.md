# Engine operating rules

These rules apply when an agent operates the engine. They are deliberately
conservative: the engine is a local, inspectable tool, not a hidden video
generator.

## Contract

- Invoke the engine through `python -m cli.main <command> --project <dir> --json`.
- Treat stdout as machine-readable when `--json` is present. Do not parse human
  messages in that mode.
- A command exits non-zero on failure and returns a structured `error_code`.
  Do not assume a missing file, an invalid timeline or an asset mismatch is a
  warning.
- `validate` is the gate before any future render or preview command. A render
  command must not be added until validation covers the structures it consumes.
- `timeline` is read-only inspection. It is not a render or preview step.

## Phase 1 scope

Phase 1 implements the project document, schemas, initialization, asset
registration, timeline and validation. It does not implement SVG generation,
CSS animation execution, a browser renderer, TTS, FFmpeg or the CodeAudio MDCT
codec. Do not add placeholder commands for those features; add them with their
real implementation.

## Document rules

- All timing is integer milliseconds. Do not introduce floating-point seconds
  into `project.json`.
- Scene-local times (`animations`, `audio_events`, `subtitles`) are relative to
  the scene start. Absolute times are derived by `Timeline`.
- Every scene has a stable ID and a project-relative `.svg` visual path.
- Preserve editable SVG structure. Do not flatten text or replace semantic
  groups with anonymous paths when a later phase edits them.
- Asset paths are project-relative and must stay inside the project root.
  Record `bytes` and `sha256`; do not trust metadata without rechecking the
  file.
- Do not put arbitrary JavaScript, external scripts, remote URLs or executable
  event handlers in generated SVG. Phase 1 does not execute SVG, but a future
  renderer will need a clean input boundary.

## Revision discipline

- Revise the failed component, not the whole project. A validation failure in
  one scene should not regenerate unrelated scenes.
- Keep IDs stable when revising geometry or timing; downstream animation and
  review logic may reference them.
- After any edit, run the complete `validate` command and inspect both errors
  and warnings. A warning is not automatically safe to ignore; gaps, for
  example, change what the renderer must display.
- Do not claim visual quality from a successful process exit. Phase 1 has no
  renderer; later phases must inspect frames or produce a quality report.

## Security

- Never execute JavaScript embedded in SVG or project files.
- Treat asset metadata as untrusted until the file is hashed.
- Do not follow symlinks outside the project root when resolving visual or asset
  files.
- Keep optional model and TTS providers behind adapters; their credentials and
  network behavior must not leak into the document format.
