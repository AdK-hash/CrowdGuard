"""
alerts/report_generator.py
───────────────────────────
Generates human-readable HTML alert reports and short SMS summaries
from the EventLogger's in-memory buffer.

Public API
──────────
  generate_html(event_logger, sms_history)  → str   (full HTML page)
  save_report(event_logger, sms_history)    → str   (saved path)
  format_sms_summary(event_logger)          → str   (≤160 chars for SMS)
"""

from __future__ import annotations

import logging
import os
from datetime import datetime

import config

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
_SEVERITY_COLOR = {
    "low":      "#28a745",
    "medium":   "#fd7e14",
    "high":     "#dc3545",
    "critical": "#6f0000",
}

_BADGE_CSS = {
    "low":      "background:#28a745; color:#fff",
    "medium":   "background:#fd7e14; color:#fff",
    "high":     "background:#dc3545; color:#fff",
    "critical": "background:#6f0000; color:#fff",
}


# ─────────────────────────────────────────────────────────────
def format_sms_summary(event_logger) -> str:
    """
    Return a ≤ 160-char SMS summary of the current session.

    Args:
        event_logger: EventLogger instance
    """
    stats  = event_logger.summary_stats()
    total  = stats.get("total_alerts", 0)
    peak   = stats.get("peak_count", 0)
    high   = stats.get("by_severity", {}).get("high", 0)
    crit   = stats.get("by_severity", {}).get("critical", 0)
    ts     = datetime.now().strftime("%H:%M")
    msg = (
        f"📊 CrowdGuard @ {ts} | "
        f"Alerts:{total} High:{high} Crit:{crit} | "
        f"Peak:{peak} people"
    )
    return msg[:160]


