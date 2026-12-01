"""
app.py
───────
Flask web dashboard server for the Crowd Management System.

Endpoints:
  GET  /                – Serve the live dashboard HTML
  GET  /video_feed      – MJPEG streaming endpoint
  GET  /api/stats       – JSON: live count, density, alert state, zones
  GET  /api/history     – JSON: last N alert events
  GET  /api/export      – Download logs/events.csv
  POST /api/threshold   – Update crowd threshold at runtime
  GET  /api/settings    – Return current alert settings (email, phone)
  POST /api/settings    – Update alert settings and persist to .env

Run standalone:  python app.py
Or imported by   main.py which injects the shared pipeline state.
"""

import csv
import io
import logging
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
from flask import Flask, Response, jsonify, render_template, request, send_file

import config
from utils.logger import setup_logging
from alerts import report_generator

setup_logging()
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = config.FLASK_SECRET_KEY

# ─────────────────────────────────────────────────────────────
# Shared state – written by the detection thread, read by Flask
# ─────────────────────────────────────────────────────────────
class SharedState:
    """Thread-safe container for live pipeline metrics."""

    def __init__(self):
        self._lock         = threading.Lock()
        self.frame_jpg     = b""          # latest JPEG-encoded frame
        self.count         = 0            # current person count
        self.total_unique  = 0            # session unique count
        self.max_density   = 0.0          # max zone density (people/m²)
        self.alert_active  = False
        self.alert_reason  = ""
        self.alert_severity= "low"
        self.zones         = []           # list of zone dicts
        self.fps_live      = 0.0
        self.behavior_flags= []           # recent behavior event descriptions
        self.running        = True

    def update_frame(self, frame_jpg: bytes) -> None:
        with self._lock:
            self.frame_jpg = frame_jpg

    def update_metrics(self, **kwargs) -> None:
        with self._lock:
            for k, v in kwargs.items():
                setattr(self, k, v)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "count":          self.count,
                "total_unique":   self.total_unique,
                "max_density":    round(self.max_density, 3),
                "alert_active":   self.alert_active,
                "alert_reason":   self.alert_reason,
                "alert_severity": self.alert_severity,
                "zones":          self.zones,
                "fps":            round(self.fps_live, 1),
                "behavior_flags": self.behavior_flags,
                "timestamp":      datetime.now().strftime("%H:%M:%S"),
            }


# Global shared state (imported / mutated by main.py)
state = SharedState()


# ─────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template(
        "index.html",
        crowd_threshold=config.CROWD_THRESHOLD,
        zone_rows=config.ZONE_ROWS,
        zone_cols=config.ZONE_COLS,
    )


# ── MJPEG video stream ────────────────────────────────────────
def _generate_frames():
    """Generator: yield MJPEG frames for the browser."""
    blank = _blank_frame()
    while True:
        with state._lock:
            jpg = state.frame_jpg
        if not jpg:
            jpg = blank
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        )
        time.sleep(1 / 30)   # cap stream at 30 fps


def _blank_frame() -> bytes:
    """Return a grey placeholder JPEG for pre-boot frames."""
    import numpy as np
    canvas = np.full((360, 640, 3), 40, dtype=np.uint8)
    cv2.putText(
        canvas, "Waiting for video stream...",
        (120, 185), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (160, 160, 160), 2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas, "http://localhost:5000",
        (195, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (80, 80, 80), 1,
        cv2.LINE_AA,
    )
    _, buf = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 70])
    return buf.tobytes()


@app.route("/video_feed")
def video_feed():
    return Response(
        _generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


# ── Stats API ─────────────────────────────────────────────────
@app.route("/api/stats")
def api_stats():
    return jsonify(state.snapshot())


# ── Alert history ─────────────────────────────────────────────
_event_logger = None   # injected by main.py
_notifier      = None   # injected by main.py


@app.route("/api/history")
def api_history():
    n = int(request.args.get("n", 50))
    if _event_logger:
        return jsonify(_event_logger.recent(n))
    return jsonify([])


# ── SMS / Call status ───────────────────────────────────────────
@app.route("/api/sms_status")
def api_sms_status():
    """Return recent SMS and voice call send history."""
    if _notifier:
        return jsonify(_notifier.sms_history())
    return jsonify([])


# ── On-demand SMS report ────────────────────────────────────────
@app.route("/api/send_report", methods=["POST"])
def api_send_report():
    """Generate an SMS summary and send it immediately."""
    if not _event_logger:
        return jsonify({"ok": False, "error": "Event logger not initialised"}), 503
    if not config.ENABLE_SMS:
        return jsonify({"ok": False, "status": "skipped (SMS disabled)"})
    if not _notifier:
        return jsonify({"ok": False, "error": "Notifier not initialised"}), 503
    summary = report_generator.format_sms_summary(_event_logger)
    _notifier.send_sms(summary)
    return jsonify({"ok": True, "message": summary})


# ── HTML report download ────────────────────────────────────────
@app.route("/api/report")
def api_report():
    """Serve a freshly generated HTML alert report."""
    if not _event_logger:
        return "Event logger not initialised.", 503
    sms_hist = _notifier.sms_history() if _notifier else []
    html = report_generator.generate_html(_event_logger, sms_hist)
    return Response(
        html,
        mimetype="text/html",
        headers={"Content-Disposition": "attachment; filename=crowd_report.html"},
    )


# ── Report stats JSON ───────────────────────────────────────────
@app.route("/api/report_stats")
def api_report_stats():
    """Return aggregated alert statistics as JSON."""
    if not _event_logger:
        return jsonify({"error": "Event logger not initialised"}), 503
    return jsonify(_event_logger.summary_stats())


# ── CSV export ────────────────────────────────────────────────
@app.route("/api/export")
def api_export():
    log_path = config.LOG_FILE
    try:
        return send_file(
            log_path,
            mimetype="text/csv",
            as_attachment=True,
            download_name="crowd_events.csv",
        )
    except FileNotFoundError:
        # Return empty CSV
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["timestamp", "event_type", "count", "zone",
                         "description", "severity"])
        output.seek(0)
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment;filename=crowd_events.csv"},
        )


