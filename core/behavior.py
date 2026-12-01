"""
core/behavior.py
─────────────────
BehaviorAnalyzer – detects anomalous crowd behaviour:

  • SURGE          – rapid increase in crowd count
  • RAPID_MOVEMENT – high average velocity (crowd rushing)
  • PANIC          – extreme velocity concentration (stampede indicator)
"""

from __future__ import annotations

import logging
from collections import deque

import config
from models.behavior import BehaviorEvent, EventType, Severity

logger = logging.getLogger(__name__)


class BehaviorAnalyzer:
    """
    Stateful behaviour analyser.  Call update() once per frame.

    Args:
        surge_rate      (float): Fractional count increase → surge flag.
        surge_window    (int):   Frames to look back for surge detection.
        velocity_thresh (float): px/frame avg → RAPID_MOVEMENT.
        panic_velocity  (float): px/frame avg → PANIC.
    """

    def __init__(
        self,
        surge_rate:      float = config.SURGE_RATE_THRESHOLD,
        surge_window:    int   = config.SURGE_WINDOW_FRAMES,
        velocity_thresh: float = config.VELOCITY_THRESHOLD,
        panic_velocity:  float = config.PANIC_VELOCITY,
    ) -> None:
        self.surge_rate      = surge_rate
        self.surge_window    = surge_window
        self.velocity_thresh = velocity_thresh
        self.panic_velocity  = panic_velocity

        self.count_history: deque[int] = deque(maxlen=surge_window)
        self.frame_id = 0

        logger.info(
            f"[BehaviorAnalyzer] surge_rate={surge_rate} "
            f"vel_thresh={velocity_thresh} panic={panic_velocity} ✓"
        )

    # ──────────────────────────────────────────────────────────
    def update(
        self,
        count:      int,
        velocities: dict[int, float],
        centroids:  list[tuple[float, float]],
    ) -> list[BehaviorEvent]:
        """
        Analyse this frame and return a list of detected BehaviorEvents.

        Args:
            count:      Current person count.
            velocities: {track_id: velocity_px_per_frame} from CrowdTracker.
            centroids:  Current active centroids (unused currently, reserved
                        for future direction-clustering analysis).

        Returns:
            List of BehaviorEvent (may be empty).
        """
        self.frame_id += 1
        events: list[BehaviorEvent] = []

        self.count_history.append(count)

        # ── 1. Surge detection ────────────────────────────────
        if len(self.count_history) >= 2:
            oldest = self.count_history[0]
            if oldest > 0:
                rate = (count - oldest) / oldest
            else:
                rate = float(count)

            if rate >= self.surge_rate and count >= 3:
                events.append(BehaviorEvent(
                    event_type=EventType.SURGE,
                    severity=Severity.HIGH,
                    description=(
                        f"Crowd surge: +{rate*100:.0f}% in "
                        f"{self.surge_window} frames (now {count} people)"
                    ),
                    metadata={"rate": round(rate, 3), "count": count},
                    frame_id=self.frame_id,
                ))

        # ── 2. Velocity analysis ──────────────────────────────
        min_p = getattr(config, "MOTION_ALERT_MIN_PEOPLE", 3)
        if velocities and count >= min_p:
            avg_vel = sum(velocities.values()) / len(velocities)

            if avg_vel >= self.panic_velocity:
                events.append(BehaviorEvent(
                    event_type=EventType.PANIC,
                    severity=Severity.CRITICAL,
                    description=(
                        f"Panic movement detected: avg speed {avg_vel:.0f}px/frame"
                    ),
                    metadata={"avg_velocity": round(avg_vel, 1)},
                    frame_id=self.frame_id,
                ))
            elif avg_vel >= self.velocity_thresh:
                events.append(BehaviorEvent(
                    event_type=EventType.RAPID_MOVEMENT,
                    severity=Severity.HIGH,
                    description=(
                        f"Rapid movement: avg speed {avg_vel:.0f}px/frame"
                    ),
                    metadata={"avg_velocity": round(avg_vel, 1)},
                    frame_id=self.frame_id,
                ))

        return events
