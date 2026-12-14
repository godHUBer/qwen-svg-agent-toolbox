"""Timeline event records used by inspection and future review tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TimelineEvent:
    """A media event placed on the absolute project timeline.

    Animation keyframes are not represented here because an animation is a set
    of keyed values rather than a single contiguous cue.  Audio and subtitles
    have a natural start/end pair and are useful to reviewers and sync tests.
    """

    scene_id: str
    id: str
    kind: str
    start_ms: int
    end_ms: int
    payload: Any = None
