"""Procedural & Pixel-Art Motif Studio for MonoGrid Editions Nonograms.

Provides crisp integer-aligned geometric drawing primitives (`GridCanvas`),
exact ASCII art parsing (`parse_ascii`), and the curated 120-motif registry
spanning 10x10 (Tier 1), 15x15 (Tier 2), and 20x20 (Tier 3) — ZERO noise grids,
ZERO duplicate subjects, every motif named in German (DE) and English (EN).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class MotifSpec:
    motif_id: str
    name_de: str
    name_en: str
    category: str
    rows: int
    cols: int
    grid: list[list[int]]


def parse_ascii(art: str, rows: int, cols: int) -> list[list[int]]:
    """Parse an ASCII art block ('#'/'X' = 1, '.'/' ' = 0) into an R x C binary grid."""
    lines = [ln.strip() for ln in art.strip().splitlines() if ln.strip()]
    if len(lines) != rows:
        raise ValueError(f"ASCII motif expected {rows} rows, got {len(lines)}")
    grid: list[list[int]] = []
    for r, ln in enumerate(lines):
        if len(ln) != cols:
            raise ValueError(f"ASCII motif row {r} expected {cols} cols, got {len(ln)}: '{ln}'")
        grid.append([1 if ch in ("#", "X", "1", "@") else 0 for ch in ln])
    return grid


class GridCanvas:
    """Crisp integer-aligned binary pixel canvas for architectural/botanical/animal silhouettes."""

    def __init__(self, rows: int, cols: int):
        self.R = rows
        self.C = cols
        self.g = [[0] * cols for _ in range(rows)]

    def set(self, r: int, c: int, val: int = 1) -> GridCanvas:
        if 0 <= r < self.R and 0 <= c < self.C:
            self.g[r][c] = 1 if val else 0
        return self

    def pts(self, coords: Iterable[tuple[int, int]], val: int = 1) -> GridCanvas:
        for r, c in coords:
            self.set(r, c, val)
        return self

    def rect(self, r0: int, c0: int, r1: int, c1: int, val: int = 1, filled: bool = True) -> GridCanvas:
        """Draw rectangle inclusive of (r0, c0) .. (r1, c1)."""
        ra, rb = min(r0, r1), max(r0, r1)
        ca, cb = min(c0, c1), max(c0, c1)
        for r in range(ra, rb + 1):
            for c in range(ca, cb + 1):
                if filled or r in (ra, rb) or c in (ca, cb):
                    self.set(r, c, val)
        return self

    def hline(self, r: int, c0: int, c1: int, val: int = 1) -> GridCanvas:
        for c in range(min(c0, c1), max(c0, c1) + 1):
            self.set(r, c, val)
        return self

    def vline(self, c: int, r0: int, r1: int, val: int = 1) -> GridCanvas:
        for r in range(min(r0, r1), max(r0, r1) + 1):
            self.set(r, c, val)
        return self

    def line(self, r0: int, c0: int, r1: int, c1: int, val: int = 1, thick: bool = False) -> GridCanvas:
        """Crisp Bresenham integer line."""
        dr = abs(r1 - r0)
        dc = abs(c1 - c0)
        sr = 1 if r0 < r1 else -1
        sc = 1 if c0 < c1 else -1
        err = dc - dr
        r, c = r0, c0
        while True:
            self.set(r, c, val)
            if thick:
                self.set(r, c + 1, val)
                self.set(r + 1, c, val)
            if r == r1 and c == c1:
                break
            e2 = 2 * err
            if e2 > -dr:
                err -= dr
                c += sc
            if e2 < dc:
                err += dc
                r += sr
        return self

    def ellipse(
        self,
        cr: float,
        cc: float,
        rr: float,
        rc: float,
        val: int = 1,
        filled: bool = True,
        ring_tol: float = 0.35,
    ) -> GridCanvas:
        for r in range(self.R):
            for c in range(self.C):
                d = ((r - cr) / rr) ** 2 + ((c - cc) / rc) ** 2
                if filled:
                    if d <= 1.0 + 1e-6:
                        self.set(r, c, val)
                else:
                    if (1.0 - ring_tol) <= d <= (1.0 + ring_tol):
                        self.set(r, c, val)
        return self

    def circle(self, cr: float, cc: float, rad: float, val: int = 1, filled: bool = True) -> GridCanvas:
        return self.ellipse(cr, cc, rad, rad, val=val, filled=filled)

    def poly(self, vertices: list[tuple[float, float]], val: int = 1) -> GridCanvas:
        """Filled polygon using point-in-polygon + boundary rasterization."""
        n = len(vertices)
        for r in range(self.R):
            for c in range(self.C):
                # Test pixel center (r, c)
                inside = False
                j = n - 1
                for i in range(n):
                    yi, xi = vertices[i]
                    yj, xj = vertices[j]
                    if ((yi > r) != (yj > r)) and (c < (xj - xi) * (r - yi) / (yj - yi + 1e-12) + xi):
                        inside = not inside
                    j = i
                if inside:
                    self.set(r, c, val)
        # Also stamp crisp edges
        for i in range(n):
            r0, c0 = vertices[i]
            r1, c1 = vertices[(i + 1) % n]
            self.line(round(r0), round(c0), round(r1), round(c1), val=val)
        return self

    def trapezoid(self, r_top: int, r_bot: int, c_center: float, half_top: float, half_bot: float, val: int = 1) -> GridCanvas:
        """Crisp symmetric trapezoid from r_top to r_bot inclusive."""
        span = max(1, r_bot - r_top)
        for r in range(r_top, r_bot + 1):
            t = (r - r_top) / span
            hw = half_top + t * (half_bot - half_top)
            c0 = round(c_center - hw)
            c1 = round(c_center + hw)
            self.hline(r, c0, c1, val)
        return self

    def mirror_x(self) -> GridCanvas:
        """Mirror left half onto right half cleanly."""
        for r in range(self.R):
            for c in range(self.C // 2):
                self.g[r][self.C - 1 - c] = self.g[r][c]
        return self

    def mirror_or_x(self) -> GridCanvas:
        """Union left and right halves symmetrically."""
        for r in range(self.R):
            for c in range(self.C // 2):
                v = 1 if (self.g[r][c] or self.g[r][self.C - 1 - c]) else 0
                self.g[r][c] = v
                self.g[r][self.C - 1 - c] = v
        return self

    def arc(
        self,
        cr: float,
        cc: float,
        rad: float,
        deg_start: float,
        deg_end: float,
        val: int = 1,
        steps: int = 60,
    ) -> GridCanvas:
        for i in range(steps + 1):
            ang = math.radians(deg_start + (deg_end - deg_start) * i / steps)
            r = round(cr + rad * math.sin(ang))
            c = round(cc + rad * math.cos(ang))
            self.set(r, c, val)
        return self

    def stamp_rows(self, r0: int, c0: int, lines: list[str]) -> GridCanvas:
        """Overlay small pixel sprite ('#'=1, '.'=0, ' '=transparent)."""
        for dr, ln in enumerate(lines):
            for dc, ch in enumerate(ln):
                if ch == "#":
                    self.set(r0 + dr, c0 + dc, 1)
                elif ch == ".":
                    self.set(r0 + dr, c0 + dc, 0)
        return self

    def to_grid(self) -> list[list[int]]:
        return [row[:] for row in self.g]


def get_tutorial_motif() -> MotifSpec:
    from engine.nonogram_motifs_t1 import TUTORIAL_MOTIF
    return TUTORIAL_MOTIF


def get_motifs_for_tier(tier: int) -> list[MotifSpec]:
    if tier == 1:
        from engine.nonogram_motifs_t1 import TIER1_MOTIFS
        return TIER1_MOTIFS
    if tier == 2:
        from engine.nonogram_motifs_t2 import TIER2_MOTIFS
        return TIER2_MOTIFS
    if tier == 3:
        from engine.nonogram_motifs_t3 import TIER3_MOTIFS
        return TIER3_MOTIFS
    raise ValueError(f"Unsupported nonogram tier: {tier}")
