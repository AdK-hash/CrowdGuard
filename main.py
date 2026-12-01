"""
main.py
────────
CLI entry point for the Crowd Management Alerting System.

Usage examples:
  python main.py                             # webcam, small model, dashboard ON
  python main.py --source 0 --model nano     # webcam + lightest model
  python main.py --source video.mp4 --no-display
  python main.py --source rtsp://... --threshold 20 --model medium
  python main.py --no-dashboard              # headless / edge device
  python main.py --save --model nano         # record output.avi + lighter model

Flags:
  --source     Video source (int index | RTSP URL | file path)  [default: 0]
  --model      Model size: nano | small | medium | large         [default: small]
  --threshold  Crowd alert threshold (people count)              [default: 10]
  --no-display Disable OpenCV window (server / headless mode)
  --no-dashboard Skip Flask web dashboard
  --heatmap    Enable heatmap overlay on video window
  --debug      Enable verbose logging
"""

import argparse
import logging
import sys
import time

import cv2
import numpy as np

import config
from utils.logger import setup_logging, EventLogger
from utils.video_source import VideoSource
from core.detector import PersonDetector
from core.tracker import CrowdTracker
from core.zone_analyzer import ZoneAnalyzer
from core.heatmap import HeatmapOverlay
from core.behavior import BehaviorAnalyzer
from alerts.alert_manager import AlertManager
from alerts.notifier import Notifier
from alerts.sound_alert import SoundAlert
from alerts import report_generator
import app as dashboard_app


# ─────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CrowdGuard – Real-Time AI Crowd Management System",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--source",     default=str(config.VIDEO_SOURCE),
                        help="Video source (0=webcam, RTSP URL, or file path)")
    parser.add_argument("--model",      default=config.MODEL_SIZE,
                        choices=["nano", "small", "medium", "large", "xlarge"])
    parser.add_argument("--threshold",  type=int, default=config.CROWD_THRESHOLD,
                        help="Crowd count alert threshold")
    parser.add_argument("--no-display", action="store_true",
                        help="Disable OpenCV preview window")
    parser.add_argument("--no-dashboard", action="store_true",
                        help="Disable Flask web dashboard")
    parser.add_argument("--heatmap",    action="store_true",
                        help="Show heatmap overlay on preview window")
    parser.add_argument("--debug",      action="store_true",
                        help="Enable DEBUG logging")
    parser.add_argument("--sms",        action="store_true",
                        help="Enable SMS alerts via Twilio")
    parser.add_argument("--call",       action="store_true",
                        help="Enable voice call alerts on HIGH/CRITICAL severity")
    parser.add_argument("--sms-report", action="store_true",
                        help="Send periodic SMS summary reports")
    parser.add_argument("--no-save", action="store_true",
                        help="Do not write output video file (higher FPS)")
    parser.add_argument("--save", action="store_true",
                        help="Write processed video to OUTPUT_PATH (overrides config SAVE_OUTPUT=False)")
    return parser.parse_args()


