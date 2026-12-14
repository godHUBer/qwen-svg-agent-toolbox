"""Command-line interface for the Phase 1 SVG multimodal engine.

The CLI is intentionally small: it initializes projects, registers assets,
validates documents and exposes a read-only timeline view.  Rendering, SVG
generation and the CodeAudio codec are later phases and are not hidden behind
placeholder commands.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from engine.core.assets import AssetError, AssetManager
from engine.core.document import ProjectDocument, ProjectDocumentError
from engine.core.project import ProjectExistsError, ProjectInitError, ProjectInitializer
from engine.core.timeline import Timeline
from engine.validation.project_validator import ProjectValidator
from engine.validation.report import ValidationReport
from engine.validation.schema_validator import SchemaValidationError

ASSET_KINDS = ["image", "audio", "font", "video", "other"]


class CLIError(Exception):
    def __init__(self, code: str, message: str, details: Any = None):
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


class _ArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises a structured CLIError instead of exiting."""

    def error(self, message: str):
        raise CLIError("USAGE_ERROR", message)


def _add_json_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit exactly one machine-readable JSON object on stdout",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="python -m cli.main",
        description="Phase 1 project, timeline and validation CLI for the SVG engine.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="qwen-svg-agent 0.1.0",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init", help="create a new project directory and project.json"
    )
    init_parser.add_argument("--project", required=True, help="new project directory")
    init_parser.add_argument("--name", help="project name (defaults to the directory name)")
    init_parser.add_argument("--width", type=int, default=1920)
    init_parser.add_argument("--height", type=int, default=1080)
    init_parser.add_argument("--fps", type=int, default=30)
    init_parser.add_argument(
        "--duration",
        "--duration-ms",
        dest="duration_ms",
        type=int,
        default=10_000,
        help="project duration in milliseconds (default: 10000)",
    )
    _add_json_flag(init_parser)

    validate_parser = subparsers.add_parser(
        "validate", help="validate a project's schema, timeline and assets"
    )
    validate_parser.add_argument("--project", required=True, help="project directory or project.json")
    _add_json_flag(validate_parser)

    asset_parser = subparsers.add_parser("asset", help="manage project assets")
    asset_subparsers = asset_parser.add_subparsers(dest="asset_command", required=True)

    asset_add_parser = asset_subparsers.add_parser(
        "add", help="copy a file into the project and record its content metadata"
    )
    asset_add_parser.add_argument("--project", required=True)
    asset_add_parser.add_argument("--file", required=True, dest="source")
    asset_add_parser.add_argument("--asset-id", help="stable asset id (defaults to a slug)")
    asset_add_parser.add_argument("--kind", choices=ASSET_KINDS)
    asset_add_parser.add_argument(
        "--metadata",
        help="JSON object stored on the asset (for example '{\"license\":\"CC-BY-4.0\"}')",
    )
    _add_json_flag(asset_add_parser)

    asset_list_parser = asset_subparsers.add_parser("list", help="list registered assets")
    asset_list_parser.add_argument("--project", required=True)
    _add_json_flag(asset_list_parser)

    timeline_parser = subparsers.add_parser(
        "timeline", help="print scene and media-event timing (read-only)"
    )
    timeline_parser.add_argument("--project", required=True)
    _add_json_flag(timeline_parser)

    return parser


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _emit_cli_error(exc: CLIError, json_mode: bool, operation: str = "cli") -> int:
    if json_mode:
        _print_json(
            {
                "status": "error",
                "operation": operation,
                "error_code": exc.code,
                "message": exc.message,
            }
        )
    else:
        print(f"error [{exc.code}]: {exc.message}", file=sys.stderr)
    return 1


def _wants_json(argv: Sequence[str] | None) -> bool:
    return bool(argv and "--json" in argv)


def _handle_init(args: argparse.Namespace, json_mode: bool) -> int:
    try:
        document = ProjectInitializer.create(
            args.project,
            name=args.name,
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration_ms=args.duration_ms,
        )
    except ProjectExistsError as exc:
        raise CLIError(exc.code, exc.message) from exc
    except ProjectInitError as exc:
        raise CLIError(exc.code, exc.message) from exc

    payload = {
        "status": "success",
        "operation": "init",
        "project_file": str(document.path),
        "project_directory": str(document.root),
        "project": {
            "name": document.project.project.name,
            "width": document.project.project.width,
            "height": document.project.project.height,
            "fps": document.project.project.fps,
            "duration_ms": document.project.project.duration_ms,
        },
    }
    if json_mode:
        _print_json(payload)
    else:
        print(f"Created project '{payload['project']['name']}' at {document.root}")
    return 0


