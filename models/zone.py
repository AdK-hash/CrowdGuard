"""
models/zone.py
───────────────
Data models for zone-based crowd density analysis.

ZoneInfo  – per-zone crowd statistics for one frame.
ZoneGrid  – collection of all zones in the current camera view.

These models are the authoritative source for zone data types;
core/zone_analyzer.py produces ZoneInfo objects each frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator


@dataclass
class ZoneInfo:
    """
    Per-zone crowd statistics snapshot.

    Attributes:
        zone_id     (str):   Grid identifier, e.g. ``"R0C1"``.
        row         (int):   Zero-indexed row in the grid.
        col         (int):   Zero-indexed column in the grid.
        rect        (tuple): Pixel coordinates ``(x1, y1, x2, y2)``.
        count       (int):   Number of persons whose centroid falls
                             within this zone.
        density     (float): Persons per m² (``count / zone_area_m2``).
        overcrowded (bool):  ``True`` when density ≥ configured threshold.
    """

    zone_id:     str
    row:         int
    col:         int
    rect:        tuple[int, int, int, int]   # (x1, y1, x2, y2) pixels
    count:       int   = 0
    density:     float = 0.0
    overcrowded: bool  = False

    # ─────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        """JSON-safe representation for REST API responses."""
        return {
            "id":          self.zone_id,
            "row":         self.row,
            "col":         self.col,
            "count":       self.count,
            "density":     round(self.density, 3),
            "overcrowded": self.overcrowded,
        }

    # ─────────────────────────────────────────────────────────
    @property
    def is_empty(self) -> bool:
        """Returns ``True`` when no persons are in this zone."""
        return self.count == 0


# ─────────────────────────────────────────────────────────────
@dataclass
class ZoneGrid:
    """
    Aggregated view of all zones for a single frame.

    Produced by ZoneAnalyzer; consumed by AlertManager and the
    Flask dashboard for JSON serialisation.

    Attributes:
        zones       (list[ZoneInfo]): All zone snapshots for this frame.
        rows        (int):  Grid row count.
        cols        (int):  Grid column count.
        frame_area_m2 (float): Real-world area of the full frame (m²).
    """

    zones:         list[ZoneInfo]
    rows:          int
    cols:          int
    frame_area_m2: float = 100.0

    # ─────────────────────────────────────────────────────────
    @property
    def max_density(self) -> float:
        """Highest density value across all zones."""
        return max((z.density for z in self.zones), default=0.0)

    @property
    def total_count(self) -> int:
        """Sum of all per-zone person counts."""
        return sum(z.count for z in self.zones)

    @property
    def overcrowded_zones(self) -> list[ZoneInfo]:
        """All zones whose density exceeds the alert threshold."""
        return [z for z in self.zones if z.overcrowded]

    @property
    def overcrowded_count(self) -> int:
        """Number of overcrowded zones."""
        return len(self.overcrowded_zones)

    # ─────────────────────────────────────────────────────────
    def __iter__(self) -> Iterator[ZoneInfo]:
        return iter(self.zones)

    def __len__(self) -> int:
        return len(self.zones)

    # ─────────────────────────────────────────────────────────
    def to_list(self) -> list[dict]:
        """Serialise all zones as a list of dicts (for JSON APIs)."""
        return [z.to_dict() for z in self.zones]
