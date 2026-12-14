"""Versioned document models for the SVG multimodal engine.

The models in this module are the typed contract for the Phase 1 project
document.  They deliberately contain no renderer, audio codec or model-provider
logic.  Timing fields are integer milliseconds; frame conversion lives in
``engine.core.timeline`` so that documents remain renderer-independent.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

DOCUMENT_VERSION = "1.0"

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MIME_RE = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+/[!#$%&'*+.^_`|~0-9A-Za-z-]+$")


def validate_id(value: str) -> str:
    """Validate an identifier that is safe to use as a stable object key."""

    if not _ID_RE.fullmatch(value):
        raise ValueError(
            "id must start with a letter or digit and contain only letters, "
            "digits, underscores or hyphens"
        )
    return value


def validate_relative_path(value: str, *, svg_only: bool = False) -> str:
    """Validate a POSIX-style path relative to the project root.

    Paths are intentionally strict: absolute paths, Windows separators, empty
    segments, ``.`` segments and ``..`` segments are rejected.  This keeps
    every referenced file inside the project directory and makes the document
    portable across operating systems.
    """

    if not value:
        raise ValueError("path must not be empty")
    if value != value.strip():
        raise ValueError("path must not start or end with whitespace")
    if "\x00" in value or "\\" in value:
        raise ValueError("path must use forward slashes and contain no NUL byte")
    if "//" in value:
        raise ValueError("path must not contain empty segments")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("path must be relative and must not contain '.' or '..' segments")
    if PurePosixPath(value).is_absolute():
        raise ValueError("path must be relative to the project root")
    if svg_only and not value.lower().endswith(".svg"):
        raise ValueError("visual file must have a .svg extension")
    return value


def _validate_control_free(value: str) -> str:
    if any(unicodedata.category(ch) == "Cc" for ch in value):
        raise ValueError("value must not contain control characters")
    return value


def _ensure_unique(ids: list[str], label: str) -> None:
    seen: set[str] = set()
    duplicates: list[str] = []
    for item_id in ids:
        if item_id in seen and item_id not in duplicates:
            duplicates.append(item_id)
        seen.add(item_id)
    if duplicates:
        raise ValueError(f"{label} contains duplicate ids: {', '.join(duplicates)}")


class ProjectMetadata(BaseModel):
    """Canvas, timing and project identity metadata."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    width: int = Field(ge=1, le=16384)
    height: int = Field(ge=1, le=16384)
    fps: int = Field(ge=1, le=240)
    duration_ms: int = Field(gt=0)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return _validate_control_free(value)


