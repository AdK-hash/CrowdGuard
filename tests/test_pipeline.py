"""
tests/test_pipeline.py
──────────────────────
Unit tests for core CrowdGuard pipeline components:
  • AlertManager threshold triggering and severity logging
  • ZoneAnalyzer grid rendering
  • VideoSource finite video file reading and EOF handling
  • Environment-backed alert channel flags in config
"""

import importlib
import os
import sys
import tempfile
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config  # noqa: E402
from alerts.alert_manager import AlertManager  # noqa: E402
from core.zone_analyzer import ZoneAnalyzer  # noqa: E402
from utils.logger import EventLogger  # noqa: E402
from utils.video_source import VideoSource  # noqa: E402


class TestAlertManagerAndConfig(unittest.TestCase):

    def test_threshold_triggers_at_exact_limit_and_logs_severity(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
        tmp.close()
        try:
            el = EventLogger(log_file=tmp.name)
            am = AlertManager(
                crowd_threshold=5,
                density_threshold=10.0,
                cooldown_sec=0,
                event_logger=el,
                notifier=None,
                sound_alert=None,
            )
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            _, state = am.evaluate(frame, count=5, zones=[], behavior_events=[])
            self.assertTrue(state.active)
            self.assertEqual(state.severity, "medium")

            recent = el.recent(10)
            self.assertEqual(len(recent), 1)
            self.assertEqual(recent[0]["severity"], "medium")
            stats = el.summary_stats()
            self.assertEqual(stats["by_severity"]["medium"], 1)
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)

    def test_zone_draw_preserves_frame_exposure(self):
        za = ZoneAnalyzer(frame_w=320, frame_h=240, rows=2, cols=2)
        za.update([])  # all zones nominal (alpha=0.08)
        frame = np.full((240, 320, 3), 200, dtype=np.uint8)
        out = za.draw_zones(frame.copy())
        sample_px = out[180, 240]  # center of R1C1 (x: 160..320, y: 120..240)
        self.assertLessEqual(int(sample_px[0]), 190)
        self.assertLessEqual(int(sample_px[1]), 205)
        self.assertLessEqual(int(sample_px[2]), 195)

    def test_config_reads_alert_channel_env_flags(self):
        old_sms = os.environ.get("ENABLE_SMS")
        old_email = os.environ.get("ENABLE_EMAIL")
        try:
            os.environ["ENABLE_SMS"] = "true"
            os.environ["ENABLE_EMAIL"] = "true"
            importlib.reload(config)
            self.assertTrue(config.ENABLE_SMS)
            self.assertTrue(config.ENABLE_EMAIL)
        finally:
            if old_sms is None:
                os.environ.pop("ENABLE_SMS", None)
            else:
                os.environ["ENABLE_SMS"] = old_sms
            if old_email is None:
                os.environ.pop("ENABLE_EMAIL", None)
            else:
                os.environ["ENABLE_EMAIL"] = old_email
            importlib.reload(config)


class TestVideoSourceEOF(unittest.TestCase):

    def test_video_file_reads_all_frames_and_sets_eof(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".avi", delete=False)
        tmp.close()
        try:
            writer = cv2.VideoWriter(
                tmp.name,
                cv2.VideoWriter_fourcc(*"MJPG"),
                10.0,
                (160, 120),
            )
            self.assertTrue(writer.isOpened())
            for i in range(5):
                frame = np.full((120, 160, 3), i * 30, dtype=np.uint8)
                writer.write(frame)
            writer.release()

            vs = VideoSource(source=tmp.name, resize_w=None, buffer_size=2)
            read_count = 0
            while not vs.eof:
                ret, frame = vs.read()
                if ret and frame is not None:
                    read_count += 1
            vs.release()

            self.assertEqual(read_count, 5)
            self.assertTrue(vs.eof)
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
