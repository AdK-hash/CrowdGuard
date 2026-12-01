"""
core/zone_analyzer.py
──────────────────────
ZoneAnalyzer – grid-based crowd-density analysis.

Divides the camera frame into a ZONE_ROWS × ZONE_COLS grid.
Each frame it counts how many tracked-person centroids fall inside each
cell, computes density (people / m²), and flags overcrowded zones.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

import config
from models.zone import ZoneInfo

logger = logging.getLogger(__name__)


class ZoneAnalyzer:
    """
    Grid-based crowd density analyser.

    Args:
        frame_w  (int): Width of the video frame in pixels.
        frame_h  (int): Height of the video frame in pixels.
        rows     (int): Number of grid rows.
        cols     (int): Number of grid columns.
    """

    def __init__(
        self,
        frame_w: int,
        frame_h: int,
        rows:    int   = config.ZONE_ROWS,
        cols:    int   = config.ZONE_COLS,
    ) -> None:
        self.frame_w = frame_w
        self.frame_h = frame_h
        self.rows    = rows
        self.cols    = cols

        self.cell_w      = frame_w // cols
        self.cell_h      = frame_h // rows
        # Real-world area per cell (m²)
        self.cell_area_m2 = config.FRAME_AREA_M2 / (rows * cols)

        self.zones: list[ZoneInfo] = self.build_zones()
        self.max_density: float = 0.0

        logger.info(
            f"[ZoneAnalyzer] {rows}×{cols} grid | "
            f"cell {self.cell_w}×{self.cell_h}px | "
            f"area={self.cell_area_m2:.2f}m²/cell ✓"
        )

    # ──────────────────────────────────────────────────────────
    def build_zones(self) -> list[ZoneInfo]:
        zones = []
        for r in range(self.rows):
            for c in range(self.cols):
                x1 = c * self.cell_w
                y1 = r * self.cell_h
                x2 = x1 + self.cell_w
                y2 = y1 + self.cell_h
                zones.append(ZoneInfo(
                    zone_id=f"R{r}C{c}",
                    row=r, col=c,
                    rect=(x1, y1, x2, y2),
                ))
        return zones

    # ──────────────────────────────────────────────────────────
    def update(self, centroids: list[tuple[float, float]]) -> list[ZoneInfo]:
        """
        Assign each centroid to its grid cell, recompute densities.

        Args:
            centroids: List of (cx, cy) tuples from CrowdTracker.

        Returns:
            Updated list of ZoneInfo objects.
        """
        # Reset counts
        for z in self.zones:
            z.count = 0
            z.density = 0.0
            z.overcrowded = False

        for cx, cy in centroids:
            col = min(int(cx // self.cell_w), self.cols - 1)
            row = min(int(cy // self.cell_h), self.rows - 1)
            idx = row * self.cols + col
            if 0 <= idx < len(self.zones):
                self.zones[idx].count += 1

        max_d = 0.0
        for z in self.zones:
            z.density     = z.count / self.cell_area_m2
            z.overcrowded = z.density >= config.DENSITY_THRESHOLD
            max_d = max(max_d, z.density)
        self.max_density = max_d

        return self.zones

    # ──────────────────────────────────────────────────────────
    def draw_zones(self, frame: np.ndarray) -> np.ndarray:
        """Overlay coloured grid rectangles on *frame*."""
        for z in self.zones:
            x1, y1, x2, y2 = z.rect
            if z.overcrowded:
                colour = (0, 0, 220)    # red
                alpha  = 0.30
            elif z.density > config.DENSITY_THRESHOLD * 0.6:
                colour = (0, 140, 255)  # orange
                alpha  = 0.18
            else:
                colour = (0, 180, 60)   # green
                alpha  = 0.08

            roi = frame[y1:y2, x1:x2]
            if roi.size > 0:
                tint = np.full_like(roi, colour)
                cv2.addWeighted(tint, alpha, roi, 1.0 - alpha, 0, roi)

            cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 1)

            label = f"{z.density:.1f}/m2"
            cv2.putText(
                frame, label,
                (x1 + 4, y1 + 14),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                (255, 255, 255), 1, cv2.LINE_AA,
            )

        return frame

    # ──────────────────────────────────────────────────────────
    def to_dict(self) -> list[dict]:
        """Return JSON-serialisable zone list for the dashboard."""
        return [z.to_dict() for z in self.zones]
