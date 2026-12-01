"""
models/detection.py
────────────────────
Data model for a single-frame person-detection result.

Produced by PersonDetector and consumed by CrowdTracker.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np


@dataclass
class DetectionResult:
    """
    Encapsulates the YOLO detection output for one video frame.

    Attributes:
        frame_id      (int):   Sequential frame index (0-based).
        boxes         (ndarray): Detected bounding boxes, shape (N, 4) in
                                 ``[x1, y1, x2, y2]`` pixel coordinates.
        confidences   (ndarray): Detection confidence scores, shape (N,).
        class_ids     (ndarray): YOLO class IDs (all will be PERSON_CLASS_ID),
                                 shape (N,).
        count         (int):   Number of detections in this frame.
        model_name    (str):   YOLO weight file used (e.g. ``"yolo11s.pt"``).
        device        (str):   Inference device (``"cuda"`` / ``"cpu"`` etc.).
    """

    frame_id:    int
    boxes:       np.ndarray                   # shape (N, 4)  float32
    confidences: np.ndarray                   # shape (N,)    float32
    class_ids:   np.ndarray                   # shape (N,)    int
    count:       int = 0
    model_name:  str = ""
    device:      str = "cpu"

    # ── Post-init derived fields ──────────────────────────────
    def __post_init__(self) -> None:
        self.count = int(len(self.boxes))

    # ─────────────────────────────────────────────────────────
    @property
    def centroids(self) -> list[tuple[float, float]]:
        """Return (cx, cy) centroid for each detected box."""
        return [
            (float((box[0] + box[2]) / 2), float((box[1] + box[3]) / 2))
            for box in self.boxes
        ]

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        """Serialise to a JSON-safe dict (for API / logging)."""
        return {
            "frame_id":   self.frame_id,
            "count":      self.count,
            "model_name": self.model_name,
            "device":     self.device,
        }

    # ─────────────────────────────────────────────────────────
    @classmethod
    def empty(cls, frame_id: int = 0) -> "DetectionResult":
        """Create an empty DetectionResult (no detections)."""
        return cls(
            frame_id=frame_id,
            boxes=np.empty((0, 4), dtype=np.float32),
            confidences=np.empty((0,), dtype=np.float32),
            class_ids=np.empty((0,), dtype=np.int32),
        )
