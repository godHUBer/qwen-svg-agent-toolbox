from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.core.document import ProjectDocument

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PROJECT = REPO_ROOT / "projects" / "demo"
SAMPLE_SVG = (SAMPLE_PROJECT / "scene_01.svg").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def sample_document() -> ProjectDocument:
    return ProjectDocument.load(SAMPLE_PROJECT)


@pytest.fixture
def sample_data(sample_document) -> dict:
    return sample_document.project.model_dump(mode="json")


def build_project(
    tmp_path: Path,
    *,
    scenes: list[dict] | None = None,
    assets: list[dict] | None = None,
    name: str = "test-project",
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    duration_ms: int = 10_000,
    write_visuals: bool = True,
    visual_content: str = SAMPLE_SVG,
) -> tuple[Path, dict]:
    """Create a project document (and optionally its visual files)."""

    scenes = scenes or []
    data = {
        "version": "1.0",
        "project": {
            "name": name,
            "width": width,
            "height": height,
            "fps": fps,
            "duration_ms": duration_ms,
        },
        "assets": assets or [],
        "scenes": scenes,
    }
    project_file = tmp_path / "project.json"
    project_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if write_visuals:
        for scene in scenes:
            visual = scene["visual"]["file"]
            path = tmp_path / visual
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(visual_content, encoding="utf-8")
    return project_file, data


def scene_data(
    scene_id: str = "scene_01",
    *,
    start_ms: int = 0,
    duration_ms: int = 10_000,
    visual: str = "scene_01.svg",
) -> dict:
    return {
        "id": scene_id,
        "start_ms": start_ms,
        "duration_ms": duration_ms,
        "visual": {"file": visual},
        "animations": [],
        "audio_events": [],
        "subtitles": [],
    }


def audio_event_data(event_id: str = "voice_01", **overrides) -> dict:
    event = {
        "id": event_id,
        "kind": "tts",
        "start_ms": 100,
        "duration_ms": 500,
        "text": "Hello from the timeline.",
        "gain_db": 0.0,
    }
    event.update(overrides)
    return event


def subtitle_data(subtitle_id: str = "sub_01", **overrides) -> dict:
    subtitle = {
        "id": subtitle_id,
        "start_ms": 100,
        "end_ms": 1_000,
        "text": "A caption",
    }
    subtitle.update(overrides)
    return subtitle


def animation_data(animation_id: str = "anim_01", **overrides) -> dict:
    animation = {
        "id": animation_id,
        "target": "car",
        "property": "transform",
        "keyframes": [{"time_ms": 0, "value": "translateX(0px)"}],
    }
    animation.update(overrides)
    return animation
