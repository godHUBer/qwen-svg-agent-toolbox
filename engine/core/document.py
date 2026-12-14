"""Load, save and represent a project document on disk."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from engine.core.schema import Project
from engine.validation.schema_validator import SchemaValidator


class ProjectDocumentError(Exception):
    """Base class for project-document I/O errors."""

    code = "PROJECT_DOCUMENT_ERROR"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class ProjectNotFoundError(ProjectDocumentError):
    code = "PROJECT_NOT_FOUND"


class ProjectUnreadableError(ProjectDocumentError):
    code = "PROJECT_UNREADABLE"


class InvalidProjectFileError(ProjectDocumentError):
    code = "INVALID_JSON"


@dataclass
class ProjectDocument:
    """A loaded project document and its canonical ``project.json`` path."""

    path: Path
    project: Project

    @classmethod
    def load(cls, path: str | Path) -> "ProjectDocument":
        candidate = Path(path).expanduser()
        if candidate.is_dir():
            project_file = candidate / "project.json"
        else:
            project_file = candidate

        if not project_file.exists():
            raise ProjectNotFoundError(f"project file not found: {project_file}")
        project_file = project_file.resolve()
        if not project_file.is_file():
            raise ProjectNotFoundError(f"project file not found: {project_file}")

        try:
            text = project_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise ProjectUnreadableError(f"cannot read project file: {project_file}") from exc

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise InvalidProjectFileError(
                f"project file is not valid JSON: {project_file} "
                f"(line {exc.lineno}, column {exc.colno})"
            ) from exc

        project = SchemaValidator().validate(data)
        return cls(path=project_file, project=project)

    @property
    def root(self) -> Path:
        return self.path.parent

    def save(self) -> None:
        """Atomically write the project document as deterministic JSON."""

        payload = self.project.model_dump(mode="json")
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        self.root.mkdir(parents=True, exist_ok=True)

        fd, temporary_name = tempfile.mkstemp(
            dir=self.root, prefix=".project-", suffix=".json.tmp"
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise


__all__ = [
    "InvalidProjectFileError",
    "ProjectDocument",
    "ProjectDocumentError",
    "ProjectNotFoundError",
    "ProjectUnreadableError",
]
