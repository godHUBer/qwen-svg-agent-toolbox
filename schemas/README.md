# JSON Schemas

These files are the published interoperability contract for Phase 1 project
documents. They use JSON Schema 2020-12.

| File | Scope |
| --- | --- |
| `project.schema.json` | Complete project document, including nested scene, asset, animation, audio and subtitle definitions |
| `scene.schema.json` | Standalone scene fragment for reuse and testing |
| `audio.schema.json` | Standalone audio-event fragment for reuse and testing |

`project.schema.json` is the authoritative schema for a full document. The
standalone scene and audio files are generated from the same Pydantic models so
that components can be validated independently; they do not replace the project
schema.

## Source of truth and regeneration

The Pydantic models in `engine/core/schema.py` are the source of truth. The
files here are generated artifacts. To regenerate them from the repository root:

```bash
python tools/generate_schemas.py
```

Do not edit the JSON files by hand. A change to a model should be followed by
regeneration and a test run. The test suite validates the committed files with
`jsonschema.Draft202012Validator.check_schema` and validates sample documents
against them.

## What JSON Schema does and does not express

JSON Schema describes the document's structure, types, required fields,
enumerations, numeric bounds and path formats. Some Phase 1 rules are
model-level constraints that cannot be expressed compactly in JSON Schema:

- duplicate IDs within `scenes[].animations`, `scenes[].audio_events` or
  `scenes[].subtitles`;
- `code_audio` events requiring `code_file`;
- `sfx`/`music` events requiring `asset_id`;
- `subtitles[].end_ms` being strictly greater than `start_ms`.

Pydantic enforces those constraints during `Project.model_validate`. The
validator runs Pydantic first and the JSON Schema second, so both layers must
accept a document. A document that passes JSON Schema but violates a model-level
rule still fails validation with a `SCHEMA_VIOLATION`.

## Units and versioning

All timing fields are integer milliseconds. `start_ms` values inside a scene are
relative to that scene; `project.duration_ms` and `scene.duration_ms` are
durations. The document version is `1.0`; the validator rejects other versions
rather than guessing at compatibility.