def _validation_payload(
    report: ValidationReport,
    project_file: str,
    summary: dict | None = None,
    schema_failure: bool = False,
) -> tuple[dict, bool]:
    valid = report.valid
    payload: dict[str, Any] = {
        "status": "success" if valid else "error",
        "operation": "validate",
        "project_file": project_file,
        "valid": valid,
        "errors": [issue.to_dict() for issue in report.errors],
        "warnings": [issue.to_dict() for issue in report.warnings],
    }
    if summary is not None:
        payload["summary"] = summary
    if not valid:
        payload["error_code"] = (
            "SCHEMA_VALIDATION_FAILED" if schema_failure else "VALIDATION_FAILED"
        )
        payload["message"] = (
            "project document failed schema validation"
            if schema_failure
            else f"project failed validation with {len(report.errors)} error(s)"
        )
    return payload, valid


def _handle_validate(args: argparse.Namespace, json_mode: bool) -> int:
    try:
        document = ProjectDocument.load(args.project)
    except SchemaValidationError as exc:
        report = ValidationReport(errors=exc.issues)
        payload, _ = _validation_payload(
            report, str(args.project), schema_failure=True
        )
        if json_mode:
            _print_json(payload)
        else:
            print(f"Invalid project: {args.project}", file=sys.stderr)
            for issue in report.errors:
                print(
                    f"error [{issue.code}] {issue.path or '<root>'}: {issue.message}",
                    file=sys.stderr,
                )
        return 1
    except ProjectDocumentError as exc:
        raise CLIError(exc.code, exc.message) from exc

    report = ProjectValidator(document.root).validate(document.project)
    summary = {
        "assets": len(document.project.assets),
        "scenes": len(document.project.scenes),
        "duration_ms": document.project.project.duration_ms,
        "fps": document.project.project.fps,
    }
    payload, valid = _validation_payload(
        report, str(document.path), summary=summary
    )
    if json_mode:
        _print_json(payload)
    elif valid:
        print(
            f"Valid project: {document.path} "
            f"({summary['scenes']} scene(s), {summary['duration_ms']} ms)"
        )
        for issue in report.warnings:
            print(
                f"warning [{issue.code}] {issue.path or '<root>'}: {issue.message}"
            )
    else:
        print(f"Invalid project: {document.path}", file=sys.stderr)
        for issue in report.errors:
            print(
                f"error [{issue.code}] {issue.path or '<root>'}: {issue.message}",
                file=sys.stderr,
            )
        for issue in report.warnings:
            print(
                f"warning [{issue.code}] {issue.path or '<root>'}: {issue.message}",
                file=sys.stderr,
            )
    return 0 if valid else 1


def _handle_asset_add(args: argparse.Namespace, json_mode: bool) -> int:
    metadata = None
    if args.metadata is not None:
        try:
            metadata = json.loads(args.metadata)
        except json.JSONDecodeError as exc:
            raise CLIError("INVALID_METADATA", f"metadata is not valid JSON: {exc.msg}") from exc

    try:
        document = ProjectDocument.load(args.project)
    except SchemaValidationError as exc:
        raise CLIError("SCHEMA_VALIDATION_FAILED", "project document failed schema validation") from exc
    except ProjectDocumentError as exc:
        raise CLIError(exc.code, exc.message) from exc

    try:
        asset = AssetManager(document).add(
            args.source,
            asset_id=args.asset_id,
            kind=args.kind,
            metadata=metadata,
        )
    except AssetError as exc:
        raise CLIError(exc.code, exc.message) from exc

    payload = {
        "status": "success",
        "operation": "asset_add",
        "project_file": str(document.path),
        "asset": asset.model_dump(mode="json"),
    }
    if json_mode:
        _print_json(payload)
    else:
        print(f"Added asset '{asset.id}' at {asset.path}")
    return 0


def _handle_asset_list(args: argparse.Namespace, json_mode: bool) -> int:
    try:
        document = ProjectDocument.load(args.project)
    except SchemaValidationError as exc:
        raise CLIError("SCHEMA_VALIDATION_FAILED", "project document failed schema validation") from exc
    except ProjectDocumentError as exc:
        raise CLIError(exc.code, exc.message) from exc

    assets = AssetManager(document).list_assets()
    payload = {
        "status": "success",
        "operation": "asset_list",
        "project_file": str(document.path),
        "assets": [asset.model_dump(mode="json") for asset in assets],
    }
    if json_mode:
        _print_json(payload)
    else:
        if not assets:
            print("No assets registered.")
        for asset in assets:
            print(f"{asset.id}\t{asset.kind}\t{asset.path}\t{asset.bytes} bytes")
    return 0


