"""
models/frame.py
────────────────
Aggregated per-frame metrics model.

FrameMetrics bundles all crowd-analysis results for a single processed
video frame into one structured object, making it easy to pass a single
value to the Flask dashboard, logging utilities, and any future analytics
pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.alert import AlertState
    from models.zone import ZoneInfo
    from models.behavior import BehaviorEvent


@dataclass
class FrameMetrics:
    """
    All crowd-analysis results for one processed video frame.

    Produced at the end of the main detection loop each frame and
    is the single value handed to ``DashboardState.update_metrics()``.

    Attributes:
        frame_id        (int):   Sequential 0-based frame index.
        fps             (float): Current measured frames-per-second.
        person_count    (int):   Persons detected this frame.
        total_unique    (int):   Session-level unique-person count
                                 from ByteTrack.
        max_density     (float): Highest zone density (people/m²) this frame.
        alert_active    (bool):  Whether the alert system is triggered.
        alert_reason    (str):   Human-readable trigger reason.
        alert_severity  (str):   ``"low" | "medium" | "high" | "critical"``
        zones           (list[dict]): Serialised ZoneInfo list for JSON API.
        behavior_flags  (list[str]):  Descriptions of active behaviour events.
        velocities      (dict[int, float]): ``{track_id: speed_px_per_frame}``
    """

    frame_id:       int
    fps:            float = 0.0
    person_count:   int   = 0
    total_unique:   int   = 0
    max_density:    float = 0.0

    # Alert state fields (flat copies, no circular dependency)
    alert_active:   bool  = False
    alert_reason:   str   = ""
    alert_severity: str   = "low"

    # Serialised sub-model data
    zones:          list[dict] = field(default_factory=list)
    behavior_flags: list[str]  = field(default_factory=list)
    velocities:     dict       = field(default_factory=dict)

    # ─────────────────────────────────────────────────────────
    @classmethod
    def from_pipeline(
        cls,
        frame_id:      int,
        fps:           float,
        person_count:  int,
        total_unique:  int,
        max_density:   float,
        alert_state:   "AlertState",
        zones:         "list[ZoneInfo]",
        behavior_events: "list[BehaviorEvent]",
        velocities:    "dict[int, float]",
    ) -> "FrameMetrics":
        """
        Convenience constructor that accepts live pipeline objects and
        flattens them into the JSON-safe FrameMetrics structure.

        Args:
            frame_id:        Current frame index.
            fps:             Live measured FPS.
            person_count:    Number of tracked persons this frame.
            total_unique:    Cumulative unique person count.
            max_density:     Highest density zone this frame.
            alert_state:     Current AlertState from AlertManager.
            zones:           List of ZoneInfo from ZoneAnalyzer.
            behavior_events: List of BehaviorEvent from BehaviorAnalyzer.
            velocities:      Per-track velocity map from CrowdTracker.

        Returns:
            Populated FrameMetrics instance.
        """
        return cls(
            frame_id       = frame_id,
            fps            = fps,
            person_count   = person_count,
            total_unique   = total_unique,
            max_density    = max_density,
            alert_active   = alert_state.active,
            alert_reason   = alert_state.reason,
            alert_severity = alert_state.severity,
            zones          = [z.to_dict() for z in zones],
            behavior_flags = [e.description for e in behavior_events],
            velocities     = {str(k): round(v, 2) for k, v in velocities.items()},
        )

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        """Full JSON-safe representation (for REST API / dashboard)."""
        return {
            "frame_id":       self.frame_id,
            "fps":            round(self.fps, 1),
            "person_count":   self.person_count,
            "total_unique":   self.total_unique,
            "max_density":    round(self.max_density, 3),
            "alert_active":   self.alert_active,
            "alert_reason":   self.alert_reason,
            "alert_severity": self.alert_severity,
            "zones":          self.zones,
            "behavior_flags": self.behavior_flags,
        }

    # ─────────────────────────────────────────────────────────
    def summary_str(self) -> str:
        """One-line log-friendly summary."""
        alert_tag = f"🔴 ALERT({self.alert_severity})" if self.alert_active else "🟢 OK"
        return (
            f"[Frame {self.frame_id}] "
            f"Count={self.person_count} "
            f"Unique={self.total_unique} "
            f"Density={self.max_density:.2f}/m² "
            f"FPS={self.fps:.1f} "
            f"{alert_tag}"
        )
