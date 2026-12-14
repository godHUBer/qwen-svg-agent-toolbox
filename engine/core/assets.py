"""Asset registration and content hashing."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import shutil
from pathlib import Path, PurePosixPath

from engine.core.schema import Asset, validate_id


class AssetError(Exception):
    """Base class for asset-management errors."""

    code = "ASSET_ERROR"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class AssetExistsError(AssetError):
    code = "ASSET_EXISTS"


class AssetNotFoundError(AssetError):
    code = "ASSET_NOT_FOUND"


class InvalidAssetIdError(AssetError):
    code = "INVALID_ASSET_ID"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-").lower()
    if not slug:
        slug = "asset"
    if not slug[0].isalnum():
        slug = f"asset-{slug}"
    return slug


def _infer_kind(mime_type: str) -> str:
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("audio/"):
        return "audio"
    if mime_type.startswith("font/"):
        return "font"
    if mime_type.startswith("video/"):
        return "video"
    return "other"


class AssetManager:
    """Register files inside a project and record their content metadata."""

    def __init__(self, document):
        self.document = document

    def add(
        self,
        source: str | Path,
        *,
        asset_id: str | None = None,
        kind: str | None = None,
        metadata: dict | None = None,
        mime_type: str | None = None,
    ) -> Asset:
        source_path = Path(source).expanduser().resolve()
        if not source_path.is_file():
            raise AssetError(f"asset source is not a file: {source_path}")

        if metadata is not None:
            if not isinstance(metadata, dict):
                raise AssetError("metadata must be a JSON object")
            try:
                json.dumps(metadata, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise AssetError("metadata must be JSON-serializable") from exc
        metadata = metadata or {}

        if asset_id is None:
            base = _slugify(source_path.stem)
            asset_id = base
            counter = 2
            while self._id_is_taken(asset_id) or (self.document.root / "assets" / asset_id).exists():
                asset_id = f"{base}-{counter}"
                counter += 1
        else:
            try:
                validate_id(asset_id)
            except ValueError as exc:
                raise InvalidAssetIdError(str(exc)) from exc

        if self._id_is_taken(asset_id):
            raise AssetExistsError(f"asset id already exists: {asset_id}")

        destination_directory = self.document.root / "assets" / asset_id
        if destination_directory.exists():
            raise AssetExistsError(f"asset directory already exists: {destination_directory}")
        destination = destination_directory / source_path.name
        if destination.exists():
            raise AssetExistsError(f"asset destination already exists: {destination}")
        if source_path == destination.resolve():
            raise AssetError("asset source is already registered at that destination")

        try:
            destination_directory.mkdir(parents=True, exist_ok=False)
            shutil.copy2(source_path, destination)
        except OSError as exc:
            shutil.rmtree(destination_directory, ignore_errors=True)
            raise AssetError(f"could not copy asset: {exc}") from exc

        try:
            digest = _sha256_file(source_path)
            size = source_path.stat().st_size
            resolved_mime = mime_type or mimetypes.guess_type(source_path.name)[0] or "application/octet-stream"
            resolved_kind = kind or _infer_kind(resolved_mime)
            asset = Asset(
                id=asset_id,
                kind=resolved_kind,
                path=PurePosixPath("assets", asset_id, source_path.name).as_posix(),
                mime_type=resolved_mime,
                bytes=size,
                sha256=digest,
                metadata=metadata,
            )
            self.document.project.assets.append(asset)
            self.document.save()
        except (AssetError, ValueError) as exc:
            shutil.rmtree(destination_directory, ignore_errors=True)
            raise AssetError(f"could not register asset: {exc}") from exc
        except Exception:
            shutil.rmtree(destination_directory, ignore_errors=True)
            raise

        return asset

    def list_assets(self) -> list[Asset]:
        return sorted(self.document.project.assets, key=lambda asset: asset.id)

    def get(self, asset_id: str) -> Asset:
        for asset in self.document.project.assets:
            if asset.id == asset_id:
                return asset
        raise AssetNotFoundError(f"unknown asset id: {asset_id}")

    def _id_is_taken(self, asset_id: str) -> bool:
        return any(asset.id == asset_id for asset in self.document.project.assets)


__all__ = [
    "AssetError",
    "AssetExistsError",
    "AssetManager",
    "AssetNotFoundError",
    "InvalidAssetIdError",
]
