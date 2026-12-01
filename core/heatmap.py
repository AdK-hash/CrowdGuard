"""
core/heatmap.py
────────────────
HeatmapOverlay – accumulates Gaussian heat blobs from person centroids
and blends a colour-mapped overlay onto the video frame.
"""

from __future__ import annotations

import logging

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)


class HeatmapOverlay:
    """
    Real-time heatmap overlay using accumulated Gaussian blobs.

    Args:
        frame_h  (int): Frame height in pixels.
        frame_w  (int): Frame width in pixels.
        radius   (int): Gaussian kernel radius in pixels.
        decay    (float): Per-frame decay factor (0–1). Lower = faster fade.
        opacity  (float): Blend alpha for the colour-mapped overlay (0–1).
    """

    def __init__(
        self,
        frame_h: int,
        frame_w: int,
        radius:  int   = config.HEATMAP_RADIUS,
        decay:   float = config.HEATMAP_DECAY,
        opacity: float = config.HEATMAP_OPACITY,
    ) -> None:
        self.frame_h = frame_h
        self.frame_w = frame_w
        self.radius  = radius
        self.decay   = decay
        self.opacity = opacity

        self.accumulator = np.zeros((frame_h, frame_w), dtype=np.float32)
        self.kernel      = self.build_kernel(radius)

        logger.info(
            f"[Heatmap] {frame_w}×{frame_h} | radius={radius}px "
            f"decay={decay} opacity={opacity} ✓"
        )

    # ──────────────────────────────────────────────────────────
    @staticmethod
    def build_kernel(radius: int) -> np.ndarray:
        """Build a normalised Gaussian blob of the given radius."""
        size = 2 * radius + 1
        x = np.arange(size) - radius
        gauss = np.exp(-(x ** 2) / (2 * (radius / 2.5) ** 2))
        kernel = np.outer(gauss, gauss)
        return (kernel / kernel.max()).astype(np.float32)

    # ──────────────────────────────────────────────────────────
    def update(self, centroids: list[tuple[float, float]]) -> None:
        """
        Accumulate heat for each centroid and apply decay.

        Args:
            centroids: List of (cx, cy) tuples.
        """
        # Decay existing heat
        self.accumulator *= self.decay

        kh, kw = self.kernel.shape
        r = self.radius

        for cx, cy in centroids:
            ix, iy = int(cx), int(cy)

            # Destination region in accumulator
            dx1 = max(ix - r, 0)
            dy1 = max(iy - r, 0)
            dx2 = min(ix + r + 1, self.frame_w)
            dy2 = min(iy + r + 1, self.frame_h)

            # Corresponding kernel region
            kx1 = dx1 - (ix - r)
            ky1 = dy1 - (iy - r)
            kx2 = kx1 + (dx2 - dx1)
            ky2 = ky1 + (dy2 - dy1)

            self.accumulator[dy1:dy2, dx1:dx2] += self.kernel[ky1:ky2, kx1:kx2]

    # ──────────────────────────────────────────────────────────
    def render(self, frame: np.ndarray) -> np.ndarray:
        """
        Blend the heatmap onto *frame* and return the result.

        Args:
            frame: BGR image (H, W, 3).

        Returns:
            Frame with heatmap overlay blended in.
        """
        # Normalise 0–255
        heat = self.accumulator.copy()
        max_val = heat.max()
        if max_val > 0:
            heat = (heat / max_val * 255).astype(np.uint8)
        else:
            heat = heat.astype(np.uint8)

        coloured = cv2.applyColorMap(heat, cv2.COLORMAP_JET)
        return cv2.addWeighted(coloured, self.opacity, frame, 1.0 - self.opacity, 0)
