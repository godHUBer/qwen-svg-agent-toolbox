"""Semantic validation of a structurally valid project document.

Schema validation answers "does this JSON have the right shape?"  This module
answers the next questions: are scene intervals ordered and inside the project,
do audio cues fit their scenes, do referenced assets exist and match their
recorded hashes, and are the visual files parseable SVG documents?
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from lxml import etree

from engine.core.schema import Project, Scene

from .report import ValidationIssue, ValidationReport


class ProjectValidator:
    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve()

    def validate(self, project: Project) -> ValidationReport:
        report = ValidationReport()
        asset_by_id = {asset.id: asset for asset in project.assets}

        self._validate_assets(project, report)
        previous_start: int | None = None
        previous_end: int | None = None

        for index, scene in enumerate(project.scenes):
            scene_path = f"/scenes/{index}"
            self._validate_scene_timing(scene, project, scene_path, report)
            self._validate_visual(scene, scene_path, report)
            self._validate_audio_events(scene, scene_path, asset_by_id, report)
            self._validate_subtitles(scene, scene_path, report)
            self._validate_animations(scene, scene_path, report)

            if previous_start is not None and scene.start_ms < previous_start:
                report.add_error(
                    "SCENE_ORDER",
                    f"scene '{scene.id}' starts before scene '{project.scenes[index - 1].id}'",
                    f"{scene_path}/start_ms",
                )
            if previous_end is not None:
                if scene.start_ms < previous_end:
                    report.add_error(
                        "SCENE_OVERLAP",
                        (
                            f"scene '{scene.id}' starts at {scene.start_ms} ms, "
                            f"before previous scene ends at {previous_end} ms"
                        ),
                        f"{scene_path}/start_ms",
                    )
                elif scene.start_ms > previous_end:
                    report.add_warning(
                        "SCENE_GAP",
                        (
                            f"{scene.start_ms - previous_end} ms gap after previous scene; "
                            "the renderer must decide what to display"
                        ),
                        f"{scene_path}/start_ms",
                    )

            previous_start = scene.start_ms
            end_ms = scene.start_ms + scene.duration_ms
            if previous_end is None or end_ms > previous_end:
                previous_end = end_ms

        return report

    def _validate_scene_timing(
        self,
        scene: Scene,
        project: Project,
        scene_path: str,
        report: ValidationReport,
    ) -> None:
        duration_ms = project.project.duration_ms
        if scene.start_ms >= duration_ms:
            report.add_error(
                "SCENE_OUT_OF_BOUNDS",
                f"scene '{scene.id}' starts at {scene.start_ms} ms, outside the project duration",
                f"{scene_path}/start_ms",
            )
            return
        end_ms = scene.start_ms + scene.duration_ms
        if end_ms > duration_ms:
            report.add_error(
                "SCENE_OUT_OF_BOUNDS",
                f"scene '{scene.id}' ends at {end_ms} ms, beyond project duration {duration_ms} ms",
                f"{scene_path}/duration_ms",
            )

    def _validate_visual(
        self,
        scene: Scene,
        scene_path: str,
        report: ValidationReport,
    ) -> None:
        path = self._resolve(scene.visual.file)
        if path is None:
            report.add_error(
                "INVALID_PATH",
                f"visual path escapes the project root: {scene.visual.file}",
                f"{scene_path}/visual/file",
            )
            return
        if not path.is_file():
            report.add_error(
                "MISSING_VISUAL",
                f"visual file does not exist: {scene.visual.file}",
                f"{scene_path}/visual/file",
            )
            return

        try:
            if path.stat().st_size == 0:
                report.add_error(
                    "EMPTY_VISUAL",
                    f"visual file is empty: {scene.visual.file}",
                    f"{scene_path}/visual/file",
                )
                return
            parser = etree.XMLParser(
                resolve_entities=False,
                no_network=True,
                load_dtd=False,
                huge_tree=False,
            )
            tree = etree.parse(str(path), parser)
            root = tree.getroot()
            tag = root.tag if isinstance(root.tag, str) else ""
            local_name = etree.QName(tag).localname if tag else ""
            if local_name.lower() != "svg":
                report.add_error(
                    "INVALID_VISUAL",
                    f"visual file root element is <{local_name or 'unknown'}>, not <svg>",
                    f"{scene_path}/visual/file",
                )
        except (etree.LxmlError, OSError) as exc:
            report.add_error(
                "INVALID_VISUAL",
                f"visual file is not a well-formed SVG document: {exc}",
                f"{scene_path}/visual/file",
            )

    def _validate_assets(self, project: Project, report: ValidationReport) -> None:
        for index, asset in enumerate(project.assets):
            path = self._resolve(asset.path)
            asset_path = f"/assets/{index}"
            if path is None:
                report.add_error(
                    "PATH_ESCAPES_PROJECT",
                    f"asset path escapes the project root: {asset.path}",
                    f"{asset_path}/path",
                )
                continue
            if not path.exists():
                report.add_error(
                    "MISSING_ASSET",
                    f"asset file does not exist: {asset.path}",
                    f"{asset_path}/path",
                )
                continue
            if not path.is_file():
                report.add_error(
                    "ASSET_NOT_FILE",
                    f"asset path is not a file: {asset.path}",
                    f"{asset_path}/path",
                )
                continue

            try:
                size = path.stat().st_size
                digest = self._sha256(path)
            except OSError as exc:
                report.add_error(
                    "ASSET_UNREADABLE",
                    f"could not read asset file: {exc}",
                    f"{asset_path}/path",
                )
                continue

            if size != asset.bytes:
                report.add_error(
                    "ASSET_SIZE_MISMATCH",
                    f"recorded {asset.bytes} bytes, file has {size} bytes",
                    f"{asset_path}/bytes",
                )
            if digest != asset.sha256:
                report.add_error(
                    "ASSET_HASH_MISMATCH",
                    f"recorded sha256 {asset.sha256}, file hashes to {digest}",
                    f"{asset_path}/sha256",
                )

    def _validate_audio_events(
        self,
        scene: Scene,
        scene_path: str,
        asset_by_id: dict[str, Any],
        report: ValidationReport,
    ) -> None:
        for index, event in enumerate(scene.audio_events):
            event_path = f"{scene_path}/audio_events/{index}"
            if event.asset_id is not None:
                asset = asset_by_id.get(event.asset_id)
                if asset is None:
                    report.add_error(
                        "UNKNOWN_ASSET",
                        f"audio event references unknown asset id '{event.asset_id}'",
                        f"{event_path}/asset_id",
                    )
                elif asset.kind != "audio":
                    report.add_error(
                        "ASSET_KIND_MISMATCH",
                        (
                            f"asset '{asset.id}' has kind '{asset.kind}', "
                            "but the audio event requires an audio asset"
                        ),
                        f"{event_path}/asset_id",
                    )

            if event.code_file is not None:
                code_path = self._resolve(event.code_file)
                if code_path is None:
                    report.add_error(
                        "INVALID_PATH",
                        f"code audio path escapes the project root: {event.code_file}",
                        f"{event_path}/code_file",
                    )
                elif not code_path.is_file():
                    report.add_error(
                        "MISSING_CODE_AUDIO_FILE",
                        f"code audio file does not exist: {event.code_file}",
                        f"{event_path}/code_file",
                    )

            if event.kind == "code_audio" and event.code_file is None:
                report.add_error(
                    "MISSING_CODE_AUDIO",
                    "code_audio events require a code_file",
                    f"{event_path}/code_file",
                )
            if event.kind in {"sfx", "music"} and event.asset_id is None:
                report.add_error(
                    "MISSING_AUDIO_ASSET",
                    f"{event.kind} events require an asset_id",
                    f"{event_path}/asset_id",
                )

            event_end = event.start_ms + event.duration_ms
            if event_end > scene.duration_ms:
                report.add_error(
                    "AUDIO_OUT_OF_BOUNDS",
                    (
                        f"audio event ends at {event_end} ms, beyond scene "
                        f"duration {scene.duration_ms} ms"
                    ),
                    f"{event_path}/duration_ms",
                )

    def _validate_subtitles(
        self,
        scene: Scene,
        scene_path: str,
        report: ValidationReport,
    ) -> None:
        for index, subtitle in enumerate(scene.subtitles):
            subtitle_path = f"{scene_path}/subtitles/{index}"
            if not subtitle.text.strip():
                report.add_error(
                    "EMPTY_SUBTITLE",
                    "subtitle text must not be blank",
                    f"{subtitle_path}/text",
                )
            if subtitle.end_ms > scene.duration_ms:
                report.add_error(
                    "SUBTITLE_OUT_OF_BOUNDS",
                    (
                        f"subtitle ends at {subtitle.end_ms} ms, beyond scene "
                        f"duration {scene.duration_ms} ms"
                    ),
                    f"{subtitle_path}/end_ms",
                )

    def _validate_animations(
        self,
        scene: Scene,
        scene_path: str,
        report: ValidationReport,
    ) -> None:
        for index, animation in enumerate(scene.animations):
            animation_path = f"{scene_path}/animations/{index}"
            times = [keyframe.time_ms for keyframe in animation.keyframes]
            if times != sorted(times):
                report.add_error(
                    "KEYFRAME_ORDER",
                    "keyframes must be ordered by ascending time_ms",
                    f"{animation_path}/keyframes",
                )
            if len(set(times)) != len(times):
                report.add_error(
                    "DUPLICATE_KEYFRAME_TIME",
                    "keyframes must not share the same time_ms",
                    f"{animation_path}/keyframes",
                )

            for keyframe_index, keyframe in enumerate(animation.keyframes):
                keyframe_path = f"{animation_path}/keyframes/{keyframe_index}"
                if keyframe.time_ms > scene.duration_ms:
                    report.add_error(
                        "KEYFRAME_OUT_OF_BOUNDS",
                        (
                            f"keyframe at {keyframe.time_ms} ms is beyond scene "
                            f"duration {scene.duration_ms} ms"
                        ),
                        f"{keyframe_path}/time_ms",
                    )
                value = keyframe.value
                if animation.property == "opacity":
                    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
                    if not is_number or not 0 <= value <= 1:
                        report.add_error(
                            "INVALID_KEYFRAME_VALUE",
                            "opacity keyframes require a number between 0 and 1",
                            f"{keyframe_path}/value",
                        )
                elif animation.property == "visibility":
                    if value not in {"visible", "hidden"}:
                        report.add_error(
                            "INVALID_KEYFRAME_VALUE",
                            "visibility keyframes require 'visible' or 'hidden'",
                            f"{keyframe_path}/value",
                        )
                elif animation.property in {"transform", "clip_path"}:
                    if not isinstance(value, str):
                        report.add_error(
                            "INVALID_KEYFRAME_VALUE",
                            f"{animation.property} keyframes require a string value",
                            f"{keyframe_path}/value",
                        )

    def _resolve(self, relative: str) -> Path | None:
        try:
            candidate = (self.root / relative).resolve()
            candidate.relative_to(self.root)
        except (OSError, RuntimeError, ValueError):
            return None
        return candidate

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()


def validate_project(project: Project, project_root: str | Path) -> ValidationReport:
    """Validate an already-parsed project against project-level rules."""

    return ProjectValidator(project_root).validate(project)


__all__ = ["ProjectValidator", "validate_project"]
