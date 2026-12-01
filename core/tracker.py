"""
core/tracker.py
────────────────
CrowdTracker – centroid-based multi-object tracker (no extra deps).

Algorithm:
  • Greedy IoU matching between previous and current boxes
  • Assigns stable integer IDs across frames
  • Keeps a velocity history (TrackHistory) per ID
  • Counts total unique people seen across the session
"""

from __future__ import annotations

import logging
from collections import defaultdict

import numpy as np

import config
from models.detection import DetectionResult
from models.tracking  import TrackState, TrackHistory

logger = logging.getLogger(__name__)


class CrowdTracker:
    """
    Simple IoU-based tracker with centroid velocity estimation.

    Args:
        frame_rate (int): Expected FPS (used for velocity scaling).
        max_lost   (int): Frames a track survives without a match.
        min_iou    (float): Minimum IoU to match a box to an existing track.
    """

    def __init__(
        self,
        frame_rate: int   = config.TARGET_FPS,
        max_lost:   int   = 10,
        min_iou:    float = 0.25,
    ) -> None:
        self.frame_rate = frame_rate
        self.max_lost   = max_lost
        self.min_iou    = min_iou

        self.next_id             = 1
        self.tracks              = {}
        self.history             = {}
        self.lost_count          = {}
        self.seen_ids            = set()
        self.total_unique_count  = 0

        logger.info("[Tracker] CrowdTracker initialised ✓")

    # ──────────────────────────────────────────────────────────
    def update(self, detection: DetectionResult) -> list[TrackState]:
        """
        Match detected boxes to existing tracks; return active TrackStates.
        """
        det_boxes = detection.boxes          # (N, 4) float32
        det_confs = detection.confidences    # (N,)   float32

        # ── 1. Increment lost counters for all tracks ─────────
        for tid in list(self.lost_count):
            self.lost_count[tid] += 1

        if len(det_boxes) == 0:
            self.prune_lost()
            return list(self.tracks.values())

        # ── 2. IoU matching ───────────────────────────────────
        track_ids  = list(self.tracks.keys())
        track_boxes = np.array(
            [self.tracks[tid].box for tid in track_ids], dtype=np.float32
        ) if track_ids else np.empty((0, 4), dtype=np.float32)

        matched_det  = set()
        matched_track = set()

        if len(track_boxes) > 0:
            iou_mat = iou_matrix(track_boxes, det_boxes)   # (M, N)
            # greedy: sort by iou descending
            pairs = np.argwhere(iou_mat > self.min_iou)
            pairs = sorted(pairs, key=lambda p: -iou_mat[p[0], p[1]])
            for ti, di in pairs:
                if ti in matched_track or di in matched_det:
                    continue
                tid = track_ids[ti]
                self.update_track(tid, det_boxes[di], det_confs[di], is_new=False)
                self.lost_count[tid] = 0
                matched_track.add(ti)
                matched_det.add(di)

        # ── 3. Create new tracks for unmatched detections ─────
        for di in range(len(det_boxes)):
            if di not in matched_det:
                tid = self.next_id
                self.next_id += 1
                self.update_track(tid, det_boxes[di], det_confs[di], is_new=True)
                self.lost_count[tid] = 0
                if tid not in self.seen_ids:
                    self.seen_ids.add(tid)
                    self.total_unique_count += 1

        self.prune_lost()
        return list(self.tracks.values())

    # ──────────────────────────────────────────────────────────
    def get_centroids(self, tracked: list[TrackState]) -> list[tuple[float, float]]:
        """Return (cx, cy) for each active track."""
        return [ts.centroid for ts in tracked]

    def get_velocities(self) -> dict[int, float]:
        """Return {track_id: velocity_px_per_frame} for every active track."""
        return {
            tid: self.history[tid].velocity
            for tid in self.tracks
            if tid in self.history
        }

    # ──────────────────────────────────────────────────────────
    @staticmethod
    def build_labels(tracked: list[TrackState]) -> dict[int, str]:
        """Return {track_id: label_string} for annotation."""
        return {ts.track_id: f"#{ts.track_id} {ts.velocity:.0f}px" for ts in tracked}

    # ──────────────────────────────────────────────────────────
    def update_track(
        self,
        tid:       int,
        box:       np.ndarray,
        conf:      float,
        is_new:    bool,
    ) -> None:
        x1, y1, x2, y2 = box.tolist()
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        centroid = (cx, cy)

        if tid not in self.history:
            self.history[tid] = TrackHistory(track_id=tid, max_len=30)
        self.history[tid].append(centroid)

        velocity = self.history[tid].velocity

        self.tracks[tid] = TrackState(
            track_id=tid,
            box=(x1, y1, x2, y2),
            centroid=centroid,
            confidence=conf,
            velocity=velocity,
            is_new=is_new,
        )
        if tid not in self.lost_count:
            self.lost_count[tid] = 0

    def prune_lost(self) -> None:
        """Remove tracks that have been lost for too long."""
        for tid in list(self.lost_count):
            if self.lost_count[tid] > self.max_lost:
                self.tracks.pop(tid, None)
                self.history.pop(tid, None)
                self.lost_count.pop(tid, None)


# ─────────────────────────────────────────────────────────────
def iou_matrix(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute IoU between every pair of boxes in boxes_a and boxes_b."""
    # boxes: (M, 4) and (N, 4)  →  result: (M, N)
    ax1, ay1, ax2, ay2 = boxes_a[:, 0], boxes_a[:, 1], boxes_a[:, 2], boxes_a[:, 3]
    bx1, by1, bx2, by2 = boxes_b[:, 0], boxes_b[:, 1], boxes_b[:, 2], boxes_b[:, 3]

    inter_x1 = np.maximum(ax1[:, None], bx1[None, :])
    inter_y1 = np.maximum(ay1[:, None], by1[None, :])
    inter_x2 = np.minimum(ax2[:, None], bx2[None, :])
    inter_y2 = np.minimum(ay2[:, None], by2[None, :])

    inter_w = np.maximum(0, inter_x2 - inter_x1)
    inter_h = np.maximum(0, inter_y2 - inter_y1)
    inter   = inter_w * inter_h

    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    union  = area_a[:, None] + area_b[None, :] - inter

    return np.where(union > 0, inter / union, 0.0)
