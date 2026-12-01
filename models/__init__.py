"""
models/__init__.py
──────────────────
Public re-exports for the CrowdGuard data model layer.

Usage:
    from models import DetectionResult, FrameMetrics, ZoneInfo, ...
"""

from models.detection import DetectionResult
from models.tracking import TrackState, TrackHistory
from models.zone import ZoneInfo, ZoneGrid
from models.behavior import EventType, Severity, BehaviorEvent
from models.alert import AlertSeverity, AlertState, AlertRecord
from models.frame import FrameMetrics

__all__ = [
    # Detection
    "DetectionResult",
    # Tracking
    "TrackState",
    "TrackHistory",
    # Zone
    "ZoneInfo",
    "ZoneGrid",
    # Behaviour
    "EventType",
    "Severity",
    "BehaviorEvent",
    # Alert
    "AlertSeverity",
    "AlertState",
    "AlertRecord",
    # Frame
    "FrameMetrics",
]
