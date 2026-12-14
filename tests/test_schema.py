from __future__ import annotations

import copy

import pytest
from jsonschema import Draft202012Validator

from engine.core.schema import Project, load_schema
from engine.validation.schema_validator import SchemaValidationError, SchemaValidator

from .conftest import animation_data, audio_event_data


def _assert_schema_error(data: dict, expected_path: str | None = None) -> ValidationIssue:
    with pytest.raises(SchemaValidationError) as caught:
        SchemaValidator().validate(data)
    assert caught.value.issues
    if expected_path is not None:
        assert any(issue.path == expected_path for issue in caught.value.issues)
    return caught.value.issues[0]


def test_committed_schemas_are_valid_json_schema() -> None:
    for name in ("project", "scene", "audio"):
        schema = load_schema(name)
        Draft202012Validator.check_schema(schema)
        assert schema["additionalProperties"] is False


def test_sample_project_passes_pydantic_and_json_schema(sample_data: dict) -> None:
    project = SchemaValidator().validate(copy.deepcopy(sample_data))
    assert project.project.name == "neon-city-demo"

    schema = load_schema("project")
    Draft202012Validator(schema).validate(copy.deepcopy(sample_data))


def test_project_schema_validates_standalone_scene(sample_data: dict) -> None:
    scene = copy.deepcopy(sample_data["scenes"][0])
    Draft202012Validator(load_schema("scene")).validate(scene)


def test_audio_event_schema_validates_standalone_event() -> None:
    event = audio_event_data()
    Draft202012Validator(load_schema("audio")).validate(event)


def test_missing_required_field_is_rejected(sample_data: dict) -> None:
    del sample_data["project"]["duration_ms"]
    _assert_schema_error(sample_data, "/project/duration_ms")


def test_extra_field_is_rejected(sample_data: dict) -> None:
    sample_data["unexpected"] = True
    _assert_schema_error(sample_data, "/unexpected")


def test_out_of_range_canvas_is_rejected(sample_data: dict) -> None:
    sample_data["project"]["width"] = 0
    _assert_schema_error(sample_data, "/project/width")


def test_unsupported_version_is_rejected(sample_data: dict) -> None:
    sample_data["version"] = "1.1"
    _assert_schema_error(sample_data)


def test_negative_scene_timing_is_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["start_ms"] = -1
    _assert_schema_error(sample_data, "/scenes/0/start_ms")


def test_zero_scene_duration_is_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["duration_ms"] = 0
    _assert_schema_error(sample_data, "/scenes/0/duration_ms")


def test_duplicate_scene_ids_are_rejected(sample_data: dict) -> None:
    sample_data["scenes"].append(copy.deepcopy(sample_data["scenes"][0]))
    _assert_schema_error(sample_data)


def test_duplicate_asset_ids_are_rejected(sample_data: dict) -> None:
    sample_data["assets"] = [
        {
            "id": "asset-01",
            "kind": "image",
            "path": "assets/a.svg",
            "mime_type": "image/svg+xml",
            "bytes": 1,
            "sha256": "0" * 64,
        }
    ]
    sample_data["assets"].append(copy.deepcopy(sample_data["assets"][0]))
    _assert_schema_error(sample_data)


def test_subtitle_must_end_after_it_starts(sample_data: dict) -> None:
    sample_data["scenes"][0]["subtitles"] = [
        {"id": "sub_01", "start_ms": 1000, "end_ms": 1000, "text": "same"}
    ]
    _assert_schema_error(sample_data, "/scenes/0/subtitles/0")


def test_duplicate_subtitle_ids_are_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["subtitles"] = [
        {"id": "sub_01", "start_ms": 0, "end_ms": 100, "text": "one"},
        {"id": "sub_01", "start_ms": 100, "end_ms": 200, "text": "two"},
    ]
    _assert_schema_error(sample_data)


def test_audio_event_cannot_have_two_sources(sample_data: dict) -> None:
    sample_data["scenes"][0]["audio_events"] = [
        audio_event_data(
            asset_id="voice",
            code_file="audio/voice.code-audio",
        )
    ]
    _assert_schema_error(sample_data)


def test_sfx_requires_an_asset(sample_data: dict) -> None:
    sample_data["scenes"][0]["audio_events"] = [
        audio_event_data(kind="sfx", text=None)
    ]
    _assert_schema_error(sample_data, "/scenes/0/audio_events/0")


def test_code_audio_requires_a_code_file(sample_data: dict) -> None:
    sample_data["scenes"][0]["audio_events"] = [
        audio_event_data(kind="code_audio", text=None)
    ]
    _assert_schema_error(sample_data)


def test_path_traversal_is_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["visual"]["file"] = "../outside.svg"
    _assert_schema_error(sample_data, "/scenes/0/visual/file")


def test_absolute_visual_path_is_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["visual"]["file"] = "/tmp/scene.svg"
    _assert_schema_error(sample_data, "/scenes/0/visual/file")


def test_windows_separator_is_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["visual"]["file"] = "sub\\scene.svg"
    _assert_schema_error(sample_data, "/scenes/0/visual/file")


def test_visual_must_be_svg(sample_data: dict) -> None:
    sample_data["scenes"][0]["visual"]["file"] = "scene.png"
    _assert_schema_error(sample_data, "/scenes/0/visual/file")


def test_asset_path_traversal_is_rejected(sample_data: dict) -> None:
    sample_data["assets"] = [
        {
            "id": "asset-01",
            "kind": "image",
            "path": "../asset.png",
            "mime_type": "image/png",
            "bytes": 1,
            "sha256": "0" * 64,
        }
    ]
    _assert_schema_error(sample_data, "/assets/0/path")


def test_asset_sha256_must_be_lowercase_hex(sample_data: dict) -> None:
    sample_data["assets"] = [
        {
            "id": "asset-01",
            "kind": "image",
            "path": "assets/a.png",
            "mime_type": "image/png",
            "bytes": 1,
            "sha256": "ABC",
        }
    ]
    _assert_schema_error(sample_data, "/assets/0/sha256")


def test_invalid_mime_type_is_rejected(sample_data: dict) -> None:
    sample_data["assets"] = [
        {
            "id": "asset-01",
            "kind": "image",
            "path": "assets/a.png",
            "mime_type": "not-a-mime",
            "bytes": 1,
            "sha256": "0" * 64,
        }
    ]
    _assert_schema_error(sample_data, "/assets/0/mime_type")


def test_duplicate_animation_ids_are_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["animations"] = [
        animation_data("anim_01"),
        animation_data("anim_01"),
    ]
    _assert_schema_error(sample_data)


def test_empty_keyframe_list_is_rejected(sample_data: dict) -> None:
    sample_data["scenes"][0]["animations"] = [
        animation_data(keyframes=[])
    ]
    _assert_schema_error(sample_data, "/scenes/0/animations/0/keyframes")


def test_asset_metadata_accepts_nested_json(sample_data: dict) -> None:
    sample_data["assets"] = [
        {
            "id": "asset-01",
            "kind": "image",
            "path": "assets/a.svg",
            "mime_type": "image/svg+xml",
            "bytes": 1,
            "sha256": "0" * 64,
            "metadata": {
                "tags": ["illustration", {"source": "manual"}],
                "license": None,
            },
        }
    ]
    project = SchemaValidator().validate(sample_data)
    assert project.assets[0].metadata == {
        "tags": ["illustration", {"source": "manual"}],
        "license": None,
    }


def test_project_round_trip_is_stable(sample_data: dict) -> None:
    project = Project.model_validate(copy.deepcopy(sample_data))
    assert project.model_dump(mode="json") == sample_data
