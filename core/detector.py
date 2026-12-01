"""
core/detector.py
─────────────────
PersonDetector – wraps Ultralytics YOLO for real-time person detection.

Responsibilities:
  • Load / cache the YOLO model (auto-downloads weights on first run)
  • Run inference on a BGR frame and filter for the 'person' class
  • Return a DetectionResult data model
  • Annotate a frame with bounding boxes + ID labels
"""

from __future__ import annotations

import logging
import os
from typing import Sequence

import cv2
import numpy as np

import config
from models.detection import DetectionResult

logger = logging.getLogger(__name__)


class PersonDetector:
    """
    Wraps an Ultralytics YOLO model and exposes a simple detect() API.

    Args:
        model_size (str): One of nano | small | medium | large | xlarge.
        device     (str): 'cuda', 'cpu', or '' (auto).
    """

    def __init__(self, model_size: str = config.MODEL_SIZE, device: str = "") -> None:
        from ultralytics import YOLO  # imported lazily so startup is fast

        weight_file = config.YOLO_WEIGHTS.get(model_size, "yolo11s.pt")
        weight_path = os.path.join(config.MODELS_DIR, weight_file)

        # Ultralytics auto-downloads if file missing
        self.model      = YOLO(weight_path)
        self.model_name = weight_file
        self.device     = device or ("cuda" if self.cuda_available() else "cpu")
        self.frame_id   = 0

        if getattr(config, "YOLO_FUSE", True):
            try:
                self.model.fuse()
                logger.info("[Detector] Model fused (Conv+BN) ✓")
            except Exception as exc:
                logger.warning("[Detector] fuse() skipped: %s", exc)

        logger.info(
            f"[Detector] Loaded {weight_file} on {self.device} ✓"
        )
        if self.device == "cuda":
            logger.info(
                f"[Detector] FP16={getattr(config, 'YOLO_FP16', True)}, "
                f"imgsz={getattr(config, 'YOLO_IMGSZ', 640)}, "
                f"max_det={getattr(config, 'YOLO_MAX_DET', 300)}"
            )

    # ─────────────────────────────────────────────────────────
    @staticmethod
    def cuda_available() -> bool:
        try:
            import torch
            return torch.cuda.is_available()
        except ImportError:
            return False

    # ─────────────────────────────────────────────────────────
    def detect(self, frame: np.ndarray) -> DetectionResult:
        """
        Run YOLO inference on *frame* and return a DetectionResult.

        Args:
            frame: BGR image as np.ndarray (H, W, 3).

        Returns:
            DetectionResult with filtered person detections.
        """
        self.frame_id += 1

        imgsz = getattr(config, "YOLO_IMGSZ", 640)
        use_half = (
            self.device == "cuda"
            and getattr(config, "YOLO_FP16", True)
        )
        max_det = int(getattr(config, "YOLO_MAX_DET", 300))

        results = self.model.predict(
            frame,
            conf=config.CONFIDENCE_THRESHOLD,
            iou=config.IOU_THRESHOLD,
            classes=[config.PERSON_CLASS_ID],
            device=self.device,
            imgsz=imgsz,
            half=use_half,
            max_det=max_det,
            verbose=False,
        )

        boxes: list[list[float]] = []
        confs: list[float]       = []
        cls:   list[int]         = []

        if results and len(results[0].boxes) > 0:
            for box in results[0].boxes:
                xyxy = box.xyxy[0].cpu().numpy().tolist()
                boxes.append(xyxy)
                confs.append(float(box.conf[0]))
                cls.append(int(box.cls[0]))

        boxes_arr = np.array(boxes, dtype=np.float32).reshape(-1, 4)
        confs_arr = np.array(confs, dtype=np.float32)
        cls_arr   = np.array(cls,   dtype=np.int32)

        return DetectionResult(
            frame_id=self.frame_id,
            boxes=boxes_arr,
            confidences=confs_arr,
            class_ids=cls_arr,
            model_name=self.model_name,
            device=self.device,
        )

    # ─────────────────────────────────────────────────────────
    def annotate_frame(
        self,
        frame:   np.ndarray,
        tracked: list,
        labels:  dict[int, str],
    ) -> np.ndarray:
        """
        Draw bounding boxes and ID labels for each tracked person.

        Args:
            frame:   BGR image.
            tracked: List of TrackState objects.
            labels:  Mapping of track_id → display label string.

        Returns:
            Annotated BGR image.
        """
        for ts in tracked:
            x1, y1, x2, y2 = (int(v) for v in ts.box)
            colour = (0, 200, 80)   # green for normal
            cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 2)

            label = labels.get(ts.track_id, f"#{ts.track_id}")
            (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(frame, (x1, y1 - lh - 6), (x1 + lw + 4, y1), colour, -1)
            cv2.putText(
                frame, label,
                (x1 + 2, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA,
            )
        return frame
