from __future__ import annotations

import hashlib
import json
from pathlib import Path

from engine.core.document import ProjectDocument
from engine.validation.project_validator import ProjectValidator

from .conftest import (
    SAMPLE_SVG,
    animation_data,
    audio_event_data,
    build_project,
    scene_data,
    subtitle_data,
)


def _report(
    tmp_path: Path,
    *,
    scenes: list[dict] | None = None,
    assets: list[dict] | None = None,
    duration_ms: int = 10_000,
    write_visuals: bool = True,
) -> tuple:
    project_file, _ = build_project(
        tmp_path,
        scenes=scenes,
        assets=assets,
        duration_ms=duration_ms,
        write_visuals=write_visuals,
    )
    document = ProjectDocument.load(project_file)
    return ProjectValidator(document.root).validate(document.project), document


def _asset(
    asset_id: str = "logo",
    *,
    kind: str = "image",
    content: str = "<svg xmlns='http://www.w3.org/2000/svg'/>",
    path: str | None = None,
) -> dict:
    return {
        "id": asset_id,
        "kind": kind,
        "path": path or f"assets/{asset_id}/asset.svg",
        "mime_type": "image/svg+xml" if kind == "image" else "audio/wav",
        "bytes": len(content.encode("utf-8")),
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
    }


def _write_asset(root: Path, asset: dict, content: str | None = None) -> None:
    path = root / asset["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if content is not None else "<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")


def test_sample_project_has_no_validation_errors() -> None:
    from engine.core.document import ProjectDocument

    from .conftest import SAMPLE_PROJECT

    document = ProjectDocument.load(SAMPLE_PROJECT)
    report = ProjectValidator(document.root).validate(document.project)
    assert report.valid
    assert report.errors == []


def test_empty_project_is_valid(tmp_path: Path) -> None:
    report, _ = _report(tmp_path, scenes=[])
    assert report.valid
    assert report.errors == []


def test_overlapping_scenes_are_rejected(tmp_path: Path) -> None:
    report, _ = _report(
        tmp_path,
        scenes=[
            scene_data("scene_01", start_ms=0, duration_ms=6_000),
            scene_data("scene_02", start_ms=5_000, duration_ms=5_000),
        ],
    )
    assert not report.valid
    assert any(issue.code == "SCENE_OVERLAP" for issue in report.errors)


def test_scene_out_of_bounds_is_rejected(tmp_path: Path) -> None:
    report, _ = _report(
        tmp_path,
        scenes=[scene_data(duration_ms=1_200)],
        duration_ms=1_000,
    )
    assert not report.valid
    assert any(issue.code == "SCENE_OUT_OF_BOUNDS" for issue in report.errors)


def test_scene_order_is_reported(tmp_path: Path) -> None:
    report, _ = _report(
        tmp_path,
        scenes=[
            scene_data("scene_01", start_ms=6_000, duration_ms=4_000),
            scene_data("scene_02", start_ms=0, duration_ms=4_000),
        ],
    )
    assert any(issue.code == "SCENE_ORDER" for issue in report.errors)


def test_gap_is_a_warning_not_an_error(tmp_path: Path) -> None:
    report, _ = _report(
        tmp_path,
        scenes=[
            scene_data("scene_01", start_ms=0, duration_ms=4_000),
            scene_data("scene_02", start_ms=6_000, duration_ms=4_000),
        ],
    )
    assert report.valid
    assert any(issue.code == "SCENE_GAP" for issue in report.warnings)


def test_missing_visual_is_rejected(tmp_path: Path) -> None:
    report, _ = _report(tmp_path, scenes=[scene_data()], write_visuals=False)
    assert any(issue.code == "MISSING_VISUAL" for issue in report.errors)


def test_malformed_svg_is_rejected(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path, scenes=[scene_data()])
    (tmp_path / "scene_01.svg").write_text("<svg><g></svg>", encoding="utf-8")
    document = ProjectDocument.load(project_file)
    report = ProjectValidator(document.root).validate(document.project)
    assert any(issue.code == "INVALID_VISUAL" for issue in report.errors)


def test_empty_svg_is_rejected(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path, scenes=[scene_data()])
    (tmp_path / "scene_01.svg").write_text("", encoding="utf-8")
    document = ProjectDocument.load(project_file)
    report = ProjectValidator(document.root).validate(document.project)
    assert any(issue.code == "EMPTY_VISUAL" for issue in report.errors)


def test_svg_root_must_be_svg(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path, scenes=[scene_data()])
    (tmp_path / "scene_01.svg").write_text("<html><body/></html>", encoding="utf-8")
    document = ProjectDocument.load(project_file)
    report = ProjectValidator(document.root).validate(document.project)
    assert any(issue.code == "INVALID_VISUAL" for issue in report.errors)


def test_visual_symlink_outside_project_is_rejected(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path, scenes=[scene_data()], write_visuals=False)
    outside = tmp_path.parent / f"{tmp_path.name}-outside.svg"
    outside.write_text(SAMPLE_SVG, encoding="utf-8")
    (tmp_path / "scene_01.svg").symlink_to(outside)
    document = ProjectDocument.load(project_file)
    report = ProjectValidator(document.root).validate(document.project)
    assert any(issue.code == "INVALID_PATH" for issue in report.errors)
    outside.unlink(missing_ok=True)


def test_audio_event_beyond_scene_is_rejected(tmp_path: Path) -> None:
    scene = scene_data(duration_ms=1_000)
    scene["audio_events"] = [
        audio_event_data("voice_01", start_ms=900, duration_ms=200)
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "AUDIO_OUT_OF_BOUNDS" for issue in report.errors)


def test_audio_event_unknown_asset_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["audio_events"] = [
        audio_event_data("voice_01", asset_id="missing", text=None)
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "UNKNOWN_ASSET" for issue in report.errors)


def test_audio_event_asset_kind_mismatch_is_rejected(tmp_path: Path) -> None:
    asset = _asset(kind="image")
    scene = scene_data()
    scene["audio_events"] = [
        audio_event_data("voice_01", kind="music", asset_id=asset["id"], text=None)
    ]
    project_file, _ = build_project(
        tmp_path, scenes=[scene], assets=[asset], write_visuals=True
    )
    _write_asset(tmp_path, asset)
    document = ProjectDocument.load(project_file)
    report = ProjectValidator(document.root).validate(document.project)
    assert any(issue.code == "ASSET_KIND_MISMATCH" for issue in report.errors)


def test_missing_code_audio_file_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["audio_events"] = [
        audio_event_data(
            "voice_01",
            kind="code_audio",
            text=None,
            code_file="audio/missing.code-audio",
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "MISSING_CODE_AUDIO_FILE" for issue in report.errors)


def test_subtitle_beyond_scene_is_rejected(tmp_path: Path) -> None:
    scene = scene_data(duration_ms=1_000)
    scene["subtitles"] = [subtitle_data("sub_01", start_ms=900, end_ms=1_100)]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "SUBTITLE_OUT_OF_BOUNDS" for issue in report.errors)


def test_blank_subtitle_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["subtitles"] = [subtitle_data("sub_01", text="   ")]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "EMPTY_SUBTITLE" for issue in report.errors)


