"""Project initialization."""

from __future__ import annotations

from pathlib import Path

from engine.core.document import ProjectDocument
from engine.core.schema import Project


class ProjectExistsError(Exception):
    code = "PROJECT_EXISTS"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class ProjectInitError(Exception):
    code = "PROJECT_INIT_FAILED"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class ProjectInitializer:
    """Create a new, empty Phase 1 project.

    A project is a directory containing ``project.json`` and an ``assets/``
    directory.  Initialization never overwrites an existing project.
    """

    @classmethod
    def create(
        cls,
        path: str | Path,
        *,
        name: str | None = None,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        duration_ms: int = 10_000,
    ) -> ProjectDocument:
        candidate = Path(path).expanduser()
        if candidate.exists() and not candidate.is_dir():
            raise ProjectExistsError(f"project path exists and is not a directory: {candidate}")

        project_file = candidate / "project.json"
        if project_file.exists():
            raise ProjectExistsError(f"project already exists: {candidate}")

        try:
            candidate.mkdir(parents=True, exist_ok=True)
            (candidate / "assets").mkdir(exist_ok=True)
            project_name = name or candidate.resolve().name or "untitled"
            project = Project(
                version="1.0",
                project={
                    "name": project_name,
                    "width": width,
                    "height": height,
                    "fps": fps,
                    "duration_ms": duration_ms,
                },
                assets=[],
                scenes=[],
            )
            document = ProjectDocument(path=project_file.resolve(), project=project)
            document.save()
        except ProjectExistsError:
            raise
        except (OSError, ValueError) as exc:
            raise ProjectInitError(f"could not initialize project at {candidate}: {exc}") from exc

        return document


__all__ = ["ProjectExistsError", "ProjectInitializer", "ProjectInitError"]
