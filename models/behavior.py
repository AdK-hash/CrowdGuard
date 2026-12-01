"""
models/behavior.py
───────────────────
Enumerations and data model for crowd behaviour events.

EventType   – category of detected anomaly.
Severity    – event urgency / priority level.
BehaviorEvent – single detected anomaly returned by BehaviorAnalyzer.

NOTE: These definitions are the canonical source; core/behavior.py
imports from here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


# ─────────────────────────────────────────────────────────────
class EventType(str, Enum):
    """Types of crowd-behaviour anomaly the system can detect."""

    SURGE          = "crowd_surge"
    RAPID_MOVEMENT = "rapid_movement"
    PANIC          = "panic_detected"


class Severity(str, Enum):
    """
    Alert priority / urgency levels, ordered from least to most severe.

    Used by both BehaviorEvent and AlertState to convey urgency to
    the operator.
    """

    LOW      = "low"
    MEDIUM   = "medium"
    HIGH     = "high"
    CRITICAL = "critical"

    # ── Comparison helpers ────────────────────────────────────
    _ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}

    def __lt__(self, other: "Severity") -> bool:
        return self._ORDER[self.value] < self._ORDER[other.value]

    def __le__(self, other: "Severity") -> bool:
        return self._ORDER[self.value] <= self._ORDER[other.value]

    def __gt__(self, other: "Severity") -> bool:
        return self._ORDER[self.value] > self._ORDER[other.value]

    def __ge__(self, other: "Severity") -> bool:
        return self._ORDER[self.value] >= self._ORDER[other.value]


# ─────────────────────────────────────────────────────────────
@dataclass
class BehaviorEvent:
    """
    A single crowd-behaviour anomaly detected by BehaviorAnalyzer.

    Attributes:
        event_type  (EventType): Category of detected anomaly.
        severity    (Severity):  Urgency level of this event.
        description (str):       Human-readable description for HUD / alerts.
        metadata    (dict):      Extra numeric details (velocities, counts …).
        frame_id    (int):       Frame index when the event was detected (-1
                                 if unknown).
    """

    event_type:  EventType
    severity:    Severity
    description: str
    metadata:    dict = field(default_factory=dict)
    frame_id:    int  = -1

    # ─────────────────────────────────────────────────────────
    @property
    def is_critical(self) -> bool:
        """Return ``True`` for HIGH or CRITICAL severity events."""
        return self.severity in (Severity.HIGH, Severity.CRITICAL)

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        """JSON-safe representation for API responses / logs."""
        return {
            "event_type":  self.event_type.value,
            "severity":    self.severity.value,
            "description": self.description,
            "metadata":    self.metadata,
            "frame_id":    self.frame_id,
        }

    # ─────────────────────────────────────────────────────────
    def __str__(self) -> str:
        return f"[{self.severity.value.upper()}] {self.event_type.value}: {self.description}"
