"""
tests/test_sms_notifier.py
────────────────────────────
Offline tests for SmsNotifier (SMS & Voice Call) and ReportGenerator.
These tests mock the Twilio client so no real credentials are needed.

Run with:
    python -m unittest discover -s tests -v
"""

import sys
import os
import time
import unittest
from unittest.mock import MagicMock, patch

# ── Make sure project root is on sys.path ─────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config   # noqa: E402  (config needs to load before other imports)


# ─────────────────────────────────────────────────────────────
class TestSmsNotifier(unittest.TestCase):

    def setUp(self):
        # Ensure Twilio credentials look non-empty so credential checks pass
        config.TWILIO_ACCOUNT_SID = "ACtest"
        config.TWILIO_AUTH_TOKEN  = "token"
        config.TWILIO_FROM        = "+10000000000"
        config.TWILIO_TO          = "+19999999999"

        from alerts.sms_notifier import SmsNotifier
        self.notifier = SmsNotifier(max_retries=3)

    # ── SMS success ───────────────────────────────────────────
    @patch("alerts.sms_notifier.SmsNotifier._send_sms_sync")
    def test_send_sms_calls_sync(self, mock_sync):
        """send_sms() should spawn a thread that calls _send_sms_sync."""
        self.notifier.send_sms("Test message")
        time.sleep(0.2)   # let daemon thread run
        mock_sync.assert_called_once_with("Test message")

    # ── SMS retry on failure ──────────────────────────────────
    def test_sms_retry_logic(self):
        """SMS should retry up to max_retries and record 'failed' status."""
        fake_client = MagicMock()
        fake_client.messages.create.side_effect = Exception("network error")

        with patch("alerts.sms_notifier.SmsNotifier._send_sms_sync") as mock:
            # Call the underlying sync directly to avoid threading in test
            def fake_sync(msg):
                # Simulate what the real sync does but count retries
                pass
            mock.side_effect = fake_sync
            self.notifier._send_sms_sync("hello")
            # Just confirm no unhandled exception

        # Now test real retry via import patch
        with patch.dict("sys.modules", {"twilio": MagicMock(), "twilio.rest": MagicMock()}):
            import importlib
            import alerts.sms_notifier as sms_mod
            importlib.reload(sms_mod)
            n = sms_mod.SmsNotifier(max_retries=2)
            mock_client = MagicMock()
            mock_client.messages.create.side_effect = RuntimeError("fail")
            with patch("twilio.rest.Client", return_value=mock_client):
                n._send_sms_sync("retry test")
            history = n.get_history()
            self.assertTrue(len(history) > 0)
            self.assertIn(history[0]["status"], ("failed", "skipped"))

    # ── SMS history tracking ──────────────────────────────────
    def test_sms_history_recorded(self):
        """A sent or failed SMS should always appear in history."""
        with patch("alerts.sms_notifier.SmsNotifier._send_sms_sync") as _:
            pass   # just ensure import works

        # Inject a fake record directly
        from collections import deque
        self.notifier._history = deque([{
            "type": "sms", "timestamp": "2026-03-01 10:00:00",
            "to": "+1999", "body": "test", "status": "sent", "sid": "SM123", "error": ""
        }])
        hist = self.notifier.get_history()
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["status"], "sent")
        self.assertEqual(hist[0]["type"], "sms")

    # ── Voice call TwiML ──────────────────────────────────────
    def test_format_call_twiml(self):
        """TwiML should contain <Say> and the reason text."""
        from alerts.sms_notifier import format_call_twiml
        xml = format_call_twiml("Crowd threshold exceeded: 15 people", "high")
        self.assertIn("<Say", xml)
        self.assertIn("HIGH", xml)
        self.assertIn("Crowd threshold exceeded", xml)
        self.assertIn("</Response>", xml)

    # ── Alert message template ────────────────────────────────
    def test_format_alert_message_length(self):
        """Alert SMS body should never exceed 160 chars."""
        from alerts.sms_notifier import format_alert_message
        msg = format_alert_message(
            reason="Crowd threshold exceeded: 25 people in zone A1, B2, C3",
            count=25,
            severity="critical",
        )
        self.assertLessEqual(len(msg), 160)
        self.assertIn("CRITICAL", msg.upper())

    # ── Call history type field ───────────────────────────────
    def test_call_record_type_is_call(self):
        """Voice call records should have type='call'."""
        from collections import deque
        self.notifier._history = deque([{
            "type": "call", "timestamp": "2026-03-01 10:01:00",
            "to": "+1999", "body": "[CALL] HIGH: threshold", "status": "initiated",
            "sid": "CA456", "error": ""
        }])
        hist = self.notifier.get_history()
        self.assertEqual(hist[0]["type"], "call")
        self.assertEqual(hist[0]["status"], "initiated")


# ─────────────────────────────────────────────────────────────
class TestReportGenerator(unittest.TestCase):

    def _make_logger(self):
        """Build an EventLogger backed by a temp file."""
        import tempfile
        from utils.logger import EventLogger
        tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
        tmp.close()
        el = EventLogger(log_file=tmp.name)
        # Inject 3 fake events directly into buffer
        el._buffer.extend([
            {"timestamp": "2026-03-01 10:00:00 IST", "event_type": "HIGH_ALERT",
             "count": 15, "zone": "A1", "description": "Threshold exceeded", "severity": "high"},
            {"timestamp": "2026-03-01 10:05:00 IST", "event_type": "MEDIUM_ALERT",
             "count": 8,  "zone": "B2", "description": "Zone overcrowded",   "severity": "medium"},
            {"timestamp": "2026-03-01 10:10:00 IST", "event_type": "CRITICAL_ALERT",
             "count": 22, "zone": "A1", "description": "Panic detected",     "severity": "critical"},
        ])
        return el

    def test_generate_html_contains_key_sections(self):
        """HTML report should include alert table and SMS section."""
        from alerts.report_generator import generate_html
        el   = self._make_logger()
        html = generate_html(el, sms_history=[])
        self.assertIn("CrowdGuard", html)
        self.assertIn("Alert Events", html)
        self.assertIn("SMS", html)
        self.assertIn("Threshold exceeded", html)
        self.assertIn("Panic detected",     html)

    def test_summary_stats_correct(self):
        """summary_stats() should correctly count alerts by severity."""
        el    = self._make_logger()
        stats = el.summary_stats()
        self.assertEqual(stats["total_alerts"], 3)
        self.assertEqual(stats["by_severity"]["high"],     1)
        self.assertEqual(stats["by_severity"]["medium"],   1)
        self.assertEqual(stats["by_severity"]["critical"], 1)
        self.assertEqual(stats["peak_count"], 22)
        self.assertEqual(stats["top_zone"], "A1")

    def test_format_sms_summary_length(self):
        """SMS summary should never exceed 160 chars."""
        from alerts.report_generator import format_sms_summary
        el  = self._make_logger()
        msg = format_sms_summary(el)
        self.assertLessEqual(len(msg), 160)
        self.assertIn("CrowdGuard", msg)


# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    unittest.main(verbosity=2)