def test_keyframe_order_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["animations"] = [
        animation_data(
            keyframes=[
                {"time_ms": 100, "value": "translateX(10px)"},
                {"time_ms": 0, "value": "translateX(0px)"},
            ]
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "KEYFRAME_ORDER" for issue in report.errors)


def test_duplicate_keyframe_time_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["animations"] = [
        animation_data(
            keyframes=[
                {"time_ms": 0, "value": "translateX(0px)"},
                {"time_ms": 0, "value": "translateX(10px)"},
            ]
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "DUPLICATE_KEYFRAME_TIME" for issue in report.errors)


def test_keyframe_beyond_scene_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["animations"] = [
        animation_data(
            keyframes=[
                {"time_ms": 0, "value": "translateX(0px)"},
                {"time_ms": 11_000, "value": "translateX(10px)"},
            ]
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "KEYFRAME_OUT_OF_BOUNDS" for issue in report.errors)


def test_invalid_opacity_keyframe_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["animations"] = [
        animation_data(
            property="opacity",
            keyframes=[
                {"time_ms": 0, "value": 0.2},
                {"time_ms": 1_000, "value": 1.5},
            ],
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "INVALID_KEYFRAME_VALUE" for issue in report.errors)


def test_invalid_visibility_keyframe_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["animations"] = [
        animation_data(
            property="visibility",
            keyframes=[{"time_ms": 0, "value": "sometimes"}],
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "INVALID_KEYFRAME_VALUE" for issue in report.errors)


def test_invalid_transform_keyframe_is_rejected(tmp_path: Path) -> None:
    scene = scene_data()
    scene["animations"] = [
        animation_data(
            property="transform",
            keyframes=[{"time_ms": 0, "value": 42}],
        )
    ]
    report, _ = _report(tmp_path, scenes=[scene])
    assert any(issue.code == "INVALID_KEYFRAME_VALUE" for issue in report.errors)
