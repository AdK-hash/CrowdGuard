"""
alerts/notifier.py
───────────────────────
Multi-channel notification dispatcher.

Channels:
  • Twilio SMS   – via SmsNotifier (with retry + history)
  • Voice Call   – via SmsNotifier.send_call() (TwiML <Say>)
  • SMTP Email   – requires SMTP_* env vars
  • Telegram Bot – requires TELEGRAM_* env vars

All network calls are fire-and-forget (daemon threads) to avoid
blocking the detection pipeline.
"""

import logging
import smtplib
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import requests

import config
from alerts.sms_notifier import SmsNotifier

logger = logging.getLogger(__name__)

# Module-level shared SmsNotifier instance
_sms = SmsNotifier()


class Notifier:
    """Send alerts over SMS, Voice Call, Email, and Telegram."""

    def __init__(self):
        self._sms = _sms   # share the same history deque

    # ─────────────────────────────────────────────────────────
    def send_sms(self, message: str) -> None:
        """Send SMS via Twilio (non-blocking, with retry)."""
        if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN
                and config.TWILIO_FROM and config.TWILIO_TO):
            logger.warning("[Notifier] Twilio credentials not configured – SMS skipped.")
            return
        self._sms.send_sms(message)

    # ─────────────────────────────────────────────────────────
    def send_call(self, reason: str, severity: str = "high") -> None:
        """Place an outbound voice call via Twilio (non-blocking, with retry)."""
        if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN
                and config.TWILIO_FROM and config.TWILIO_TO):
            logger.warning("[Notifier] Twilio credentials not configured – Call skipped.")
            return
        self._sms.send_call(reason, severity)

    # ─────────────────────────────────────────────────────────
    def sms_history(self) -> list[dict]:
        """Return recent SMS + Call send records (newest first)."""
        return self._sms.get_history()

    # ─────────────────────────────────────────────────────────
    def send_email(self, subject: str, body: str) -> None:
        """Send email via SMTP (non-blocking)."""
        t = threading.Thread(
            target=self._send_email_sync, args=(subject, body), daemon=True
        )
        t.start()

    def _send_email_sync(self, subject: str, body: str) -> None:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"]    = config.SMTP_USER
            msg["To"]      = config.ALERT_EMAIL_TO

            text_part = MIMEText(body, "plain")
            html_body = f"""
            <html><body>
            <h2 style="color:red;">🚨 Crowd Management Alert</h2>
            <pre style="font-family:monospace;background:#f4f4f4;padding:12px;">{body}</pre>
            <p style="color:gray;font-size:12px;">Sent by CrowdGuard AI System</p>
            </body></html>
            """
            html_part = MIMEText(html_body, "html")
            msg.attach(text_part)
            msg.attach(html_part)

            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
                server.ehlo()
                server.starttls()
                server.login(config.SMTP_USER, config.SMTP_PASSWORD)
                server.sendmail(config.SMTP_USER, config.ALERT_EMAIL_TO, msg.as_string())
            logger.info(f"[Notifier] Email sent → {config.ALERT_EMAIL_TO}")
        except Exception as e:
            logger.error(f"[Notifier] Email error: {e}")

    # ─────────────────────────────────────────────────────────
    def send_telegram(self, message: str) -> None:
        """Send Telegram message via Bot API (non-blocking)."""
        t = threading.Thread(
            target=self._send_telegram_sync, args=(message,), daemon=True
        )
        t.start()

    def _send_telegram_sync(self, message: str) -> None:
        try:
            url = (
                f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"
                f"/sendMessage"
            )
            payload = {
                "chat_id":    config.TELEGRAM_CHAT_ID,
                "text":       message,
                "parse_mode": "HTML",
            }
            resp = requests.post(url, json=payload, timeout=10)
            if resp.status_code == 200:
                logger.info("[Notifier] Telegram message sent ✓")
            else:
                logger.warning(
                    f"[Notifier] Telegram failed: {resp.status_code} {resp.text}"
                )
        except Exception as e:
            logger.error(f"[Notifier] Telegram error: {e}")