# ── Runtime threshold update ──────────────────────────────────
@app.route("/api/threshold", methods=["POST"])
def api_threshold():
    data = request.get_json(force=True, silent=True) or {}
    try:
        new_val = int(data.get("threshold", config.CROWD_THRESHOLD))
        config.CROWD_THRESHOLD = new_val
        if _alert_mgr:
            _alert_mgr.update_threshold(new_val)
        logger.info(f"[API] Crowd threshold updated → {new_val}")
        return jsonify({"ok": True, "threshold": new_val})
    except (ValueError, TypeError) as e:
        return jsonify({"ok": False, "error": str(e)}), 400


# ── Settings: GET / POST ───────────────────────────────────────
_ENV_PATH = Path(__file__).parent / ".env"

def _read_env_lines() -> list[str]:
    """Read .env lines, creating the file if it doesn't exist."""
    if not _ENV_PATH.exists():
        example = _ENV_PATH.parent / ".env.example"
        if example.exists():
            _ENV_PATH.write_text(example.read_text())
        else:
            _ENV_PATH.write_text("")
    return _ENV_PATH.read_text().splitlines(keepends=True)


def _write_env_key(key: str, value: str) -> None:
    """Update or append a key=value pair in .env."""
    lines = _read_env_lines()
    pattern = re.compile(rf"^{re.escape(key)}\s*=")
    updated = False
    new_lines = []
    for line in lines:
        if pattern.match(line):
            new_lines.append(f"{key}={value}\n")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{key}={value}\n")
    _ENV_PATH.write_text("".join(new_lines))


@app.route("/api/settings", methods=["GET"])
def api_settings_get():
    """Return current alert contact settings."""
    return jsonify({
        "to_number":      config.TWILIO_TO,
        "alert_email_to": config.ALERT_EMAIL_TO,
        "smtp_user":      config.SMTP_USER,
        "smtp_password":  "*****" if config.SMTP_PASSWORD else "",
        "enable_sms":     config.ENABLE_SMS,
        "enable_email":   config.ENABLE_EMAIL,
    })


@app.route("/api/settings", methods=["POST"])
def api_settings_post():
    """Update alert contact settings at runtime and persist to .env."""
    data = request.get_json(force=True, silent=True) or {}

    mapping = {
        "to_number":      ("TWILIO_TO_NUMBER",  "TWILIO_TO"),
        "alert_email_to": ("ALERT_EMAIL_TO",    "ALERT_EMAIL_TO"),
        "smtp_user":      ("SMTP_USER",          "SMTP_USER"),
    }
    bool_mapping = {
        "enable_sms":   ("ENABLE_SMS",   "ENABLE_SMS"),
        "enable_email": ("ENABLE_EMAIL", "ENABLE_EMAIL"),
    }

    changed = []
    for form_key, (env_key, cfg_attr) in mapping.items():
        if form_key in data and data[form_key] != "":
            val = str(data[form_key]).strip()
            setattr(config, cfg_attr, val)
            _write_env_key(env_key, val)
            changed.append(form_key)

    # SMTP password – only update if not the placeholder
    if "smtp_password" in data and data["smtp_password"] not in ("", "*****"):
        val = str(data["smtp_password"]).strip()
        config.SMTP_PASSWORD = val
        _write_env_key("SMTP_PASSWORD", val)
        changed.append("smtp_password")

    for form_key, (env_key, cfg_attr) in bool_mapping.items():
        if form_key in data:
            val = bool(data[form_key])
            setattr(config, cfg_attr, val)
            _write_env_key(env_key, "true" if val else "false")
            changed.append(form_key)

    logger.info(f"[API] Settings updated: {changed}")
    return jsonify({"ok": True, "updated": changed})


# ─────────────────────────────────────────────────────────────
_alert_mgr = None   # injected by main.py


def inject_components(event_logger, notifier=None, alert_mgr=None) -> None:
    """Called by main.py to share the EventLogger, Notifier, and AlertManager with the Flask API."""
    global _event_logger, _notifier, _alert_mgr
    _event_logger = event_logger
    _notifier     = notifier
    _alert_mgr    = alert_mgr


def inject_logger(event_logger) -> None:
    """Backwards-compatible alias for inject_components."""
    inject_components(event_logger)


def run_dashboard(debug: bool = False) -> None:
    """Launch Flask in a daemon thread (called from main.py)."""
    t = threading.Thread(
        target=lambda: app.run(
            host=config.FLASK_HOST,
            port=config.FLASK_PORT,
            debug=debug,
            use_reloader=False,
            threaded=True,
        ),
        daemon=True,
        name="FlaskDashboard",
    )
    t.start()
    logger.info(
        f"[Dashboard] Started → http://localhost:{config.FLASK_PORT}"
    )


# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("Starting dashboard in standalone mode (no video feed).")
    app.run(host=config.FLASK_HOST, port=config.FLASK_PORT, debug=True)