# ─────────────────────────────────────────────────────────────
def generate_html(event_logger, sms_history: list[dict] | None = None) -> str:
    """
    Build a complete HTML report from live event data.

    Args:
        event_logger:  EventLogger instance
        sms_history:   list of send records from SmsNotifier.get_history()

    Returns:
        HTML string ready to send as a response or write to disk.
    """
    sms_history = sms_history or []
    stats       = event_logger.summary_stats()
    events      = list(reversed(event_logger.recent(500)))  # oldest → newest

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ── Summary cards ─────────────────────────────────────────
    total     = stats.get("total_alerts", 0)
    peak      = stats.get("peak_count", 0)
    high_cnt  = stats.get("by_severity", {}).get("high", 0)
    crit_cnt  = stats.get("by_severity", {}).get("critical", 0)
    med_cnt   = stats.get("by_severity", {}).get("medium", 0)
    top_zone  = stats.get("top_zone", "—")
    first_ts  = stats.get("first_ts", "—")
    last_ts   = stats.get("last_ts", "—")

    cards_html = f"""
    <div class="cards">
      <div class="card"><div class="card-val">{total}</div><div class="card-lbl">Total Alerts</div></div>
      <div class="card danger"><div class="card-val">{crit_cnt}</div><div class="card-lbl">Critical</div></div>
      <div class="card warn"><div class="card-val">{high_cnt}</div><div class="card-lbl">High</div></div>
      <div class="card info"><div class="card-val">{med_cnt}</div><div class="card-lbl">Medium</div></div>
      <div class="card blue"><div class="card-val">{peak}</div><div class="card-lbl">Peak Count</div></div>
      <div class="card grey"><div class="card-val">{top_zone}</div><div class="card-lbl">Top Zone</div></div>
    </div>"""

    # ── Alert events table ────────────────────────────────────
    rows_html = ""
    for ev in events:
        sev   = ev.get("severity", "low").lower()
        color = _SEVERITY_COLOR.get(sev, "#6c757d")
        badge = _BADGE_CSS.get(sev, "background:#6c757d;color:#fff")
        rows_html += f"""
        <tr>
          <td style="white-space:nowrap">{ev.get("timestamp","")}</td>
          <td><span class="badge" style="{badge}">{sev.upper()}</span></td>
          <td>{ev.get("event_type","")}</td>
          <td>{ev.get("zone","—")}</td>
          <td>{ev.get("description","")}</td>
          <td style="text-align:center;font-weight:600;color:{color}">{ev.get("count","")}</td>
        </tr>"""

    events_table = f"""
    <table>
      <thead>
        <tr>
          <th>Timestamp</th><th>Severity</th><th>Event Type</th>
          <th>Zone</th><th>Description</th><th>Count</th>
        </tr>
      </thead>
      <tbody>
        {"<tr><td colspan='6' style='text-align:center;color:#888'>No events recorded yet.</td></tr>" if not events else rows_html}
      </tbody>
    </table>"""

    # ── SMS / Call history table ──────────────────────────────
    sms_rows = ""
    for rec in sms_history[:50]:
        status     = rec.get("status", "")
        status_cls = "ok" if status in ("sent", "initiated") else ("warn" if status == "pending" else "err")
        sms_rows += f"""
        <tr>
          <td style="white-space:nowrap">{rec.get("timestamp","")}</td>
          <td><span class="badge badge-{status_cls}">{rec.get("type","sms").upper()}</span></td>
          <td>{rec.get("to","")}</td>
          <td style="max-width:300px;word-break:break-all">{rec.get("body","")}</td>
          <td><span class="badge badge-{status_cls}">{status.upper()}</span></td>
          <td style="max-width:200px;word-break:break-all;color:#dc3545">{rec.get("error","")}</td>
        </tr>"""

    sms_table = f"""
    <table>
      <thead>
        <tr><th>Timestamp</th><th>Type</th><th>To</th><th>Message</th><th>Status</th><th>Error</th></tr>
      </thead>
      <tbody>
        {"<tr><td colspan='6' style='text-align:center;color:#888'>No SMS / calls sent yet.</td></tr>" if not sms_history else sms_rows}
      </tbody>
    </table>"""

    # ── Full HTML document ────────────────────────────────────
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CrowdGuard – Alert Report</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#0f1117;color:#e0e0e0;padding:24px}}
  h1{{font-size:1.8rem;font-weight:700;color:#fff;margin-bottom:4px}}
  h2{{font-size:1.1rem;font-weight:600;color:#aaa;margin:28px 0 10px;border-left:4px solid #e63946;padding-left:10px}}
  .meta{{color:#676f7b;font-size:.85rem;margin-bottom:24px}}
  .cards{{display:flex;flex-wrap:wrap;gap:14px;margin-bottom:28px}}
  .card{{background:#1e2130;border-radius:12px;padding:18px 22px;min-width:130px;flex:1}}
  .card.danger{{border-top:3px solid #dc3545}}
  .card.warn{{border-top:3px solid #fd7e14}}
  .card.info{{border-top:3px solid #20c997}}
  .card.blue{{border-top:3px solid #0d6efd}}
  .card.grey{{border-top:3px solid #6c757d}}
  .card-val{{font-size:2rem;font-weight:800;color:#fff}}
  .card-lbl{{font-size:.75rem;color:#aaa;margin-top:4px;text-transform:uppercase;letter-spacing:.06em}}
  table{{width:100%;border-collapse:collapse;background:#1e2130;border-radius:10px;overflow:hidden;font-size:.85rem;margin-bottom:32px}}
  th{{background:#12151f;color:#9ba3af;font-weight:600;padding:10px 12px;text-align:left}}
  td{{padding:9px 12px;border-bottom:1px solid #262b3a;vertical-align:top}}
  tr:last-child td{{border-bottom:none}}
  tr:hover td{{background:#242840}}
  .badge{{display:inline-block;padding:2px 8px;border-radius:4px;font-size:.75rem;font-weight:700;letter-spacing:.04em}}
  .badge-ok{{background:#155724;color:#d4edda}}
  .badge-warn{{background:#856404;color:#fff3cd}}
  .badge-err{{background:#721c24;color:#f8d7da}}
  @media print{{body{{background:#fff;color:#000}}table,td,th{{border:1px solid #ccc}}}}
</style>
</head>
<body>
<h1>🚦 CrowdGuard — Alert Report</h1>
<p class="meta">
  Generated: {generated_at} &nbsp;|&nbsp;
  Period: {first_ts} → {last_ts} &nbsp;|&nbsp;
  Threshold: {config.CROWD_THRESHOLD} people
</p>

{cards_html}

<h2>Alert Events</h2>
{events_table}

<h2>SMS &amp; Voice Call Delivery Log</h2>
{sms_table}

<footer style="margin-top:16px;color:#444;font-size:.77rem">
  CrowdGuard AI Crowd Management System &copy; {datetime.now().year}
</footer>
</body>
</html>"""

    return html


# ─────────────────────────────────────────────────────────────
def save_report(event_logger, sms_history: list[dict] | None = None) -> str:
    """
    Generate an HTML report and save it to REPORT_DIR.

    Returns:
        Absolute path to the saved file.
    """
    html       = generate_html(event_logger, sms_history)
    report_dir = getattr(config, "REPORT_DIR", config.LOGS_DIR)
    os.makedirs(report_dir, exist_ok=True)

    fname = datetime.now().strftime("report_%Y%m%d_%H%M%S.html")
    path  = os.path.join(report_dir, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    logger.info(f"[ReportGenerator] Report saved → {path}")
    return os.path.abspath(path)
