"""
alerts/sms_notifier.py
───────────────────────
Production-grade Twilio SMS + Voice Call dispatcher.

Features
────────
  • SMS via Twilio Messaging API
  • Voice Call via Twilio Voice (TwiML <Say>) for HIGH/CRITICAL alerts
  • Up to 3 retries with exponential back-off (1 s → 2 s → 4 s)
  • Thread-safe send history (last 100 records, type: "sms" | "call")
  • Non-blocking – every dispatch runs in a daemon thread
  • Rich message template helpers

Environment variables required (set in .env):
  TWILIO_ACCOUNT_SID   – Your Twilio Account SID
  TWILIO_AUTH_TOKEN    – Your Twilio Auth Token
  TWILIO_FROM_NUMBER   – Twilio phone number (SMS-capable)
  TWILIO_TO_NUMBER     – Destination phone number
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime
from typing import Deque

import config

logger = logging.getLogger(__name__)

_SEVERITY_EMOJI = {
    "low":      "🟡",
    "medium":   "🟠",
    "high":     "🔴",
    "critical": "🚨",
}


# ─────────────────────────────────────────────────────────────
def format_alert_message(reason: str, count: int, severity: str) -> str:
    """
    Return a concise SMS alert body (≤ 160 chars).

    Example::

        🔴 HIGH ALERT | CrowdGuard
        Crowd threshold exceeded: 15 people. Count: 15
        2026-03-01 11:45:00 IST
    """
    emoji  = _SEVERITY_EMOJI.get(severity.lower(), "⚠️")
    ts     = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    header = f"{emoji} {severity.upper()} ALERT | CrowdGuard"
    body   = f"{reason}. Count: {count}"
    msg    = f"{header}\n{body}\n{ts}"
    # Truncate to 160 chars (single SMS segment)
    return msg[:160]


def format_report_message(stats: dict) -> str:
    """
    Return a concise SMS report body (≤ 160 chars).

    Args:
        stats: dict from EventLogger.summary_stats()
    """
    total   = stats.get("total_alerts", 0)
    peak    = stats.get("peak_count", 0)
    high    = stats.get("by_severity", {}).get("high", 0)
    crit    = stats.get("by_severity", {}).get("critical", 0)
    ts      = datetime.now().strftime("%H:%M")
    msg = (
        f"📊 CrowdGuard Report @ {ts}\n"
        f"Alerts: {total} | High: {high} | Critical: {crit}\n"
        f"Peak count: {peak} people"
    )
    return msg[:160]


def format_call_twiml(reason: str, severity: str) -> str:
    """
    Return Twilio TwiML XML that speaks the alert out loud.

    Twilio uses this XML when answering an outbound call.
    """
    safe_reason  = reason.replace("&", "and").replace("<", "").replace(">", "")
    safe_sev     = severity.upper()
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
        "<Response>"
        f"<Say voice=\"Polly.Amy\" language=\"en-GB\">"
        f"ALERT. ALERT. This is CrowdGuard A I. "
        f"A {safe_sev} severity crowd alert has been triggered. "
        f"{safe_reason}. "
        f"Please take immediate action. "
        f"This message will repeat once."
        "</Say>"
        "<Pause length=\"1\"/>"
        f"<Say voice=\"Polly.Amy\" language=\"en-GB\">"
        f"Repeating: {safe_sev} crowd alert. {safe_reason}."
        "</Say>"
        "</Response>"
    )


# ─────────────────────────────────────────────────────────────
class SmsNotifier:
    """
    Thread-safe Twilio SMS and Voice Call dispatcher.

    Args:
        max_history (int): Maximum send records kept in memory.
        max_retries (int): Attempts per message before giving up.
    """

    def __init__(self, max_history: int = 100, max_retries: int = 3):
        self._history: Deque[dict] = deque(maxlen=max_history)
        self._lock       = threading.Lock()
        self._max_retries = max_retries

    # ── Public non-blocking interface ─────────────────────────
    def send_sms(self, message: str) -> None:
        """Dispatch an SMS in a daemon thread (non-blocking)."""
        t = threading.Thread(
            target=self._send_sms_sync, args=(message,), daemon=True,
            name="SMSSend"
        )
        t.start()

    def send_call(self, reason: str, severity: str = "high") -> None:
        """Place an outbound voice call in a daemon thread (non-blocking)."""
        t = threading.Thread(
            target=self._send_call_sync, args=(reason, severity), daemon=True,
            name="CallSend"
        )
        t.start()

    def get_history(self) -> list[dict]:
        """Return a copy of the send history (newest first)."""
        with self._lock:
            return list(reversed(self._history))

    # ── Internal sync implementations ────────────────────────
    def _send_sms_sync(self, message: str) -> None:
        record: dict = {
            "type":      "sms",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "to":        config.TWILIO_TO,
            "body":      message[:80] + "…" if len(message) > 80 else message,
            "status":    "pending",
            "sid":       "",
            "error":     "",
        }
        try:
            from twilio.rest import Client  # noqa: PLC0415
            client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
            for attempt in range(1, self._max_retries + 1):
                try:
                    msg = client.messages.create(
                        body=message,
                        from_=config.TWILIO_FROM,
                        to=config.TWILIO_TO,
                    )
                    record["status"] = "sent"
                    record["sid"]    = msg.sid
                    logger.info(f"[SmsNotifier] SMS sent ✓ SID={msg.sid}")
                    break
                except Exception as exc:
                    record["error"] = str(exc)
                    if attempt < self._max_retries:
                        wait = 2 ** (attempt - 1)   # 1s, 2s, 4s
                        logger.warning(
                            f"[SmsNotifier] SMS attempt {attempt} failed – retrying in {wait}s: {exc}"
                        )
                        time.sleep(wait)
                    else:
                        record["status"] = "failed"
                        logger.error(f"[SmsNotifier] SMS failed after {self._max_retries} attempts: {exc}")
        except ImportError:
            record["status"] = "skipped"
            record["error"]  = "twilio package not installed"
            logger.warning("[SmsNotifier] twilio not installed – SMS skipped.")
        finally:
            with self._lock:
                self._history.append(record)

    def _send_call_sync(self, reason: str, severity: str) -> None:
        record: dict = {
            "type":      "call",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "to":        config.TWILIO_TO,
            "body":      f"[CALL] {severity.upper()}: {reason}"[:80],
            "status":    "pending",
            "sid":       "",
            "error":     "",
        }
        try:
            from twilio.rest import Client  # noqa: PLC0415
            client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
            twiml  = format_call_twiml(reason, severity)
            for attempt in range(1, self._max_retries + 1):
                try:
                    call = client.calls.create(
                        twiml=twiml,
                        from_=config.TWILIO_FROM,
                        to=config.TWILIO_TO,
                    )
                    record["status"] = "initiated"
                    record["sid"]    = call.sid
                    logger.info(f"[SmsNotifier] Voice call initiated ✓ SID={call.sid}")
                    break
                except Exception as exc:
                    record["error"] = str(exc)
                    if attempt < self._max_retries:
                        wait = 2 ** (attempt - 1)
                        logger.warning(
                            f"[SmsNotifier] Call attempt {attempt} failed – retrying in {wait}s: {exc}"
                        )
                        time.sleep(wait)
                    else:
                        record["status"] = "failed"
                        logger.error(f"[SmsNotifier] Call failed after {self._max_retries} attempts: {exc}")
        except ImportError:
            record["status"] = "skipped"
            record["error"]  = "twilio package not installed"
            logger.warning("[SmsNotifier] twilio not installed – Call skipped.")
        finally:
            with self._lock:
                self._history.append(record)
