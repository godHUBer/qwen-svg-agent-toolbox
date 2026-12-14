from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from .conftest import (
    REPO_ROOT,
    SAMPLE_PROJECT,
    audio_event_data,
    build_project,
    scene_data,
    subtitle_data,
)


def run_cli(*args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing if existing else "")
    return subprocess.run(
        [sys.executable, "-m", "cli.main", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def json_payload(result: subprocess.CompletedProcess) -> dict:
    assert result.stdout, "command produced no stdout"
    return json.loads(result.stdout)


def test_init_validate_and_timeline_json(tmp_path: Path) -> None:
    target = tmp_path / "new-project"
    initialized = run_cli("init", "--project", str(target), "--name", "demo", "--duration", "5000", "--json")
    assert initialized.returncode == 0, initialized.stderr
    payload = json_payload(initialized)
    assert payload["status"] == "success"
    assert payload["operation"] == "init"
    assert payload["project"]["duration_ms"] == 5_000

    validated = run_cli("validate", "--project", str(target), "--json")
    assert validated.returncode == 0, validated.stderr
    validation = json_payload(validated)
    assert validation["valid"] is True
    assert validation["summary"]["scenes"] == 0

    timeline = run_cli("timeline", "--project", str(target), "--json")
    assert timeline.returncode == 0, timeline.stderr
    timeline_payload = json_payload(timeline)
    assert timeline_payload["project"]["frame_count"] == 150
    assert timeline_payload["scenes"] == []


def test_sample_project_validates_and_reports_timeline() -> None:
    validated = run_cli("validate", "--project", str(SAMPLE_PROJECT), "--json")
    assert validated.returncode == 0, validated.stderr
    payload = json_payload(validated)
    assert payload["valid"] is True
    assert payload["summary"] == {
        "assets": 0,
        "scenes": 1,
        "duration_ms": 12_000,
        "fps": 30,
    }

    timeline = run_cli("timeline", "--project", str(SAMPLE_PROJECT), "--json")
    assert timeline.returncode == 0, timeline.stderr
    timeline_payload = json_payload(timeline)
    assert timeline_payload["project"]["frame_count"] == 360
    assert timeline_payload["scenes"][0]["frame_end"] == 360


def test_validate_invalid_timeline_returns_structured_error(tmp_path: Path) -> None:
    project_file, _ = build_project(
        tmp_path,
        scenes=[scene_data(duration_ms=1_200)],
        duration_ms=1_000,
    )
    result = run_cli("validate", "--project", str(project_file), "--json")
    assert result.returncode == 1
    payload = json_payload(result)
    assert payload["status"] == "error"
    assert payload["error_code"] == "VALIDATION_FAILED"
    assert payload["valid"] is False
    assert any(issue["code"] == "SCENE_OUT_OF_BOUNDS" for issue in payload["errors"])
    assert "Traceback" not in result.stderr


def test_validate_schema_error_is_structured(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path, scenes=[], width=0)
    result = run_cli("validate", "--project", str(project_file), "--json")
    assert result.returncode == 1
    payload = json_payload(result)
    assert payload["error_code"] == "SCHEMA_VALIDATION_FAILED"
    assert payload["errors"][0]["path"] == "/project/width"
    assert "Traceback" not in result.stderr


def test_missing_project_returns_project_not_found(tmp_path: Path) -> None:
    result = run_cli("validate", "--project", str(tmp_path / "missing"), "--json")
    assert result.returncode == 1
    payload = json_payload(result)
    assert payload["error_code"] == "PROJECT_NOT_FOUND"


def test_asset_add_and_list_json(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    source = tmp_path / "note.txt"
    source.write_text("hello", encoding="utf-8")

    added = run_cli(
        "asset",
        "add",
        "--project",
        str(project_file),
        "--file",
        str(source),
        "--asset-id",
        "note",
        "--kind",
        "other",
        "--metadata",
        '{"license":"CC0-1.0"}',
        "--json",
    )
    assert added.returncode == 0, added.stderr
    payload = json_payload(added)
    assert payload["operation"] == "asset_add"
    assert payload["asset"]["id"] == "note"
    assert payload["asset"]["path"] == "assets/note/note.txt"
    assert payload["asset"]["metadata"] == {"license": "CC0-1.0"}

    listed = run_cli("asset", "list", "--project", str(project_file), "--json")
    assert listed.returncode == 0, listed.stderr
    listing = json_payload(listed)
    assert [asset["id"] for asset in listing["assets"]] == ["note"]

    validated = run_cli("validate", "--project", str(project_file), "--json")
    assert validated.returncode == 0, validated.stderr
    assert json_payload(validated)["valid"] is True


def test_asset_duplicate_id_returns_error(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    source = tmp_path / "note.txt"
    source.write_text("hello", encoding="utf-8")
    args = ["asset", "add", "--project", str(project_file), "--file", str(source), "--asset-id", "note"]
    first = run_cli(*args, "--json")
    assert first.returncode == 0
    second = run_cli(*args, "--json")
    assert second.returncode == 1
    assert json_payload(second)["error_code"] == "ASSET_EXISTS"


def test_invalid_metadata_returns_error(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    source = tmp_path / "note.txt"
    source.write_text("hello", encoding="utf-8")
    result = run_cli(
        "asset",
        "add",
        "--project",
        str(project_file),
        "--file",
        str(source),
        "--metadata",
        "not-json",
        "--json",
    )
    assert result.returncode == 1
    assert json_payload(result)["error_code"] == "INVALID_METADATA"


def test_init_refuses_to_overwrite(tmp_path: Path) -> None:
    target = tmp_path / "existing"
    first = run_cli("init", "--project", str(target), "--json")
    assert first.returncode == 0
    second = run_cli("init", "--project", str(target), "--json")
    assert second.returncode == 1
    assert json_payload(second)["error_code"] == "PROJECT_EXISTS"


def test_human_validate_output_is_not_json() -> None:
    result = run_cli("validate", "--project", str(SAMPLE_PROJECT))
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Valid project:")
    with pytest.raises(json.JSONDecodeError):
        json.loads(result.stdout)


def test_timeline_reports_absolute_media_events(tmp_path: Path) -> None:
    scene = scene_data("scene_02", start_ms=5_000, duration_ms=5_000)
    scene["audio_events"] = [
        audio_event_data("voice_01", start_ms=100, duration_ms=200)
    ]
    scene["subtitles"] = [subtitle_data("sub_01", start_ms=200, end_ms=800)]
    project_file, _ = build_project(
        tmp_path,
        scenes=[
            scene_data("scene_01", start_ms=0, duration_ms=5_000),
            scene,
        ],
    )
    result = run_cli("timeline", "--project", str(project_file), "--json")
    assert result.returncode == 0, result.stderr
    payload = json_payload(result)
    events = payload["media_events"]
    assert [(event["kind"], event["start_ms"], event["end_ms"]) for event in events] == [
        ("audio", 5_100, 5_300),
        ("subtitle", 5_200, 5_800),
    ]
    assert payload["scenes"][1]["frame_start"] == 150


def test_validate_gap_warning_still_succeeds(tmp_path: Path) -> None:
    project_file, _ = build_project(
        tmp_path,
        scenes=[
            scene_data("scene_01", start_ms=0, duration_ms=4_000),
            scene_data("scene_02", start_ms=6_000, duration_ms=4_000),
        ],
    )
    result = run_cli("validate", "--project", str(project_file), "--json")
    assert result.returncode == 0, result.stderr
    payload = json_payload(result)
    assert payload["valid"] is True
    assert any(issue["code"] == "SCENE_GAP" for issue in payload["warnings"])
