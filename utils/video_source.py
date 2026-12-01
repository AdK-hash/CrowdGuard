"""
utils/video_source.py
──────────────────────
Thread-buffered video source handler.

Supports:
  • Webcam       (integer index, e.g. 0)
  • RTSP stream  (e.g. rtsp://user:pass@host/stream)
  • Video file   (mp4, avi, mkv …)

Uses a background thread to continuously read frames so the main
detection loop never blocks on slow camera I/O — critical for
Jetson / Raspberry Pi real-time performance.
"""

import logging
import platform
import threading
import time
from queue import Empty, Full, Queue

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)


class VideoSource:
    """
    Thread-buffered video source.

    Args:
        source      : int | str  – webcam index, RTSP URL, or file path
        resize_w    : int | None – if set, resize each frame to this width
                                   (maintains aspect ratio)
        buffer_size : int        – max frames queued between capture & consumer
    """

    def __init__(
        self,
        source=config.VIDEO_SOURCE,
        resize_w: int | None = config.RESIZE_WIDTH,
        buffer_size: int = 4,
    ):
        self.source   = source
        self.resize_w = resize_w
        self._queue   = Queue(maxsize=buffer_size)
        self._stop    = threading.Event()
        self._eof     = threading.Event()
        self._cap     = None
        self._is_file = False
        self.fps      = 30.0
        self.frame_w  = 640
        self.frame_h  = 480

        self._open()
        self._thread = threading.Thread(
            target=self._reader_loop, daemon=True, name="VideoReader"
        )
        self._thread.start()
        logger.info(
            f"[VideoSource] source={source}, "
            f"size={self.frame_w}×{self.frame_h}, fps={self.fps:.1f} ✓"
        )

    @property
    def eof(self) -> bool:
        """True once a finite video file has finished and all queued frames are read."""
        return self._eof.is_set() and self._queue.empty()

    # ─────────────────────────────────────────────────────────
    def _open(self) -> None:
        """Open the OpenCV capture and read initial properties."""
        src = self.source
        if isinstance(src, str) and src.isdigit():
            src = int(src)
        self._numeric_source = src
        self._is_file = isinstance(src, str) and not src.lower().startswith(
            ("rtsp://", "rtsps://", "http://", "https://")
        )

        if platform.system() == "Windows" and isinstance(src, int):
            backends = [
                (cv2.CAP_DSHOW, "DirectShow"),
                (cv2.CAP_MSMF, "MSMF"),
                (cv2.CAP_VFW, "VFW"),
                (cv2.CAP_ANY, "Auto"),
            ]
        else:
            backends = [(cv2.CAP_ANY, "Auto")]

        for backend, name in backends:
            cap = cv2.VideoCapture(src, backend)
            if cap.isOpened():
                self._cap = cap
                self._backend = backend
                logger.info(f"[VideoSource] Opened with {name} backend")
                break
        else:
            raise RuntimeError(f"[VideoSource] Cannot open source: {self.source}")

        if not self._cap.isOpened():
            raise RuntimeError(f"[VideoSource] Cannot open source: {self.source}")

        raw_fps = self._cap.get(cv2.CAP_PROP_FPS)
        self.fps = raw_fps if raw_fps > 0 else 30.0

        raw_w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        raw_h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        # Compute resized dimensions
        if self.resize_w and raw_w > 0:
            scale         = self.resize_w / raw_w
            self.frame_w  = self.resize_w
            self.frame_h  = int(raw_h * scale)
        else:
            self.frame_w = raw_w or 640
            self.frame_h = raw_h or 480

    # ─────────────────────────────────────────────────────────
    def _reader_loop(self) -> None:
        """Background thread: continuously read & enqueue frames."""
        consecutive_errors = 0
        max_consecutive_errors = 30

        while not self._stop.is_set():
            ret, frame = self._cap.read()
            if not ret:
                if self._is_file:
                    logger.info("[VideoSource] End of video file reached.")
                    self._eof.set()
                    break

                consecutive_errors += 1
                if consecutive_errors == 1:
                    logger.warning("[VideoSource] Read error - attempting reconnection...")

                if consecutive_errors >= max_consecutive_errors:
                    logger.error("[VideoSource] Too many consecutive read errors. Reopening camera...")
                    self._cap.release()
                    time.sleep(0.5)
                    try:
                        self._cap = cv2.VideoCapture(self._numeric_source, self._backend)
                        if self._cap.isOpened():
                            logger.info("[VideoSource] Camera reopened successfully")
                            consecutive_errors = 0
                        else:
                            logger.error("[VideoSource] Failed to reopen camera")
                    except Exception as e:
                        logger.error(f"[VideoSource] Exception reopening camera: {e}")

                time.sleep(0.05)
                continue

            consecutive_errors = 0

            # Resize if requested
            if self.resize_w and frame.shape[1] != self.frame_w:
                frame = cv2.resize(
                    frame, (self.frame_w, self.frame_h),
                    interpolation=cv2.INTER_LINEAR,
                )

            if self._is_file:
                # Preserve every frame for finite video files
                while not self._stop.is_set():
                    try:
                        self._queue.put(frame, timeout=0.2)
                        break
                    except Full:
                        continue
            else:
                # Drop oldest frame for live streams (keep latency low)
                if self._queue.full():
                    try:
                        self._queue.get_nowait()
                    except Empty:
                        pass
                self._queue.put(frame)

    # ─────────────────────────────────────────────────────────
    def read(self) -> tuple[bool, np.ndarray | None]:
        """
        Get the latest available frame.

        Returns:
            (True, frame) or (False, None) if nothing is ready / EOF reached
        """
        if self._eof.is_set() and self._queue.empty():
            return False, None
        try:
            frame = self._queue.get(timeout=0.5)
            return True, frame
        except Empty:
            return False, None

    # ─────────────────────────────────────────────────────────
    def release(self) -> None:
        """Stop background thread and release capture."""
        self._stop.set()
        self._thread.join(timeout=2.0)
        if self._cap:
            self._cap.release()
        logger.info("[VideoSource] Released.")

    # ─────────────────────────────────────────────────────────
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.release()