# ─────────────────────────────────────────────────────────────
def main() -> None:
    args = parse_args()

    # ── Logging ───────────────────────────────────────────────
    setup_logging(logging.DEBUG if args.debug else logging.INFO)
    logger = logging.getLogger("main")

    # ── Apply CLI overrides to config ─────────────────────────────────
    config.MODEL_SIZE        = args.model
    config.CROWD_THRESHOLD   = args.threshold
    config.VIDEO_SOURCE      = args.source
    config.DISPLAY_WINDOW    = not args.no_display
    if args.sms:
        config.ENABLE_SMS    = True
    if args.call:
        config.ENABLE_CALL   = True
    if args.sms_report:
        config.SMS_REPORT_ENABLED = True
    if args.no_save:
        config.SAVE_OUTPUT = False
    elif args.save:
        config.SAVE_OUTPUT = True

    logger.info("=" * 60)
    logger.info("  CrowdGuard AI Crowd Management System  v1.0")
    logger.info("=" * 60)
    logger.info(f"  Model    : {config.YOLO_WEIGHTS[args.model]}")
    logger.info(f"  Source   : {args.source}")
    logger.info(f"  Threshold: {args.threshold} people")
    logger.info(f"  Dashboard: {'ON' if not args.no_dashboard else 'OFF'}")
    logger.info(f"  SMS      : {'ON' if config.ENABLE_SMS else 'OFF'}")
    logger.info(f"  Call     : {'ON' if config.ENABLE_CALL else 'OFF'}")
    logger.info(f"  SMS Rpt  : {'ON' if config.SMS_REPORT_ENABLED else 'OFF'}")
    logger.info(f"  Save vid : {'ON' if config.SAVE_OUTPUT else 'OFF'} → {config.OUTPUT_PATH}")
    logger.info(
        f"  Dashboard JPEG: every {getattr(config, 'DASHBOARD_JPEG_EVERY_N', 1)} frame(s), "
        f"quality={getattr(config, 'DASHBOARD_JPEG_QUALITY', 80)}"
    )
    logger.info("=" * 60)

    # ── Initialise pipeline components ────────────────────────
    event_logger  = EventLogger()
    notifier      = Notifier()
    sound_alert   = SoundAlert()

    detector      = PersonDetector(model_size=args.model)
    tracker       = CrowdTracker(frame_rate=config.TARGET_FPS)
    behavior      = BehaviorAnalyzer()
    alert_mgr     = AlertManager(
        crowd_threshold  =args.threshold,
        event_logger     =event_logger,
        notifier         =notifier,
        sound_alert      =sound_alert,
    )

    # Video source (opened here to get frame dimensions)
    video = VideoSource(source=args.source, resize_w=config.RESIZE_WIDTH)

    zone_analyzer = ZoneAnalyzer(
        frame_w=video.frame_w, frame_h=video.frame_h
    )

    # Video writer for saving output
    video_writer = None
    if config.SAVE_OUTPUT:
        fourcc = cv2.VideoWriter_fourcc(*'XVID')
        video_writer = cv2.VideoWriter(
            config.OUTPUT_PATH, fourcc, config.TARGET_FPS,
            (video.frame_w, video.frame_h)
        )
        logger.info(f"  Saving output to {config.OUTPUT_PATH}")
    heatmap       = HeatmapOverlay(
        frame_h=video.frame_h, frame_w=video.frame_w
    ) if args.heatmap else None

    # ── Start Flask dashboard in background ───────────────────────────
    if not args.no_dashboard:
        dashboard_app.inject_components(event_logger, notifier, alert_mgr)
        dashboard_app.run_dashboard()
        logger.info(f"  Dashboard → http://localhost:{config.FLASK_PORT}")

    shared = dashboard_app.state   # shared frame + metrics

    # ── Periodic SMS report thread ────────────────────────────────
    if config.SMS_REPORT_ENABLED and config.SMS_REPORT_INTERVAL_SEC > 0:
        _start_sms_report_thread(event_logger, notifier)
        logger.info(
            f"  SMS Report every {config.SMS_REPORT_INTERVAL_SEC}s → ON"
        )

    # ── FPS tracker ───────────────────────────────────────────
    fps_counter = 0
    fps_timer   = time.time()
    live_fps    = 0.0
    frame_idx   = 0

    perf_log = float(getattr(config, "LOG_PERF_INTERVAL_SEC", 0) or 0)
    perf_last = time.time()
    perf_detect_sum = 0.0
    perf_rest_sum = 0.0
    perf_count = 0

    logger.info("Entering detection loop. Press Q to quit.")

    try:
        while True:
            ret, frame = video.read()
            if not ret or frame is None:
                if video.eof:
                    logger.info("End of video source reached — shutting down.")
                    break
                time.sleep(0.01)
                continue

            frame_idx += 1

            # ── 1. Detect ─────────────────────────────────────
            t0 = time.perf_counter()
            detections = detector.detect(frame)
            t_mid = time.perf_counter()

            # ── 2. Track ──────────────────────────────────────
            tracked = tracker.update(detections)
            centroids = tracker.get_centroids(tracked)
            velocities = tracker.get_velocities()
            current_count = len(tracked)

            # ── 3. Zone analysis ──────────────────────────────
            zones = zone_analyzer.update(centroids)

            # ── 4. Heatmap (optional) ─────────────────────────
            if heatmap:
                heatmap.update(centroids)
                frame = heatmap.render(frame)

            # ── 5. Behavior analysis ──────────────────────────
            behavior_events = behavior.update(
                current_count, velocities, centroids
            )

            # ── 6. Zone overlay ───────────────────────────────
            frame = zone_analyzer.draw_zones(frame)

            # ── 7. Draw tracked bounding boxes + IDs ─────────
            if len(tracked) > 0:
                labels = CrowdTracker.build_labels(tracked)
                frame  = detector.annotate_frame(frame, tracked, labels)

            # ── 8. Alerts ─────────────────────────────────────
            frame, alert_state = alert_mgr.evaluate(
                frame, current_count, zones, behavior_events
            )

            # ── 9. HUD overlay ────────────────────────────────
            frame = _draw_hud(frame, current_count, tracker.total_unique_count,
                              zone_analyzer.max_density, live_fps, alert_state)

            # ── 10. Share frame with dashboard (skip if no dashboard — big FPS win)
            if not args.no_dashboard:
                jpeg_every = max(1, int(getattr(config, "DASHBOARD_JPEG_EVERY_N", 1)))
                jpeg_q = int(getattr(config, "DASHBOARD_JPEG_QUALITY", 80))
                if frame_idx % jpeg_every == 0:
                    _, jpg = cv2.imencode(
                        ".jpg", frame,
                        [cv2.IMWRITE_JPEG_QUALITY, jpeg_q],
                    )
                    shared.update_frame(jpg.tobytes())
                shared.update_metrics(
                    count          =current_count,
                    total_unique   =tracker.total_unique_count,
                    max_density    =zone_analyzer.max_density,
                    alert_active   =alert_state.active,
                    alert_reason   =alert_state.reason,
                    alert_severity =alert_state.severity,
                    zones          =zone_analyzer.to_dict(),
                    fps_live       =live_fps,
                    behavior_flags =[e.description for e in behavior_events],
                )

            # ── 10b. Save to video file ───────────────────────
            if video_writer is not None:
                video_writer.write(frame)

            # ── 11. Display window ────────────────────────────
            if config.DISPLAY_WINDOW:
                cv2.imshow("CrowdGuard – Press Q to quit", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    logger.info("User pressed Q — shutting down.")
                    break

            t_end = time.perf_counter()
            if perf_log > 0:
                perf_detect_sum += (t_mid - t0) * 1000.0
                perf_rest_sum += (t_end - t_mid) * 1000.0
                perf_count += 1
                if time.time() - perf_last >= perf_log and perf_count > 0:
                    logger.info(
                        "[PERF] avg YOLO %.1f ms | rest %.1f ms (%d frames)",
                        perf_detect_sum / perf_count,
                        perf_rest_sum / perf_count,
                        perf_count,
                    )
                    perf_detect_sum = 0.0
                    perf_rest_sum = 0.0
                    perf_count = 0
                    perf_last = time.time()

            # ── FPS calculation ────────────────────────────────
            fps_counter += 1
            elapsed = time.time() - fps_timer
            if elapsed >= 1.0:
                live_fps    = fps_counter / elapsed
                fps_counter = 0
                fps_timer   = time.time()

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt — shutting down.")
    finally:
        shared.running = False
        video.release()
        if video_writer is not None:
            video_writer.release()
            logger.info(f"Output video saved: {config.OUTPUT_PATH}")
        if config.DISPLAY_WINDOW:
            cv2.destroyAllWindows()
        # Auto-save final HTML report
        try:
            rpath = report_generator.save_report(
                event_logger,
                notifier.sms_history() if notifier else []
            )
            logger.info(f"CrowdGuard stopped. Final report saved → {rpath}")
        except Exception as _e:
            logger.warning(f"Could not save final report: {_e}")
        logger.info("Events CSV → " + event_logger.export_path())


# ─────────────────────────────────────────────────────────────
def _start_sms_report_thread(event_logger, notifier) -> None:
    """
    Start a daemon thread that sends a periodic SMS summary report.
    Checks config.SMS_REPORT_INTERVAL_SEC each cycle.
    """
    import threading as _th

    def _loop():
        import time as _time
        _logger = logging.getLogger("sms_report")
        _logger.info(
            f"[SMSReport] Periodic report thread started "
            f"(interval={config.SMS_REPORT_INTERVAL_SEC}s)"
        )
        while True:
            _time.sleep(config.SMS_REPORT_INTERVAL_SEC)
            try:
                from alerts import report_generator as _rg
                summary = _rg.format_sms_summary(event_logger)
                if config.ENABLE_SMS and notifier:
                    notifier.send_sms(summary)
                    _logger.info(f"[SMSReport] Periodic report sent: {summary}")
                else:
                    _logger.info(f"[SMSReport] SMS disabled – skipping. Summary: {summary}")
            except Exception as exc:
                _logger.error(f"[SMSReport] Report thread error: {exc}")

    t = _th.Thread(target=_loop, daemon=True, name="SMSReportThread")
    t.start()


# ─────────────────────────────────────────────────────────────
def _draw_hud(
    frame: np.ndarray,
    count: int,
    total_unique: int,
    max_density: float,
    fps: float,
    alert_state,
) -> np.ndarray:
    """Draw a heads-up display panel at the bottom of the frame."""
    h, w = frame.shape[:2]
    panel_h = 48
    panel   = frame.copy()

    # Dark bottom bar
    cv2.rectangle(panel, (0, h - panel_h), (w, h), (15, 15, 15), -1)
    cv2.addWeighted(panel, 0.75, frame, 0.25, 0, frame)

    # Metrics text
    colour = (0, 0, 230) if alert_state.active else (0, 220, 100)
    info = (
        f"People: {count}  |  "
        f"Session Total: {total_unique}  |  "
        f"Max Density: {max_density:.2f}/m2  |  "
        f"FPS: {fps:.1f}  |  "
        f"{'ALERT' if alert_state.active else 'NORMAL'}"
    )
    cv2.putText(
        frame, info,
        (10, h - panel_h + 30),
        cv2.FONT_HERSHEY_SIMPLEX, 0.52, colour, 1, cv2.LINE_AA,
    )
    return frame


# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    main()
