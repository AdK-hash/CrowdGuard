"""
utils/logger.py
────────────────
CSV event logger + console logging setup.

  • Writes alert events to logs/events.csv with header auto-detection
  • Provides in-memory buffer of recent events (for dashboard API)
  • Thread-safe writes via threading.Lock
"""

import csv
import logging
import os
import threading
from collections import deque
from datetime import datetime

import pytz

import config

# ─────────────────────────────────────────────────────────────
# Module-level console logging config
# ─────────────────────────────────────────────────────────────
LOG_FMT = "%(asctime)s  %(levelname)-8s  %(name)s  →  %(message)s"
DATE_FMT = "%H:%M:%S"

def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logger with a clean, coloured-style format."""
    logging.basicConfig(level=level, format=LOG_FMT, datefmt=DATE_FMT)
    logging.getLogger("ultralytics").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


# ─────────────────────────────────────────────────────────────
CSV_FIELDS = ["timestamp", "event_type", "count", "zone", "description", "severity"]
IST = pytz.timezone("Asia/Kolkata")


class EventLogger:
    """
    Thread-safe CSV + in-memory event logger.

    Args:
        log_file    (str): Path to CSV output file
        max_memory  (int): Maximum in-memory events retained
    """

    def __init__(
        self,
        log_file: str = config.LOG_FILE,
        max_memory: int = config.MAX_HISTORY_ROWS,
    ):
        self.log_file   = log_file
        self._lock      = threading.Lock()
        self._buffer: deque[dict] = deque(maxlen=max_memory)
        self._logger    = logging.getLogger(__name__)

        # Create/verify CSV file
        self._init_csv()

    # ─────────────────────────────────────────────────────────
    def _init_csv(self) -> None:
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
        if not os.path.exists(self.log_file):
            with open(self.log_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
                writer.writeheader()
            self._logger.info(f"[Logger] CSV log created: {self.log_file}")

    # ─────────────────────────────────────────────────────────
    def log(
        self,
        event_type:  str,
        count:       int,
        zone:        str = "",
        description: str = "",
        severity:    str = "info",
    ) -> dict:
        """
        Write a single event to CSV and buffer.

        Returns the event dict (useful for immediate API response).
        """
        now_ist = datetime.now(IST)
        event = {
            "timestamp":   now_ist.strftime("%Y-%m-%d %H:%M:%S %Z"),
            "event_type":  event_type,
            "count":       count,
            "zone":        zone,
            "description": description,
            "severity":    severity,
        }

        with self._lock:
            self._buffer.append(event)
            try:
                with open(self.log_file, "a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
                    writer.writerow(event)
            except OSError as e:
                self._logger.error(f"[Logger] CSV write error: {e}")

        return event

    # ─────────────────────────────────────────────────────────
    def recent(self, n: int = 50) -> list[dict]:
        """Return the n most recent events (newest first)."""
        with self._lock:
            events = list(self._buffer)
        return list(reversed(events))[:n]

    # ─────────────────────────────────────────────────────────
    def summary_stats(self) -> dict:
        """
        Aggregate statistics across all buffered events.

        Returns:
            {
              "total_alerts": int,
              "by_severity":  {"low": int, "medium": int, "high": int, "critical": int},
              "peak_count":   int,
              "top_zone":     str,
              "first_ts":     str,
              "last_ts":      str,
            }
        """
        with self._lock:
            events = list(self._buffer)
        if not events:
            return {
                "total_alerts": 0,
                "by_severity":  {"low": 0, "medium": 0, "high": 0, "critical": 0},
                "peak_count":   0,
                "top_zone":     "—",
                "first_ts":     "—",
                "last_ts":      "—",
            }

        by_severity: dict[str, int] = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        zone_counts: dict[str, int] = {}
        peak = 0
        for ev in events:
            sev = ev.get("severity", "low").lower()
            by_severity[sev] = by_severity.get(sev, 0) + 1
            try:
                c = int(ev.get("count", 0))
                if c > peak:
                    peak = c
            except (ValueError, TypeError):
                pass
            for z in ev.get("zone", "").split(","):
                z = z.strip()
                if z:
                    zone_counts[z] = zone_counts.get(z, 0) + 1

        top_zone = max(zone_counts, key=zone_counts.get) if zone_counts else "—"
        return {
            "total_alerts": len(events),
            "by_severity":  by_severity,
            "peak_count":   peak,
            "top_zone":     top_zone,
            "first_ts":     events[0].get("timestamp", "—"),
            "last_ts":      events[-1].get("timestamp", "—"),
        }

    # ─────────────────────────────────────────────────────────
    def export_path(self) -> str:
        """Return absolute path to the CSV log file."""
        return os.path.abspath(self.log_file)
