"""
alerts/alert_manager.py
────────────────────────
Evaluates crowd metrics each frame and decides whether to fire alerts.

Responsibilities:
  • Compare live count / zone density / behavior events against thresholds
  • Enforce per-channel cooldown to avoid notification spam
  • Draw red overlay + warning banner on frame when alert is active
  • Delegate notification to Notifier and SoundAlert
  • Log every alert to CSV via utils.logger
"""

import logging
import time
from datetime import datetime

import cv2
import numpy as np

import config
from models.behavior import BehaviorEvent, Severity
from models.alert import AlertState
from utils.logger import EventLogger

logger = logging.getLogger(__name__)


class AlertManager:
    """
    Core alert decision engine.

    Args:
        crowd_threshold    (int):   People count that triggers alert
        density_threshold  (float): People/m² in any zone → alert
        cooldown_sec       (float): Min seconds between repeat alerts
        event_logger       (EventLogger): shared CSV logger
        notifier           :  Optional Notifier instance
        sound_alert        :  Optional SoundAlert instance
    """

    def __init__(
        self,
        crowd_threshold:   int   = config.CROWD_THRESHOLD,
        density_threshold: float = config.DENSITY_THRESHOLD,
        cooldown_sec:      float = config.ALERT_COOLDOWN_SEC,
        event_logger: "EventLogger | None" = None,
        notifier=None,
        sound_alert=None,
    ):
        self.crowd_threshold   = crowd_threshold
        self.density_threshold = density_threshold
        self.cooldown_sec      = cooldown_sec
        self.event_logger      = event_logger
        self.notifier          = notifier
        self.sound_alert       = sound_alert

        self.state = AlertState()
        self._last_alert_time: float = 0.0

        logger.info(
            f"[AlertManager] threshold={crowd_threshold} people, "
            f"density={density_threshold}/m², cooldown={cooldown_sec}s ✓"
        )

    # ─────────────────────────────────────────────────────────
    def evaluate(
        self,
        frame:           np.ndarray,
        count:           int,
        zones:           list,
        behavior_events: list[BehaviorEvent],
    ) -> tuple[np.ndarray, AlertState]:
        """
        Evaluate current frame state and apply any necessary alerts.

        Args:
            frame:           Current annotated BGR frame
            count:           Person count this frame
            zones:           List of ZoneInfo objects
            behavior_events: List of BehaviorEvent from BehaviorAnalyzer

        Returns:
            (annotated_frame, AlertState)
        """
        now = time.time()
        triggered  = False
        reason     = ""
        severity   = "low"

        # ── Check 1: Person count threshold ──────────────────
        if count >= self.crowd_threshold:
            triggered = True
            reason    = f"Crowd threshold exceeded: {count} people (limit: {self.crowd_threshold})"
            severity  = "high" if count > self.crowd_threshold * 1.5 else "medium"

        # ── Check 2: Zone overcrowding ────────────────────────
        overcrowded_zones = [z for z in zones if z.overcrowded]
        if overcrowded_zones:
            triggered = True
            zone_ids  = ", ".join(z.zone_id for z in overcrowded_zones)
            reason    = reason or f"Overcrowded zones: {zone_ids}"
            severity  = "high"

        # ── Check 3: Behavior events ──────────────────────────
        critical_events = [
            e for e in behavior_events
            if e.severity in (Severity.HIGH, Severity.CRITICAL)
        ]
        if critical_events:
            triggered = True
            reason    = critical_events[0].description
            severity  = critical_events[0].severity.value

        # ── Update state ──────────────────────────────────────
        self.state.active   = triggered
        self.state.reason   = reason
        self.state.count    = count
        self.state.severity = severity

        # ── Draw overlay if triggered ─────────────────────────
        if triggered:
            frame = self._draw_alert_overlay(frame, reason, severity, count)

            # Only notify if outside cooldown window
            cooldown_ok = (now - self._last_alert_time) >= self.cooldown_sec
            if cooldown_ok:
                self._last_alert_time = now
                self._fire_notifications(reason, count, severity)
                if self.event_logger:
                    self.event_logger.log(
                        event_type=severity.upper() + "_ALERT",
                        count=count,
                        zone=", ".join(z.zone_id for z in overcrowded_zones),
                        description=reason,
                        severity=severity,
                    )
        return frame, self.state

    # ─────────────────────────────────────────────────────────
    def _draw_alert_overlay(
        self,
        frame:    np.ndarray,
        reason:   str,
        severity: str,
        count:    int,
    ) -> np.ndarray:
        """Render pulsing red overlay + warning banner on frame."""
        h, w = frame.shape[:2]
        overlay = frame.copy()

        # Semi-transparent red border
        border = 12
        colour = (0, 0, 230) if severity in ("high", "critical") else (0, 100, 255)
        for thick in range(border, 0, -3):
            alpha = 0.08 + 0.04 * thick
            temp = overlay.copy()
            cv2.rectangle(temp, (0, 0), (w, h), colour, thick * 3)
            overlay = cv2.addWeighted(temp, alpha, overlay, 1 - alpha, 0)

        # Red banner at top
        banner_h = 52
        cv2.rectangle(overlay, (0, 0), (w, banner_h), (0, 0, 200), -1)

        # Warning icon + text (ASCII-safe for cv2.putText)
        sev_label = f"! {severity.upper()} ALERT"
        cv2.putText(
            overlay, sev_label,
            (12, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2,
            cv2.LINE_AA,
        )
        detail = f"{reason}  |  Count: {count}"
        # Truncate if too long
        if len(detail) > 80:
            detail = detail[:77] + "..."
        cv2.putText(
            overlay, detail,
            (12, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 220, 220), 1,
            cv2.LINE_AA,
        )

        # Blend overlay with original
        return cv2.addWeighted(overlay, 0.82, frame, 0.18, 0)

    # ─────────────────────────────────────────────────────────
    def _fire_notifications(self, reason: str, count: int, severity: str) -> None:
        """Dispatch all enabled notification channels in background."""
        from datetime import datetime
        msg = (
            f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
            f"CROWD ALERT ({severity.upper()}): {reason}. Current count: {count}"
        )
        logger.warning(f"[ALERT] {msg}")

        if self.sound_alert and config.ENABLE_SOUND:
            self.sound_alert.play(severity)

        if self.notifier:
            if config.ENABLE_SMS:
                self.notifier.send_sms(msg)
            if config.ENABLE_EMAIL:
                self.notifier.send_email("\U0001f6a8 Crowd Alert", msg)
            if config.ENABLE_TELEGRAM:
                self.notifier.send_telegram(msg)

            # ── Voice call on high / critical alerts ──────────
            _call_severities = {"high", "critical"}
            _min_sev = getattr(config, "CALL_MIN_SEVERITY", "high").lower()
            if _min_sev == "critical":
                _call_severities = {"critical"}
            if getattr(config, "ENABLE_CALL", False) and severity.lower() in _call_severities:
                logger.info(f"[AlertManager] Placing voice call for {severity.upper()} alert")
                self.notifier.send_call(reason, severity)

    # ─────────────────────────────────────────────────────────
    def update_threshold(self, new_threshold: int) -> None:
        self.crowd_threshold = new_threshold
        logger.info(f"[AlertManager] Crowd threshold updated → {new_threshold}")
