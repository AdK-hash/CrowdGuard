"""
models/tracking.py
───────────────────
Data models for ByteTrack multi-object tracking state.

TrackState  – snapshot of one tracked person at a single frame.
TrackHistory – rolling history of centroid positions for one track ID.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from collections import deque


@dataclass
class TrackState:
    """
    State of a single tracked person for one frame.

    Attributes:
        track_id    (int):   Stable ByteTrack identifier.
        box         (tuple): Bounding box ``(x1, y1, x2, y2)`` in pixels.
        centroid    (tuple): Centre point ``(cx, cy)``.
        confidence  (float): Detection confidence at last matched detection.
        velocity    (float): Instantaneous speed in px/frame
                             (0.0 if history is too short).
        is_new      (bool):  ``True`` if this ID appeared for the first time
                             this frame.
    """

    track_id:   int
    box:        tuple[float, float, float, float]
    centroid:   tuple[float, float]
    confidence: float = 1.0
    velocity:   float = 0.0
    is_new:     bool  = False

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "track_id":   self.track_id,
            "box":        list(self.box),
            "centroid":   list(self.centroid),
            "confidence": round(self.confidence, 3),
            "velocity":   round(self.velocity, 2),
            "is_new":     self.is_new,
        }


# ─────────────────────────────────────────────────────────────
@dataclass
class TrackHistory:
    """
    Rolling centroid history for a single track ID.

    Used by CrowdTracker to compute per-track velocities and
    by BehaviorAnalyzer for motion direction analysis.

    Attributes:
        track_id    (int):  ByteTrack ID this history belongs to.
        max_len     (int):  Maximum number of stored positions (default 30).
        positions   (deque[tuple]): Ordered ``(cx, cy)`` positions,
                                    newest last.
    """

    track_id:  int
    max_len:   int = 30
    positions: deque[tuple[float, float]] = field(default_factory=deque)

    def __post_init__(self) -> None:
        # Enforce maxlen on the deque
        self.positions = deque(self.positions, maxlen=self.max_len)

    # ─────────────────────────────────────────────────────────
    def append(self, centroid: tuple[float, float]) -> None:
        """Add a new centroid observation."""
        self.positions.append(centroid)

    # ─────────────────────────────────────────────────────────
    @property
    def latest(self) -> tuple[float, float] | None:
        """Most recent centroid, or ``None`` if no history."""
        return self.positions[-1] if self.positions else None

    # ─────────────────────────────────────────────────────────
    @property
    def velocity(self) -> float:
        """
        Mean pixel displacement over the last 5 observed steps.
        Returns 0.0 when fewer than 2 positions are available.
        """
        import numpy as np

        pts = list(self.positions)
        if len(pts) < 2:
            return 0.0
        window = pts[-6:]  # last 5 deltas
        diffs = [
            float(np.linalg.norm(np.array(window[i]) - np.array(window[i - 1])))
            for i in range(1, len(window))
        ]
        return float(np.mean(diffs)) if diffs else 0.0

    # ─────────────────────────────────────────────────────────
    def reset(self) -> None:
        """Clear all stored positions."""
        self.positions.clear()
