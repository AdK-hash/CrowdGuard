"""
models/alert.py
────────────────
Data models for the alerting sub-system.

AlertSeverity  – string enum that mirrors Severity but is alert-specific.
AlertState     – live alert status snapshot for one frame.
AlertRecord    – immutable record of a fired alert (for CSV / history).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


# ─────────────────────────────────────────────────────────────
class AlertSeverity(str, Enum):
    """
    Urgency level of a fired alert.

    Maps to :class:`~models.behavior.Severity` but kept separate so
    the alerting layer can evolve independently.
    """

    LOW      = "low"
    MEDIUM   = "medium"
    HIGH     = "high"
    CRITICAL = "critical"


# ─────────────────────────────────────────────────────────────
@dataclass
class AlertState:
    """
    Live snapshot of the alert system for a single processed frame.

    Produced by ``AlertManager.evaluate()`` each frame and consumed by:
      • The HUD overlay renderer in ``main.py``
      • The Flask dashboard via ``shared.update_metrics()``
      • Notification dispatchers

    Attributes:
        active          (bool):  Whether an alert is currently triggered.
        reason          (str):   Human-readable trigger description.
        count           (int):   Person count that triggered the alert.
        severity        (str):   ``"low" | "medium" | "high" | "critical"``
        last_fire_time  (float): Unix timestamp of last fired notification
                                 (0.0 = never fired).
    """

    active:         bool  = False
    reason:         str   = ""
    count:          int   = 0
    severity:       str   = AlertSeverity.LOW.value
    last_fire_time: float = 0.0

    # ─────────────────────────────────────────────────────────
    def reset(self) -> None:
        """Clear the alert to a non-active, nominal state."""
        self.active   = False
        self.reason   = ""
        self.severity = AlertSeverity.LOW.value

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        """JSON-safe snapshot for dashboard API."""
        return {
            "active":   self.active,
            "reason":   self.reason,
            "count":    self.count,
            "severity": self.severity,
        }

    # ─────────────────────────────────────────────────────────
    @property
    def is_high_severity(self) -> bool:
        return self.severity in (
            AlertSeverity.HIGH.value,
            AlertSeverity.CRITICAL.value,
        )


# ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class AlertRecord:
    """
    Immutable record of a single alert that was dispatched.

    Used by ``EventLogger`` to persist alert history to CSV and
    accessible via the /api/events REST endpoint.

    Attributes:
        timestamp   (datetime): When the alert fired.
        event_type  (str):      e.g. ``"HIGH_ALERT"`` / ``"SURGE"``.
        severity    (str):      ``"low" | ... | "critical"``
        reason      (str):      Description string.
        count       (int):      Person count at alert time.
        zone_ids    (str):      Comma-separated IDs of overcrowded zones.
    """

    timestamp:  datetime
    event_type: str
    severity:   str
    reason:     str
    count:      int
    zone_ids:   str = ""

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "timestamp":  self.timestamp.isoformat(),
            "event_type": self.event_type,
            "severity":   self.severity,
            "reason":     self.reason,
            "count":      self.count,
            "zone_ids":   self.zone_ids,
        }

    def to_csv_row(self) -> list:
        """Return a flat list suitable for csv.writer."""
        return [
            self.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            self.event_type,
            self.severity,
            self.count,
            self.zone_ids,
            self.reason,
        ]
