"""Integer-millisecond timeline and deterministic frame conversion."""

from __future__ import annotations

from dataclasses import dataclass

from engine.core.events import TimelineEvent
from engine.core.schema import Project, Scene


@dataclass(frozen=True)
class SceneFrameSpan:
    scene_id: str
    start_ms: int
    end_ms: int
    start_frame: int
    end_frame: int
    duration_frames: int


class Timeline:
    """A read-only view of a project's scenes and media cues.

    All document times are integer milliseconds.  Frame numbers are derived
    with integer arithmetic only; no floating-point timestamps are stored in
    the document.  A frame boundary is half-open: frame ``n`` covers
    ``[n * 1000 / fps, (n + 1) * 1000 / fps)`` conceptually, while the helper
    methods below use floor/ceil conversions for stable inspection.
    """

    def __init__(self, project: Project):
        self.project = project
        self._scenes = tuple(
            sorted(project.scenes, key=lambda scene: (scene.start_ms, scene.id))
        )

    @property
    def scenes(self) -> tuple[Scene, ...]:
        return self._scenes

    @property
    def fps(self) -> int:
        return self.project.project.fps

    @property
    def duration_ms(self) -> int:
        return self.project.project.duration_ms

    @property
    def frame_count(self) -> int:
        """Number of frames needed to cover the duration at this frame rate."""
        return (self.duration_ms * self.fps + 999) // 1000

    @property
    def duration_frames(self) -> int:
        return self.frame_count

    def scene_at(self, time_ms: int) -> Scene | None:
        """Return the scene covering ``time_ms`` using a half-open interval."""

        if time_ms < 0 or time_ms >= self.duration_ms:
            return None
        for scene in self._scenes:
            end_ms = scene.start_ms + scene.duration_ms
            if scene.start_ms <= time_ms < end_ms:
                return scene
        return None

    def scene_frame_span(self, scene: Scene) -> SceneFrameSpan:
        start_ms = scene.start_ms
        end_ms = start_ms + scene.duration_ms
        start_frame = (start_ms * self.fps) // 1000
        end_frame = (end_ms * self.fps + 999) // 1000
        return SceneFrameSpan(
            scene_id=scene.id,
            start_ms=start_ms,
            end_ms=end_ms,
            start_frame=start_frame,
            end_frame=end_frame,
            duration_frames=end_frame - start_frame,
        )

    def ms_to_frame(self, time_ms: int) -> int:
        """Floor conversion from milliseconds to a frame index."""

        return (time_ms * self.fps) // 1000

    def frame_to_ms(self, frame: int) -> int:
        """Floor conversion from a frame index to milliseconds."""

        return (frame * 1000) // self.fps

    def media_events(self) -> list[TimelineEvent]:
        """Return audio and subtitle cues with absolute project timestamps."""

        events: list[TimelineEvent] = []
        for scene in self._scenes:
            for audio in scene.audio_events:
                start_ms = scene.start_ms + audio.start_ms
                events.append(
                    TimelineEvent(
                        scene_id=scene.id,
                        id=audio.id,
                        kind="audio",
                        start_ms=start_ms,
                        end_ms=start_ms + audio.duration_ms,
                        payload=audio,
                    )
                )
            for subtitle in scene.subtitles:
                events.append(
                    TimelineEvent(
                        scene_id=scene.id,
                        id=subtitle.id,
                        kind="subtitle",
                        start_ms=scene.start_ms + subtitle.start_ms,
                        end_ms=scene.start_ms + subtitle.end_ms,
                        payload=subtitle,
                    )
                )
        events.sort(key=lambda event: (event.start_ms, event.end_ms, event.scene_id, event.id, event.kind))
        return events


__all__ = ["SceneFrameSpan", "Timeline"]
