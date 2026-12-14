from __future__ import annotations

import os
from pathlib import Path

import pytest

from engine.core.document import (
    InvalidProjectFileError,
    ProjectDocument,
    ProjectNotFoundError,
    ProjectUnreadableError,
)
from engine.core.project import ProjectExistsError, ProjectInitializer
from engine.validation.project_validator import ProjectValidator

from .conftest import REPO_ROOT, SAMPLE_PROJECT, build_project, scene_data


def test_init_creates_a_valid_project(tmp_path: Path) -> None:
    target = tmp_path / "new-project"
    document = ProjectInitializer.create(
        target,
        name="demo",
        width=1280,
        height=720,
        fps=24,
        duration_ms=4_000,
    )

    assert document.path == (target / "project.json").resolve()
    assert (target / "assets").is_dir()
    assert document.project.version == "1.0"
    assert document.project.project.name == "demo"
    assert document.project.project.width == 1280
    assert document.project.project.height == 720
    assert document.project.project.fps == 24
    assert document.project.project.duration_ms == 4_000
    assert document.project.scenes == []

    loaded = ProjectDocument.load(target)
    report = ProjectValidator(target).validate(loaded.project)
    assert report.valid


def test_init_uses_directory_name_by_default(tmp_path: Path) -> None:
    target = tmp_path / "named-project"
    document = ProjectInitializer.create(target)
    assert document.project.project.name == "named-project"


def test_init_refuses_to_overwrite_an_existing_project(tmp_path: Path) -> None:
    target = tmp_path / "existing"
    ProjectInitializer.create(target, name="original")
    before = (target / "project.json").read_text(encoding="utf-8")

    with pytest.raises(ProjectExistsError):
        ProjectInitializer.create(target, name="replacement")

    assert (target / "project.json").read_text(encoding="utf-8") == before


def test_init_refuses_an_existing_file_path(tmp_path: Path) -> None:
    target = tmp_path / "not-a-directory"
    target.write_text("file", encoding="utf-8")
    with pytest.raises(ProjectExistsError):
        ProjectInitializer.create(target)


def test_init_refuses_a_directory_with_project_json(tmp_path: Path) -> None:
    target = tmp_path / "existing"
    target.mkdir()
    (target / "project.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ProjectExistsError):
        ProjectInitializer.create(target)


def test_load_missing_project(tmp_path: Path) -> None:
    with pytest.raises(ProjectNotFoundError):
        ProjectDocument.load(tmp_path / "missing")


def test_load_invalid_json(tmp_path: Path) -> None:
    project_file = tmp_path / "project.json"
    project_file.write_text("not json", encoding="utf-8")
    with pytest.raises(InvalidProjectFileError) as caught:
        ProjectDocument.load(project_file)
    assert caught.value.code == "INVALID_JSON"


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root can read a chmod 000 file",
)
def test_load_unreadable_project(tmp_path: Path) -> None:
    project_file = tmp_path / "project.json"
    project_file.write_text("{}", encoding="utf-8")
    project_file.chmod(0)
    try:
        with pytest.raises(ProjectUnreadableError):
            ProjectDocument.load(project_file)
    finally:
        project_file.chmod(0o644)


def test_load_accepts_a_json_file_path() -> None:
    document = ProjectDocument.load(SAMPLE_PROJECT / "project.json")
    assert document.root == SAMPLE_PROJECT
    assert document.project.project.name == "neon-city-demo"


def test_save_round_trip_is_stable(tmp_path: Path) -> None:
    source = ProjectDocument.load(SAMPLE_PROJECT)
    destination = tmp_path / "saved" / "project.json"
    document = ProjectDocument(path=destination, project=source.project)
    document.save()
    loaded = ProjectDocument.load(destination)
    assert loaded.project.model_dump(mode="json") == source.project.model_dump(mode="json")
    assert loaded.path == destination.resolve()


def test_empty_project_is_valid(tmp_path: Path) -> None:
    project_file, _ = build_project(tmp_path)
    document = ProjectDocument.load(project_file)
    report = ProjectValidator(document.root).validate(document.project)
    assert report.valid
    assert report.errors == []


def test_build_project_writes_default_visual(tmp_path: Path) -> None:
    project_file, data = build_project(tmp_path, scenes=[scene_data()])
    assert (tmp_path / "scene_01.svg").is_file()
    document = ProjectDocument.load(project_file)
    assert document.project.scenes[0].visual.file == "scene_01.svg"


def test_repo_sample_is_inside_expected_directory() -> None:
    assert (REPO_ROOT / "projects" / "demo" / "project.json").is_file()
    assert (SAMPLE_PROJECT / "scene_01.svg").is_file()