def _serialize_event(event) -> dict:
    payload = event.payload
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json")
    return {
        "scene_id": event.scene_id,
        "id": event.id,
        "kind": event.kind,
        "start_ms": event.start_ms,
        "end_ms": event.end_ms,
        "payload": payload,
    }


def _handle_timeline(args: argparse.Namespace, json_mode: bool) -> int:
    try:
        document = ProjectDocument.load(args.project)
    except SchemaValidationError as exc:
        raise CLIError("SCHEMA_VALIDATION_FAILED", "project document failed schema validation") from exc
    except ProjectDocumentError as exc:
        raise CLIError(exc.code, exc.message) from exc

    timeline = Timeline(document.project)
    scenes = []
    for scene in timeline.scenes:
        span = timeline.scene_frame_span(scene)
        scenes.append(
            {
                "id": scene.id,
                "start_ms": span.start_ms,
                "end_ms": span.end_ms,
                "frame_start": span.start_frame,
                "frame_end": span.end_frame,
                "duration_frames": span.duration_frames,
                "visual": scene.visual.file,
                "animations": len(scene.animations),
                "audio_events": len(scene.audio_events),
                "subtitles": len(scene.subtitles),
            }
        )

    payload = {
        "status": "success",
        "operation": "timeline",
        "project_file": str(document.path),
        "project": {
            "name": document.project.project.name,
            "width": document.project.project.width,
            "height": document.project.project.height,
            "fps": document.project.project.fps,
            "duration_ms": document.project.project.duration_ms,
            "frame_count": timeline.frame_count,
        },
        "scenes": scenes,
        "media_events": [_serialize_event(event) for event in timeline.media_events()],
    }
    if json_mode:
        _print_json(payload)
    else:
        print(
            f"{timeline.frame_count} frame(s) at {timeline.fps} fps; "
            f"{len(scenes)} scene(s)"
        )
        for scene in scenes:
            print(
                f"{scene['id']}: {scene['start_ms']}-{scene['end_ms']} ms "
                f"(frames {scene['frame_start']}-{scene['frame_end']})"
            )
    return 0


def _dispatch(args: argparse.Namespace, json_mode: bool) -> int:
    if args.command == "init":
        return _handle_init(args, json_mode)
    if args.command == "validate":
        return _handle_validate(args, json_mode)
    if args.command == "asset":
        if args.asset_command == "add":
            return _handle_asset_add(args, json_mode)
        if args.asset_command == "list":
            return _handle_asset_list(args, json_mode)
        raise CLIError("USAGE_ERROR", "asset requires an 'add' or 'list' subcommand")
    if args.command == "timeline":
        return _handle_timeline(args, json_mode)
    raise CLIError("UNKNOWN_COMMAND", f"unknown command: {args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except CLIError as exc:
        return _emit_cli_error(exc, _wants_json(argv))

    json_mode = bool(getattr(args, "json", False))
    try:
        return _dispatch(args, json_mode)
    except CLIError as exc:
        return _emit_cli_error(exc, json_mode, getattr(args, "command", "cli"))
    except SchemaValidationError as exc:
        if json_mode:
            _print_json(
                {
                    "status": "error",
                    "operation": getattr(args, "command", "cli"),
                    "error_code": "SCHEMA_VALIDATION_FAILED",
                    "message": "project document failed schema validation",
                    "errors": [issue.to_dict() for issue in exc.issues],
                }
            )
        else:
            print("error [SCHEMA_VALIDATION_FAILED]: project document failed schema validation", file=sys.stderr)
        return 1
    except (ProjectDocumentError, AssetError) as exc:
        return _emit_cli_error(
            CLIError(exc.code, exc.message),
            json_mode,
            getattr(args, "command", "cli"),
        )
    except OSError as exc:
        return _emit_cli_error(
            CLIError("IO_ERROR", f"file system error: {exc}"),
            json_mode,
            getattr(args, "command", "cli"),
        )
    except Exception as exc:  # pragma: no cover - defensive boundary
        return _emit_cli_error(
            CLIError("INTERNAL_ERROR", f"unexpected error: {exc}"),
            json_mode,
            getattr(args, "command", "cli"),
        )


if __name__ == "__main__":
    raise SystemExit(main())
