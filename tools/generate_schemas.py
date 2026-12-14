"""Regenerate the committed JSON Schema files from the Pydantic models.

Run from the repository root:

    python tools/generate_schemas.py

The generated files are the interoperability contract.  The Pydantic models are
the source of truth for typed validation; keeping both artifacts in sync is
checked by the test suite.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.core.schema import AudioEvent, Project, Scene  # noqa: E402

SCHEMAS_DIR = ROOT / "schemas"


def _schema_for(model):
    schema = model.model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **schema,
    }


def main() -> None:
    SCHEMAS_DIR.mkdir(parents=True, exist_ok=True)
    for model, filename in (
        (Project, "project.schema.json"),
        (Scene, "scene.schema.json"),
        (AudioEvent, "audio.schema.json"),
    ):
        path = SCHEMAS_DIR / filename
        path.write_text(
            json.dumps(_schema_for(model), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
