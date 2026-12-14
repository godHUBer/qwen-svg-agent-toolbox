from __future__ import annotations

from pathlib import Path

from engine.core.document import ProjectDocument
from engine.core.timeline import Timeline

from .conftest import audio_event_data, build_project, scene_data, subtitle_data


def _timeline(tmp_path: Path, *, duration_ms: int = 10_000, fps: int = 30) -> Timeline:
    project_file, _ = build_project(
        tmp_path,
        duration_ms=duration_ms,
        fps=fps,
        scenes=[
            scene_data("scene_01", start_ms=0, duration_ms=5_000),
            scene_data("scene_02", start_ms=5_000, duration_ms=5_000),
        ],
    )
    return Timeline(ProjectDocument.load(project_file).project)


def test_frame_count_uses_ceil_for_partial_frames(tmp_path: Path) -> None:
    timeline = _timeline(tmp_path, duration_ms=1_001, fps=30)
    assert timeline.frame_count == 31
    assert timeline.duration_frames == 31


def test_scene_frame_spans_are_integer_and_half_open(tmp_path: Path) -> None:
    timeline = _timeline(tmp_path)
    first = timeline.scene_frame_span(timeline.scenes[0])
    second = timeline.scene_frame_span(timeline.scenes[1])

    assert (first.start_ms, first.end_ms) == (0, 5_000)
    assert (first.start_frame, first.end_frame) == (0, 150)
    assert (second.start_frame, second.end_frame) == (150, 300)
    assert first.duration_frames == 150


def test_scene_at_uses_half_open_boundaries(tmp_path: Path) -> None:
    timeline = _timeline(tmp_path)
    assert timeline.scene_at(0).id == "scene_01"
    assert timeline.scene_at(4_999).id == "scene_01"
    assert timeline.scene_at(5_000).id == "scene_02"
    assert timeline.scene_at(9_999).id == "scene_02"
    assert timeline.scene_at(10_000) is None
    assert timeline.scene_at(-1) is None


def test_scene_at_returns_none_in_a_gap(tmp_path: Path) -> None:
    project_file, _ = build_project(
        tmp_path,
        scenes=[
            scene_data("scene_01", start_ms=0, duration_ms=4_000),
            scene_data("scene_02", start_ms=6_000, duration_ms=4_000),
        ],
    )
    timeline = Timeline(ProjectDocument.load(project_file).project)
    assert timeline.scene_at(5_000) is None


def test_integer_frame_conversion_helpers(tmp_path: Path) -> None:
    timeline = _timeline(tmp_path)
    assert timeline.ms_to_frame(16) == 0
    assert timeline.ms_to_frame(33) == 0
    assert timeline.ms_to_frame(34) == 1
    assert timeline.ms_to_frame(1_000) == 30
    assert timeline.frame_to_ms(1) == 33
    assert timeline.frame_to_ms(359) == 11_966


def test_media_events_use_absolute_timestamps(tmp_path: Path) -> None:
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
    timeline = Timeline(ProjectDocument.load(project_file).project)
    events = timeline.media_events()

    assert [(event.kind, event.start_ms, event.end_ms) for event in events] == [
        ("audio", 5_100, 5_300),
        ("subtitle", 5_200, 5_800),
    ]
    assert events[0].scene_id == "scene_02"
    assert events[0].payload.kind == "tts"


def test_very_short_scene_still_has_one_frame(tmp_path: Path) -> None:
    project_file, _ = build_project(
        tmp_path,
        scenes=[scene_data(duration_ms=1)],
    )
    timeline = Timeline(ProjectDocument.load(project_file).project)
    span = timeline.scene_frame_span(timeline.scenes[0])
    assert span.duration_frames == 1
    assert (span.start_frame, span.end_frame) == (0, 1)
