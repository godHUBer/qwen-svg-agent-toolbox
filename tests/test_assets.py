from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engine.core.assets import (
    AssetError,
    AssetExistsError,
    AssetManager,
    InvalidAssetIdError,
)
from engine.core.document import ProjectDocument
from engine.validation.project_validator import ProjectValidator

from .conftest import build_project


def _document(tmp_path: Path) -> ProjectDocument:
    project_file, _ = build_project(tmp_path)
    return ProjectDocument.load(project_file)


def _source(tmp_path: Path, name: str, content: str = "asset bytes") -> Path:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_add_asset_copies_file_and_records_content(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "note.txt", "hello asset")

    asset = AssetManager(document).add(source)

    assert asset.id == "note"
    assert asset.path == "assets/note/note.txt"
    assert asset.kind == "other"
    assert asset.mime_type == "text/plain"
    assert asset.bytes == len(b"hello asset")
    assert asset.sha256 == hashlib.sha256(b"hello asset").hexdigest()
    destination = tmp_path / asset.path
    assert destination.is_file()
    assert destination.read_text(encoding="utf-8") == "hello asset"
    assert document.project.assets == [asset]


def test_add_audio_asset_infers_audio_kind(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "effect.wav", "not-a-real-wav-but-good-enough")

    asset = AssetManager(document).add(source)

    assert asset.id == "effect"
    assert asset.kind == "audio"
    assert asset.mime_type.startswith("audio/")


def test_add_asset_accepts_explicit_id_kind_metadata_and_mime(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "logo.bin", "logo")

    asset = AssetManager(document).add(
        source,
        asset_id="brand-logo",
        kind="image",
        metadata={"license": "CC0-1.0"},
        mime_type="image/png",
    )

    assert asset.id == "brand-logo"
    assert asset.kind == "image"
    assert asset.mime_type == "image/png"
    assert asset.metadata == {"license": "CC0-1.0"}
    assert asset.path == "assets/brand-logo/logo.bin"


def test_generated_ids_get_a_numeric_suffix_on_collision(tmp_path: Path) -> None:
    document = _document(tmp_path)
    first = _source(tmp_path, "one/report.txt", "first")
    second = _source(tmp_path, "two/report.txt", "second")

    first_asset = AssetManager(document).add(first)
    second_asset = AssetManager(document).add(second)

    assert first_asset.id == "report"
    assert second_asset.id == "report-2"
    assert (tmp_path / first_asset.path).is_file()
    assert (tmp_path / second_asset.path).is_file()


def test_duplicate_id_is_rejected_without_overwriting(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "note.txt", "original")
    first = AssetManager(document).add(source, asset_id="note")

    with pytest.raises(AssetExistsError):
        AssetManager(document).add(source, asset_id="note")

    assert (tmp_path / first.path).read_text(encoding="utf-8") == "original"


def test_invalid_explicit_id_is_rejected(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "note.txt")
    with pytest.raises(InvalidAssetIdError):
        AssetManager(document).add(source, asset_id="../escape")


def test_missing_source_is_rejected(tmp_path: Path) -> None:
    document = _document(tmp_path)
    with pytest.raises(AssetError):
        AssetManager(document).add(tmp_path / "missing.bin")


def test_metadata_must_be_a_json_object(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "note.txt")
    with pytest.raises(AssetError):
        AssetManager(document).add(source, metadata=["not", "an", "object"])


def test_metadata_must_be_json_serializable(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "note.txt")
    with pytest.raises(AssetError):
        AssetManager(document).add(source, metadata={"bad": object()})


def test_asset_directory_collision_is_rejected(tmp_path: Path) -> None:
    document = _document(tmp_path)
    source = _source(tmp_path, "note.txt")
    (tmp_path / "assets" / "taken").mkdir(parents=True)
    with pytest.raises(AssetExistsError):
        AssetManager(document).add(source, asset_id="taken")


def test_asset_list_is_sorted_by_id(tmp_path: Path) -> None:
    document = _document(tmp_path)
    manager = AssetManager(document)
    manager.add(_source(tmp_path, "z.txt"), asset_id="z")
    manager.add(_source(tmp_path, "a.txt"), asset_id="a")
    assert [asset.id for asset in manager.list_assets()] == ["a", "z"]


def test_asset_hash_mismatch_is_reported(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    document = ProjectDocument.load(project_file)
    source = _source(tmp_path, "note.txt", "original")
    asset = AssetManager(document).add(source)
    destination = tmp_path / asset.path
    destination.write_text("tampered", encoding="utf-8")

    report = ProjectValidator(document.root).validate(document.project)

    codes = {issue.code for issue in report.errors}
    assert "ASSET_HASH_MISMATCH" in codes
    assert not report.valid


def test_asset_size_mismatch_is_reported(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    document = ProjectDocument.load(project_file)
    source = _source(tmp_path, "note.txt", "original")
    asset = AssetManager(document).add(source)
    destination = tmp_path / asset.path
    destination.write_text("original plus more bytes", encoding="utf-8")

    report = ProjectValidator(document.root).validate(document.project)

    codes = {issue.code for issue in report.errors}
    assert "ASSET_SIZE_MISMATCH" in codes
    assert not report.valid


def test_missing_asset_file_is_reported(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    document = ProjectDocument.load(project_file)
    source = _source(tmp_path, "note.txt")
    asset = AssetManager(document).add(source)
    (tmp_path / asset.path).unlink()

    report = ProjectValidator(document.root).validate(document.project)

    assert any(issue.code == "MISSING_ASSET" for issue in report.errors)


def test_symlinked_asset_outside_project_is_rejected(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    outside = tmp_path.parent / f"{tmp_path.name}-outside.txt"
    outside.write_text("outside", encoding="utf-8")
    link = tmp_path / "assets" / "link.txt"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside)

    data = {
        "version": "1.0",
        "project": {
            "name": "test",
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "duration_ms": 1_000,
        },
        "assets": [
            {
                "id": "link",
                "kind": "other",
                "path": "assets/link.txt",
                "mime_type": "text/plain",
                "bytes": 7,
                "sha256": hashlib.sha256(b"outside").hexdigest(),
            }
        ],
        "scenes": [],
    }
    project_file.write_text(json.dumps(data), encoding="utf-8")
    document = ProjectDocument.load(project_file)

    report = ProjectValidator(document.root).validate(document.project)

    assert any(issue.code == "PATH_ESCAPES_PROJECT" for issue in report.errors)

    outside.unlink(missing_ok=True)