class Asset(BaseModel):
    """A file registered with the project.

    ``path`` is relative to the project root.  ``bytes`` and ``sha256`` are
    content metadata used by validation; they are not trusted until the file is
    re-hashed.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["image", "audio", "font", "video", "other"]
    path: str
    mime_type: str = Field(min_length=1, max_length=255)
    bytes: int = Field(gt=0)
    sha256: str = Field(pattern=_SHA256_RE.pattern)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    license: str | None = Field(default=None, max_length=500)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _validate_asset_id(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("path")
    @classmethod
    def _validate_asset_path(cls, value: str) -> str:
        return validate_relative_path(value)

    @field_validator("mime_type")
    @classmethod
    def _validate_mime_type(cls, value: str) -> str:
        if not _MIME_RE.fullmatch(value):
            raise ValueError("mime_type must be a valid MIME type such as 'image/svg+xml'")
        return value


class Keyframe(BaseModel):
    """One keyframe on an animation track.

    ``time_ms`` is relative to the start of the containing scene.  ``value`` is
    intentionally a JSON scalar: transforms are strings, opacity is a number
    and visibility is a keyword.  The renderer in Phase 3 owns parsing and
    sanitising those values; Phase 1 only validates their shape.
    """

    model_config = ConfigDict(extra="forbid")

    time_ms: int = Field(ge=0)
    value: str | int | float | bool
    easing: Literal["linear", "ease", "ease-in", "ease-out", "ease-in-out"] | None = None


class Animation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    target: str
    property: Literal["transform", "opacity", "visibility", "clip_path"]
    keyframes: list[Keyframe] = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("target")
    @classmethod
    def _validate_target(cls, value: str) -> str:
        # The renderer resolves this as '#<target>' inside the scene SVG.
        return validate_id(value)


class AudioEvent(BaseModel):
    """One audio cue on a scene timeline.

    ``start_ms`` is relative to the scene start.  TTS, imported sound effects,
    music and CodeAudio events share this envelope; the codec and provider
    adapters are separate concerns and are not implemented in Phase 1.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["tts", "sfx", "music", "code_audio"]
    start_ms: int = Field(ge=0)
    duration_ms: int = Field(gt=0)
    asset_id: str | None = None
    code_file: str | None = None
    text: str | None = None
    gain_db: float = Field(default=0.0, ge=-120.0, le=24.0)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("asset_id")
    @classmethod
    def _validate_asset_reference(cls, value: str | None) -> str | None:
        return validate_id(value) if value is not None else None

    @field_validator("code_file")
    @classmethod
    def _validate_code_file(cls, value: str | None) -> str | None:
        return validate_relative_path(value) if value is not None else None

    @model_validator(mode="after")
    def _validate_source(self) -> "AudioEvent":
        if self.asset_id is not None and self.code_file is not None:
            raise ValueError("asset_id and code_file cannot both be set")
        if self.kind == "code_audio" and self.code_file is None:
            raise ValueError("code_audio events require a code_file")
        if self.kind in {"sfx", "music"} and self.asset_id is None:
            raise ValueError(f"{self.kind} events require an asset_id")
        return self


class Subtitle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return validate_id(value)

    @model_validator(mode="after")
    def _validate_interval(self) -> "Subtitle":
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be greater than start_ms")
        return self


class Visual(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    description: str | None = Field(default=None, max_length=500)

    @field_validator("file")
    @classmethod
    def _validate_file(cls, value: str) -> str:
        return validate_relative_path(value, svg_only=True)


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    start_ms: int = Field(ge=0)
    duration_ms: int = Field(gt=0)
    visual: Visual
    animations: list[Animation] = Field(default_factory=list)
    audio_events: list[AudioEvent] = Field(default_factory=list)
    subtitles: list[Subtitle] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        return validate_id(value)

    @model_validator(mode="after")
    def _validate_ids(self) -> "Scene":
        _ensure_unique([animation.id for animation in self.animations], "animations")
        _ensure_unique([event.id for event in self.audio_events], "audio_events")
        _ensure_unique([subtitle.id for subtitle in self.subtitles], "subtitles")
        return self


class Project(BaseModel):
    """The shared source of truth for a Phase 1 project."""

    model_config = ConfigDict(extra="forbid")

    version: Literal["1.0"]
    project: ProjectMetadata
    assets: list[Asset] = Field(default_factory=list)
    scenes: list[Scene] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_ids(self) -> "Project":
        _ensure_unique([asset.id for asset in self.assets], "assets")
        _ensure_unique([scene.id for scene in self.scenes], "scenes")
        return self


SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "schemas"
SCHEMA_FILES = {
    "project": SCHEMAS_DIR / "project.schema.json",
    "scene": SCHEMAS_DIR / "scene.schema.json",
    "audio": SCHEMAS_DIR / "audio.schema.json",
}


def load_schema(name: str) -> dict:
    """Load a committed JSON Schema by short name."""

    if name not in SCHEMA_FILES:
        raise ValueError(f"unknown schema: {name}")
    with SCHEMA_FILES[name].open("r", encoding="utf-8") as handle:
        return json.load(handle)


__all__ = [
    "Animation",
    "Asset",
    "DOCUMENT_VERSION",
    "Keyframe",
    "Project",
    "ProjectMetadata",
    "Scene",
    "Subtitle",
    "Visual",
    "AudioEvent",
    "load_schema",
    "validate_id",
    "validate_relative_path",
]
