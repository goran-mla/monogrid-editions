"""Single-source European Editorial Typst Renderer for MonoGrid Editions.

Art Direction: Classic European print bookstore (Penguin/Pelican/Diogenes-inspired
two-tone clothbound split cover, IBM Plex Serif + IBM Plex Sans pairing, tactile
ink-on-cream specimen plates, zero SaaS/developer dark-mode feel).

From ONE canonical volume.json, generates:
1. KDP Print Interior PDF (DE & EN, 6x9 in, mirrored gutters, pure K-black, Page-2 EU-GPSR/Impressum)
2. KDP Dynamic-Spine Wraparound Cover PDF (DE & EN, exact spine caliper + ISBN box)
3. Hyperlinked E-Ink Edition PDF (DE & EN, native 3:4 e-ink ratio, 1 puzzle/page, >=32x32pt hitboxes)
4. Free 5-Page E-Ink Device-Test PDF (for Polar.sh pre-purchase verification on companion site)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import qrcode
import typst

from engine.loop_engine import LoopGrid


def _esc(s: str) -> str:
    """Escape strings for Typst string literals."""
    return s.replace("\\", "\\\\").replace('"', '\\"')


def generate_qr_svg(url: str, out_path: Path, fg: str = "#000000", bg: str = "#FFFFFF") -> Path:
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=1)
    qr.add_data(url)
    qr.make(fit=True)
    m = qr.get_matrix()
    n = len(m)
    cell = 4
    size = n * cell
    rects = [f'<rect width="{size}" height="{size}" fill="{bg}"/>']
    for r in range(n):
        for c in range(n):
            if m[r][c]:
                rects.append(f'<rect x="{c*cell}" y="{r*cell}" width="{cell}" height="{cell}" fill="{fg}"/>')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}">' + "".join(rects) + "</svg>"
    )
    out_path.write_text(svg, encoding="utf-8")
    return out_path


def _compute_loop_interior_cells(puzzle: dict) -> list[list[bool]]:
    """Recovers inside/outside cell parity from a closed Jordan loop for subtle editorial tinting."""
    R, C = puzzle["rows"], puzzle["cols"]
    grid = LoopGrid(R, C)
    on_set = set(puzzle["solution_edges"])
    inside = [[False] * C for _ in range(R)]
    for r in range(R):
        parity = False
        for c in range(C):
            # Crossing vertical edge v_edge(r, c) flips inside/outside parity
            if grid.v_edge(r, c) in on_set:
                parity = not parity
            inside[r][c] = parity
    return inside


def render_loop_svg(
    puzzle: dict,
    out_path: Path,
    show_solution: bool = False,
    highlight_edges_on: Optional[list[int]] = None,
    highlight_edges_off: Optional[list[int]] = None,
    editorial_plate: bool = False,
    ink_color: str = "#1B3142",
    tint_color: str = "#E6DEC8",
    cell_px: float = 28.0,
) -> Path:
    R, C = puzzle["rows"], puzzle["cols"]
    clues = puzzle["clues"]
    grid = LoopGrid(R, C)
    pad = cell_px * 0.48
    w = C * cell_px + 2 * pad
    h = R * cell_px + 2 * pad

    dot_col = "#2B2824" if editorial_plate else "#000000"
    guide_col = "#CFC7B6" if editorial_plate else "#D6D6D6"
    text_col = "#1B3142" if editorial_plate else "#000000"
    line_col = ink_color if editorial_plate else "#000000"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}" width="{w:.1f}" height="{h:.1f}">'
    ]

    # Subtle warm interior tint on cover editorial plate so the solved loop reads like classic print art
    if show_solution and editorial_plate:
        inside = _compute_loop_interior_cells(puzzle)
        for r in range(R):
            for c in range(C):
                if inside[r][c]:
                    x = pad + c * cell_px
                    y = pad + r * cell_px
                    parts.append(
                        f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_px:.1f}" height="{cell_px:.1f}" fill="{tint_color}"/>'
                    )

    # Subtle dotted hairlines between vertices
    for r in range(R + 1):
        y = pad + r * cell_px
        parts.append(
            f'<line x1="{pad:.1f}" y1="{y:.1f}" x2="{pad + C*cell_px:.1f}" y2="{y:.1f}" '
            f'stroke="{guide_col}" stroke-width="0.65" stroke-dasharray="1.5,2.5"/>'
        )
    for c in range(C + 1):
        x = pad + c * cell_px
        parts.append(
            f'<line x1="{x:.1f}" y1="{pad:.1f}" x2="{x:.1f}" y2="{pad + R*cell_px:.1f}" '
            f'stroke="{guide_col}" stroke-width="0.65" stroke-dasharray="1.5,2.5"/>'
        )

    # Solution or tutorial edges
    edges_to_draw = puzzle["solution_edges"] if show_solution else (highlight_edges_on or [])
    if edges_to_draw:
        sw = max(2.2, cell_px * (0.125 if editorial_plate else 0.115))
        for e in edges_to_draw:
            kind, er, ec = grid.edge_to_coords(e)
            if kind == "h":
                x1, y1 = pad + ec * cell_px, pad + er * cell_px
                x2, y2 = x1 + cell_px, y1
            else:
                x1, y1 = pad + ec * cell_px, pad + er * cell_px
                x2, y2 = x1, y1 + cell_px
            parts.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{line_col}" stroke-width="{sw:.2f}" stroke-linecap="round"/>'
            )

    # Excluded edges (small crisp X marks for tutorials)
    if highlight_edges_off:
        xr = cell_px * 0.11
        for e in highlight_edges_off:
            kind, er, ec = grid.edge_to_coords(e)
            if kind == "h":
                mx, my = pad + (ec + 0.5) * cell_px, pad + er * cell_px
            else:
                mx, my = pad + ec * cell_px, pad + (er + 0.5) * cell_px
            parts.append(
                f'<line x1="{mx-xr:.1f}" y1="{my-xr:.1f}" x2="{mx+xr:.1f}" y2="{my+xr:.1f}" stroke="#666666" stroke-width="1.2"/>'
                f'<line x1="{mx+xr:.1f}" y1="{my-xr:.1f}" x2="{mx-xr:.1f}" y2="{my+xr:.1f}" stroke="#666666" stroke-width="1.2"/>'
            )

    # Grid dots
    dot_r = max(1.6, cell_px * 0.082)
    for r in range(R + 1):
        for c in range(C + 1):
            cx = pad + c * cell_px
            cy = pad + r * cell_px
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{dot_r:.2f}" fill="{dot_col}"/>')

    # Clue digits (clean IBM Plex Sans)
    fs = cell_px * 0.54
    for r in range(R):
        for c in range(C):
            cl = clues[r][c]
            if cl is not None:
                tx = pad + (c + 0.5) * cell_px
                ty = pad + (r + 0.5) * cell_px + fs * 0.35
                parts.append(
                    f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" '
                    f'font-family="IBM Plex Sans, DejaVu Sans, sans-serif" font-weight="600" '
                    f'font-size="{fs:.1f}" fill="{text_col}">{cl}</text>'
                )

    parts.append("</svg>")
    out_path.write_text("".join(parts), encoding="utf-8")
    return out_path


def render_bridges_svg(
    puzzle: dict,
    out_path: Path,
    show_solution: bool = False,
    partial_bridges: Optional[list[tuple[int, int, int]]] = None,
    cell_px: float = 26.0,
) -> Path:
    R, C = puzzle["rows"], puzzle["cols"]
    islands = puzzle["islands"]
    pad = cell_px * 0.62
    w = (C - 1) * cell_px + 2 * pad
    h = (R - 1) * cell_px + 2 * pad

    dot_col = "#CCCCCC"
    stroke_col = "#000000"
    fill_col = "#FFFFFF"
    bridge_col = "#000000"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}" width="{w:.1f}" height="{h:.1f}">'
    ]

    island_pos = {(isl["r"], isl["c"]) for isl in islands}
    for r in range(R):
        for c in range(C):
            if (r, c) not in island_pos:
                cx = pad + c * cell_px
                cy = pad + r * cell_px
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.0" fill="{dot_col}"/>')

    bridges_to_draw = (
        [(b["u"], b["v"], b["count"]) for b in puzzle["solution_bridges"]]
        if show_solution
        else (partial_bridges or [])
    )
    sw = max(1.6, cell_px * 0.075)
    sep = max(2.4, cell_px * 0.115)
    for u, v, cnt in bridges_to_draw:
        iu, iv = islands[u], islands[v]
        x1, y1 = pad + iu["c"] * cell_px, pad + iu["r"] * cell_px
        x2, y2 = pad + iv["c"] * cell_px, pad + iv["r"] * cell_px
        if cnt == 1:
            parts.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{bridge_col}" stroke-width="{sw:.2f}"/>'
            )
        else:
            if abs(y1 - y2) < 0.1:
                parts.append(
                    f'<line x1="{x1:.1f}" y1="{y1-sep:.1f}" x2="{x2:.1f}" y2="{y2-sep:.1f}" stroke="{bridge_col}" stroke-width="{sw:.2f}"/>'
                    f'<line x1="{x1:.1f}" y1="{y1+sep:.1f}" x2="{x2:.1f}" y2="{y2+sep:.1f}" stroke="{bridge_col}" stroke-width="{sw:.2f}"/>'
                )
            else:
                parts.append(
                    f'<line x1="{x1-sep:.1f}" y1="{y1:.1f}" x2="{x2-sep:.1f}" y2="{y2:.1f}" stroke="{bridge_col}" stroke-width="{sw:.2f}"/>'
                    f'<line x1="{x1+sep:.1f}" y1="{y1:.1f}" x2="{x2+sep:.1f}" y2="{y2:.1f}" stroke="{bridge_col}" stroke-width="{sw:.2f}"/>'
                )

    rad = cell_px * 0.38
    fs = cell_px * 0.48
    for isl in islands:
        cx = pad + isl["c"] * cell_px
        cy = pad + isl["r"] * cell_px
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rad:.2f}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="1.5"/>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{cy + fs*0.35:.1f}" text-anchor="middle" '
            f'font-family="IBM Plex Sans, DejaVu Sans, sans-serif" font-weight="600" '
            f'font-size="{fs:.1f}" fill="{stroke_col}">{isl["clue"]}</text>'
        )

    parts.append("</svg>")
    out_path.write_text("".join(parts), encoding="utf-8")
    return out_path


def render_nonogram_svg(
    puzzle: dict,
    out_path: Path,
    show_solution: bool = False,
    show_clues: bool = True,
    partial_black: Optional[list[tuple[int, int]]] = None,
    partial_white: Optional[list[tuple[int, int]]] = None,
    editorial_plate: bool = False,
    ink_color: str = "#1E3A30",
    tint_color: str = "#E6DEC8",
    cell_px: float = 24.0,
) -> Path:
    """Crisp architectural vector SVG renderer for Nonograms with bold 5x5 major gridlines."""
    R, C = puzzle["rows"], puzzle["cols"]
    row_clues = puzzle["row_clues"]
    col_clues = puzzle["col_clues"]
    sol = puzzle["solution_grid"]

    pad = cell_px * 0.28
    if show_clues:
        max_rc = max((len(x) for x in row_clues), default=1)
        max_cc = max((len(x) for x in col_clues), default=1)
        max_rc = max(1, max_rc)
        max_cc = max(1, max_cc)
        rc_slot = cell_px * 0.86
        cc_slot = cell_px * 0.80
        clue_left = max_rc * rc_slot + cell_px * 0.34
        clue_top = max_cc * cc_slot + cell_px * 0.34
    else:
        rc_slot = cc_slot = clue_left = clue_top = 0.0

    gx = pad + clue_left
    gy = pad + clue_top
    gw = C * cell_px
    gh = R * cell_px
    w = gx + gw + pad
    h = gy + gh + pad

    fg_main = ink_color if editorial_plate else "#000000"
    minor_col = "#7D8B84" if editorial_plate else "#4A4A4A"
    clue_line_col = "#B5B2A6" if editorial_plate else "#C6C6C6"
    clue_major_col = "#5B6A62" if editorial_plate else "#555555"
    cell_bg = "#FBF8F1" if editorial_plate else "#FFFFFF"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}" width="{w:.1f}" height="{h:.1f}">'
    ]

    # Subtle header band tinting on editorial cover plate
    if show_clues and editorial_plate:
        parts.append(
            f'<rect x="{pad:.1f}" y="{gy:.1f}" width="{clue_left:.1f}" height="{gh:.1f}" fill="{tint_color}"/>'
        )
        parts.append(
            f'<rect x="{gx:.1f}" y="{pad:.1f}" width="{gw:.1f}" height="{clue_top:.1f}" fill="{tint_color}"/>'
        )
        parts.append(
            f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{gw:.1f}" height="{gh:.1f}" fill="{cell_bg}"/>'
        )
    elif not show_clues:
        parts.append(f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{gw:.1f}" height="{gh:.1f}" fill="#FFFFFF"/>')

    # Clue gutter lane dividers (extending 5x5 rhythm cleanly into clue bands!)
    if show_clues:
        for r in range(1, R):
            y = gy + r * cell_px
            is_maj = (r % 5 == 0)
            parts.append(
                f'<line x1="{pad:.1f}" y1="{y:.1f}" x2="{gx:.1f}" y2="{y:.1f}" '
                f'stroke="{clue_major_col if is_maj else clue_line_col}" '
                f'stroke-width="{0.95 if is_maj else 0.45}"/>'
            )
        for c in range(1, C):
            x = gx + c * cell_px
            is_maj = (c % 5 == 0)
            parts.append(
                f'<line x1="{x:.1f}" y1="{pad:.1f}" x2="{x:.1f}" y2="{gy:.1f}" '
                f'stroke="{clue_major_col if is_maj else clue_line_col}" '
                f'stroke-width="{0.95 if is_maj else 0.45}"/>'
            )
        # Outer frame around clue bands
        parts.append(
            f'<rect x="{pad:.1f}" y="{gy:.1f}" width="{clue_left:.1f}" height="{gh:.1f}" '
            f'fill="none" stroke="{minor_col}" stroke-width="0.85"/>'
        )
        parts.append(
            f'<rect x="{gx:.1f}" y="{pad:.1f}" width="{gw:.1f}" height="{clue_top:.1f}" '
            f'fill="none" stroke="{minor_col}" stroke-width="0.85"/>'
        )

    # Minor internal gridlines
    sol_minor_col = "#E4E4E4" if (show_solution and not show_clues) else minor_col
    sol_minor_sw = 0.40 if (show_solution and not show_clues) else 0.65
    for r in range(1, R):
        if r % 5 != 0:
            y = gy + r * cell_px
            parts.append(
                f'<line x1="{gx:.1f}" y1="{y:.1f}" x2="{gx + gw:.1f}" y2="{y:.1f}" '
                f'stroke="{sol_minor_col}" stroke-width="{sol_minor_sw}"/>'
            )
    for c in range(1, C):
        if c % 5 != 0:
            x = gx + c * cell_px
            parts.append(
                f'<line x1="{x:.1f}" y1="{gy:.1f}" x2="{x:.1f}" y2="{gy + gh:.1f}" '
                f'stroke="{sol_minor_col}" stroke-width="{sol_minor_sw}"/>'
            )

    # Filled squares (solution or tutorial partial deductions)
    gap = cell_px * (0.055 if not show_clues else 0.075)
    fill_sq = cell_px - 2 * gap
    if show_solution:
        for r in range(R):
            for c in range(C):
                if sol[r][c] == 1:
                    x = gx + c * cell_px + gap
                    y = gy + r * cell_px + gap
                    parts.append(
                        f'<rect x="{x:.2f}" y="{y:.2f}" width="{fill_sq:.2f}" height="{fill_sq:.2f}" fill="{fg_main}"/>'
                    )
    else:
        if partial_black:
            for r, c in partial_black:
                x = gx + c * cell_px + gap
                y = gy + r * cell_px + gap
                parts.append(
                    f'<rect x="{x:.2f}" y="{y:.2f}" width="{fill_sq:.2f}" height="{fill_sq:.2f}" fill="{fg_main}"/>'
                )
        if partial_white:
            xr = cell_px * 0.19
            for r, c in partial_white:
                mx = gx + (c + 0.5) * cell_px
                my = gy + (r + 0.5) * cell_px
                parts.append(
                    f'<line x1="{mx-xr:.1f}" y1="{my-xr:.1f}" x2="{mx+xr:.1f}" y2="{my+xr:.1f}" stroke="#666666" stroke-width="1.15"/>'
                    f'<line x1="{mx+xr:.1f}" y1="{my-xr:.1f}" x2="{mx-xr:.1f}" y2="{my+xr:.1f}" stroke="#666666" stroke-width="1.15"/>'
                )

    # Bold 5x5 major architectural gridlines (drawn over cells for razor-sharp alignment!)
    maj_col = "#B8B8B8" if (show_solution and not show_clues) else fg_main
    maj_sw = 0.75 if (show_solution and not show_clues) else 1.65
    for r in range(5, R, 5):
        y = gy + r * cell_px
        parts.append(
            f'<line x1="{gx:.1f}" y1="{y:.1f}" x2="{gx + gw:.1f}" y2="{y:.1f}" '
            f'stroke="{maj_col}" stroke-width="{maj_sw}"/>'
        )
    for c in range(5, C, 5):
        x = gx + c * cell_px
        parts.append(
            f'<line x1="{x:.1f}" y1="{gy:.1f}" x2="{x:.1f}" y2="{gy + gh:.1f}" '
            f'stroke="{maj_col}" stroke-width="{maj_sw}"/>'
        )

    # Outer bold puzzle border
    outer_sw = 1.45 if (show_solution and not show_clues) else 2.15
    parts.append(
        f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{gw:.1f}" height="{gh:.1f}" '
        f'fill="none" stroke="{fg_main}" stroke-width="{outer_sw}"/>'
    )

    # Clue numbers (right-aligned per row, bottom-aligned per column)
    if show_clues:
        fs_1 = cell_px * 0.54
        fs_2 = cell_px * 0.46
        for r in range(R):
            rc = row_clues[r] if row_clues[r] else [0]
            cy = gy + (r + 0.5) * cell_px
            for k, val in enumerate(reversed(rc)):
                fs = fs_2 if val >= 10 else fs_1
                cx = gx - (k + 0.5) * rc_slot - cell_px * 0.10
                ty = cy + fs * 0.35
                parts.append(
                    f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" '
                    f'font-family="IBM Plex Sans, DejaVu Sans, sans-serif" font-weight="600" '
                    f'font-size="{fs:.1f}" fill="{fg_main}">{val}</text>'
                )
        for c in range(C):
            cc = col_clues[c] if col_clues[c] else [0]
            cx = gx + (c + 0.5) * cell_px
            for k, val in enumerate(reversed(cc)):
                fs = fs_2 if val >= 10 else fs_1
                cy = gy - (k + 0.5) * cc_slot - cell_px * 0.06
                ty = cy + fs * 0.35
                parts.append(
                    f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" '
                    f'font-family="IBM Plex Sans, DejaVu Sans, sans-serif" font-weight="600" '
                    f'font-size="{fs:.1f}" fill="{fg_main}">{val}</text>'
                )

    parts.append("</svg>")
    out_path.write_text("".join(parts), encoding="utf-8")
    return out_path


def _difficulty_pips(tier: int) -> str:
    return "● " * tier + "○ " * (3 - tier)


def _prepare_assets(volume: dict, cache_dir: Path) -> dict[str, Path]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    cover_ink = volume["spec"]["cover_bg_hex"]
    families = {sec["family"] for sec in volume["spec"]["sections"]}

    qr_url = volume["publisher"]["brand"]["website_url"]
    paths["qr_bw"] = generate_qr_svg(qr_url, cache_dir / "qr_bw.svg", fg="#000000", bg="#FFFFFF")

    # Tactile ink-on-cream cover specimen plate
    if "nonogram" in families:
        # Pick our iconic 15x15 Lighthouse for instant 120px Amazon thumbnail recognition!
        cover_p = next(
            (p for p in volume["puzzles"] if p.get("motif_id") == "t2_02_lighthouse"),
            next(p for p in volume["puzzles"] if p["family"] == "nonogram" and p["tier"] == 2),
        )
        paths["cover_specimen"] = render_nonogram_svg(
            cover_p,
            cache_dir / "cover_specimen.svg",
            show_solution=True,
            show_clues=True,
            editorial_plate=True,
            ink_color=cover_ink,
            tint_color="#E5DEC9",
            cell_px=24.0,
        )
    else:
        cover_p = next(p for p in volume["puzzles"] if p["family"] == "loop" and p["tier"] == 2)
        paths["cover_specimen"] = render_loop_svg(
            cover_p,
            cache_dir / "cover_specimen.svg",
            show_solution=True,
            editorial_plate=True,
            ink_color=cover_ink,
            tint_color="#E5DEC9",
            cell_px=34.0,
        )

    # Tutorials (3 panels per family present)
    if "loop" in volume["tutorials"]:
        tl = volume["tutorials"]["loop"]
        paths["tut_loop_0"] = render_loop_svg(tl, cache_dir / "tut_loop_0.svg", show_solution=False, cell_px=30.0)
        mid_on, mid_off = [], []
        for h in tl["hints"][:3]:
            mid_on.extend(h.get("edges_on", []))
            mid_off.extend(h.get("edges_off", []))
        paths["tut_loop_1"] = render_loop_svg(
            tl, cache_dir / "tut_loop_1.svg", show_solution=False, highlight_edges_on=mid_on, highlight_edges_off=mid_off, cell_px=30.0
        )
        paths["tut_loop_2"] = render_loop_svg(tl, cache_dir / "tut_loop_2.svg", show_solution=True, cell_px=30.0)

    if "bridges" in volume["tutorials"]:
        tb = volume["tutorials"]["bridges"]
        paths["tut_bridges_0"] = render_bridges_svg(tb, cache_dir / "tut_bridges_0.svg", show_solution=False, cell_px=28.0)
        mid_b = []
        for h in tb["hints"][:3]:
            mid_b.extend(tuple(x) for x in h.get("edges_set", []))
        paths["tut_bridges_1"] = render_bridges_svg(
            tb, cache_dir / "tut_bridges_1.svg", show_solution=False, partial_bridges=mid_b, cell_px=28.0
        )
        paths["tut_bridges_2"] = render_bridges_svg(tb, cache_dir / "tut_bridges_2.svg", show_solution=True, cell_px=28.0)

    if "nonogram" in volume["tutorials"]:
        tn = volume["tutorials"]["nonogram"]
        paths["tut_nono_0"] = render_nonogram_svg(tn, cache_dir / "tut_nono_0.svg", show_solution=False, show_clues=True, cell_px=26.0)
        pb, pw = [], []
        for h in tn["hints"][:4]:
            pb.extend(tuple(x) for x in h.get("cells_black", []))
            pw.extend(tuple(x) for x in h.get("cells_white", []))
        paths["tut_nono_1"] = render_nonogram_svg(
            tn, cache_dir / "tut_nono_1.svg", show_solution=False, show_clues=True, partial_black=pb, partial_white=pw, cell_px=26.0
        )
        paths["tut_nono_2"] = render_nonogram_svg(tn, cache_dir / "tut_nono_2.svg", show_solution=True, show_clues=True, cell_px=26.0)

    for p in volume["puzzles"]:
        pid = p["id"]
        if p["family"] == "loop":
            paths[f"{pid}_q"] = render_loop_svg(p, cache_dir / f"{pid}_q.svg", show_solution=False, cell_px=26.0)
            paths[f"{pid}_a"] = render_loop_svg(p, cache_dir / f"{pid}_a.svg", show_solution=True, cell_px=18.0)
        elif p["family"] == "bridges":
            paths[f"{pid}_q"] = render_bridges_svg(p, cache_dir / f"{pid}_q.svg", show_solution=False, cell_px=24.0)
            paths[f"{pid}_a"] = render_bridges_svg(p, cache_dir / f"{pid}_a.svg", show_solution=True, cell_px=17.0)
        elif p["family"] == "nonogram":
            cpx_q = 28.0 if p["rows"] <= 10 else (24.0 if p["rows"] <= 15 else 22.0)
            cpx_a = 18.0 if p["rows"] <= 10 else (14.0 if p["rows"] <= 15 else 11.5)
            paths[f"{pid}_q"] = render_nonogram_svg(p, cache_dir / f"{pid}_q.svg", show_solution=False, show_clues=True, cell_px=cpx_q)
            paths[f"{pid}_a"] = render_nonogram_svg(p, cache_dir / f"{pid}_a.svg", show_solution=True, show_clues=False, cell_px=cpx_a)

    return paths


def _build_kdp_interior_typ(volume: dict, lang: str, assets: dict[str, Path], typ_path: Path) -> None:
    spec = volume["spec"]
    pub = volume["publisher"]
    t = spec["titles"][lang]
    legal = pub["legal"]
    w_in = float(spec["trim_in"]["width"])
    h_in = float(spec["trim_in"]["height"])
    is_large = w_in >= 8.0
    n_puzzles = len(volume["puzzles"])
    families = {sec["family"] for sec in spec["sections"]}
    is_nonogram_vol = families == {"nonogram"}

    is_de = lang == "de"
    lbl_toc = "Inhalt" if is_de else "Contents"
    lbl_solutions = "Lösungen" if is_de else "Solutions"
    lbl_family = {
        "loop": ("Rundweg", "Loop Logic"),
        "bridges": ("Brückenrätsel", "Bridges Logic"),
        "nonogram": ("Nonogramm", "Nonogram"),
    }
    lbl_nr = "Nr." if is_de else "No."
    lbl_tier = {1: ("Einstieg", "Foundation"), 2: ("Fordernd", "Challenging"), 3: ("Experte", "Expert")}

    rel = lambda p: p.relative_to(typ_path.parent).as_posix()

    title_emblem = assets["tut_nono_2"] if "tut_nono_2" in assets else assets["tut_loop_2"]
    title_emblem_w = "2.9in" if is_large else "2.1in"
    base_fs = "10.2pt" if is_large else "9.5pt"

    lines: list[str] = []
    lines.append(f"""
#set document(title: "{_esc(t['title'])}", author: "{_esc(pub['brand']['imprint_name'])}")
#set page(
  width: {w_in}in,
  height: {h_in}in,
  margin: (inside: 0.78in, outside: 0.58in, top: 0.62in, bottom: 0.62in),
  header: context {{
    if counter(page).get().first() > 3 {{
      set text(font: "IBM Plex Serif", size: 8.2pt, style: "italic", fill: luma(95))
      grid(
        columns: (1fr, auto),
        align(left)[{_esc(t['series'])}],
        align(right)[#text(style: "normal")[#counter(page).display()]],
      )
      v(-5pt)
      line(length: 100%, stroke: 0.35pt + luma(185))
    }}
  }},
)
#set text(font: "IBM Plex Sans", size: {base_fs}, fill: black, lang: "{lang}")
#set par(leading: 0.65em)
""")

    # --- PAGE 1: CLASSIC EUROPEAN BOOK TITLE PAGE ---
    lines.append(f"""
#page(header: none)[
  #v({"1.2in" if is_large else "0.85in"})
  #align(center)[
    #text(font: "IBM Plex Sans", size: {"9.5pt" if is_large else "8.5pt"}, tracking: 2.2pt, fill: luma(80))[{_esc(pub['brand']['imprint_name'].upper())}]
    #v(14pt)
    #line(length: {"1.8in" if is_large else "1.4in"}, stroke: 0.6pt + black)
    #v(22pt)
    #text(font: "IBM Plex Serif", size: {"30pt" if is_large else "24pt"}, weight: "bold")[{_esc(t['cover_line1'])}]
    #v(3pt)
    #text(font: "IBM Plex Serif", size: {"21pt" if is_large else "17pt"}, style: "italic")[{_esc(t['cover_line2'])}]
    #v(14pt)
    #text(font: "IBM Plex Sans", size: {"11pt" if is_large else "10pt"}, fill: luma(60))[{_esc(t['cover_sub'])}]
    #v({"38pt" if is_large else "28pt"})
    #image("{rel(title_emblem)}", width: {title_emblem_w})
    #v(1fr)
    #line(length: 100%, stroke: 0.45pt + luma(160))
    #v(8pt)
    #text(font: "IBM Plex Serif", size: {"9.2pt" if is_large else "8.5pt"}, style: "italic", fill: luma(70))[
      {_esc(t['series'])} · {"Eindeutig lösbar · Ohne Raten" if is_de else "Unique Solutions · Zero Guessing"}
    ]
  ]
]
""")

    # --- PAGE 2: IMPRESSUM + EU-GPSR + QR COMPANION ---
    qr_title = "Online-Hinweisgeber & E-Ink-Probe" if is_de else "Interactive Hint Companion & E-Ink Sample"
    qr_desc = (
        "Wenn Sie bei einer Aufgabe festhängen, zeigt Ihnen unser kostenloser Begleiter per QR-Code genau den nächsten logischen Schritt – ohne das Motiv zu verraten. Dort finden Sie außerdem eine kostenlose Testdatei für reMarkable, Kindle Scribe und Supernote."
        if (is_de and is_nonogram_vol)
        else (
            "Wenn Sie bei einer Aufgabe festhängen, zeigt Ihnen unser kostenloser Begleiter per QR-Code genau den nächsten logischen Schritt – ohne die Lösung zu verraten. Dort finden Sie außerdem eine kostenlose Testdatei für reMarkable, Kindle Scribe und Supernote."
            if is_de
            else "Whenever you want a gentle nudge without spoiling the answer, scan this code for one logical deduction step at a time. Includes a free 5-page hyperlinked E-Ink device test PDF for reMarkable, Kindle Scribe, and Supernote."
        )
    )
    gpsr_lbl = legal["eu_gpsr_note_de"] if is_de else legal["eu_gpsr_note_en"]
    imp_title = "Impressum & Herstellerangaben (EU-GPSR)" if is_de else "Imprint & EU-GPSR Information"
    if is_nonogram_vol:
        verif_note = (
            f"Editionsvermerk: Alle {n_puzzles} Bildlogik-Rätsel dieses Großformat-Bandes zeigen erkennbare, benannte Motive, wurden mathematisch auf genau eine eindeutige Lösung geprüft und sind rein zeilenlogisch ohne Raten lösbar."
            if is_de
            else f"Editorial Note: Every one of the {n_puzzles} picture-logic puzzles in this large-print volume reveals a recognizable named motif, has been mathematically verified to have one unique solution, and solves purely by line logic without guessing."
        )
    else:
        verif_note = (
            f"Editionsvermerk: Alle {n_puzzles} Aufgaben dieses Bandes wurden mathematisch auf eine einzige eindeutige Lösung geprüft und sind rein deduktiv ohne Probieren lösbar."
            if is_de
            else f"Editorial Note: Every one of the {n_puzzles} puzzles in this volume has been mathematically verified to have one unique solution—solvable purely by human deduction without guessing."
        )

    lines.append(f"""
#page(header: none)[
  #v(0.25in)
  #text(font: "IBM Plex Serif", size: {"12.5pt" if is_large else "11pt"}, weight: "semibold")[{_esc(imp_title)}]
  #v(5pt)
  #line(length: 100%, stroke: 0.6pt + black)
  #v(14pt)
  #set text(size: {"9.2pt" if is_large else "8.6pt"})
  *© {legal['copyright_year']} {_esc(pub['brand']['imprint_name'])}* \\
  {_esc(t['title'])} — {_esc(t['subtitle'])} \\
  {"Ausgabe" if is_de else "Edition"}: {volume['edition_hash']} · Seed {volume['seed']}
  #v(14pt)
  *{_esc(gpsr_lbl)}* \\
  {_esc(legal['company_name'])} \\
  {_esc(legal['street_address'])} \\
  {_esc(legal['postal_city'])} \\
  E-Mail: {_esc(legal['contact_email']).replace('@', '\\@')}
  #v(16pt)
  #box(stroke: (left: 1.5pt + black), inset: (left: 10pt, y: 5pt), width: 100%)[
    #text(font: "IBM Plex Serif", size: {"9.2pt" if is_large else "8.5pt"}, style: "italic", fill: luma(40))[{_esc(verif_note)}]
  ]
  #v(1fr)
  #box(stroke: 0.8pt + black, inset: 14pt, width: 100%)[
    #grid(
      columns: (1.1in, 1fr),
      gutter: 14pt,
      align(center + horizon)[#image("{rel(assets['qr_bw'])}", width: 1.05in)],
      [
        #text(font: "IBM Plex Serif", size: {"11pt" if is_large else "10pt"}, weight: "bold")[{_esc(qr_title)}]
        #v(4pt)
        #text(size: {"8.8pt" if is_large else "8.2pt"})[{_esc(qr_desc)}]
        #v(5pt)
        #text(size: 7.8pt, fill: luma(70))[{_esc(pub['brand']['website_url'])}]
      ]
    )
  ]
]
""")

    # --- PAGE 3: TABLE OF CONTENTS ---
    toc_rows = []
    running = 1
    for sec in spec["sections"]:
        sec_lbl = sec["label_de"] if is_de else sec["label_en"]
        cnt = int(sec["count"])
        grid_dim = f"{sec['rows']}×{sec['cols']}"
        toc_rows.append(
            f'[{_esc(sec_lbl)}], [{lbl_nr} {running:03d}–{running+cnt-1:03d}], [{grid_dim}], [{_difficulty_pips(int(sec["tier"]))}],'
        )
        running += cnt

    sol_note = (
        f"Alle {n_puzzles} geprüften Lösungen inklusive Motivnamen finden Sie übersichtlich ab Seite"
        if (is_de and is_nonogram_vol)
        else (
            f"Alle {n_puzzles} geprüften Lösungen finden Sie übersichtlich ab Seite"
            if is_de
            else (
                f"All {n_puzzles} verified solutions with revealed motif titles begin cleanly on page"
                if is_nonogram_vol
                else f"All {n_puzzles} verified solutions begin cleanly on page"
            )
        )
    )
    lines.append(f"""
#page(header: none)[
  #v(0.35in)
  #text(font: "IBM Plex Serif", size: {"19pt" if is_large else "16pt"}, weight: "bold")[{_esc(lbl_toc)}]
  #v(5pt)
  #line(length: 100%, stroke: 0.8pt + black)
  #v(18pt)
  #table(
    columns: (1fr, auto, auto, auto),
    stroke: (x: none, y: 0.4pt + luma(200)),
    inset: (x: 5pt, y: {"11pt" if is_large else "9pt"}),
    table.header(
      [*{"Abschnitt" if is_de else "Section"}*],
      [*{"Aufgaben" if is_de else "Puzzles"}*],
      [*{"Raster" if is_de else "Grid"}*],
      [*{"Stufe" if is_de else "Level"}*],
    ),
    {chr(10).join(toc_rows)}
  )
  #v(20pt)
  #text(font: "IBM Plex Serif", size: {"9.8pt" if is_large else "9pt"}, style: "italic", fill: luma(60))[
    *{"Lösungsteil:" if is_de else "Solutions Section:"}* {sol_note} #context counter(page).at(<solutions_start>).first().
  ]
]
""")

    # --- TUTORIALS PER FAMILY PRESENT ---
    if "loop" in volume["tutorials"]:
        lbl_loop_name = lbl_family["loop"][0 if is_de else 1]
        loop_rules = (
            """
- Verbinden Sie benachbarte Punkte waagerecht oder senkrecht zu *einem einzigen geschlossenen Rundweg*.
- Der Weg darf sich *niemals kreuzen*, verzweigen oder in mehrere getrennte Schleifen zerfallen.
- Jede Zahl (0–3) gibt exakt an, *wie viele der vier umliegenden Kanten* dieses Feldes Teil des Rundwegs sind. Leere Felder können beliebig viele Linien haben.
- *Einstiegstipp:* Beginnen Sie bei 0-Feldern (alle vier Kanten leer), benachbarten oder diagonalen 3–3-Paaren sowie Ecken mit 3 oder 1. Kein Raten nötig!
"""
            if is_de
            else """
- Connect adjacent dots horizontally or vertically to form *one single closed loop*.
- The loop may *never cross itself*, branch, or split into separate smaller loops.
- Each number (0–3) tells you *exactly how many of its four surrounding edges* belong to the loop. Blank cells may have any number of edges.
- *Where to Start:* Look for 0 cells (all four edges empty), adjacent or diagonal 3–3 pairs, and corner 3 or 1 cells. Every puzzle solves purely by logic.
"""
        )
        tl_h1 = volume["tutorials"]["loop"]["hints"][0]["de" if is_de else "en"] if volume["tutorials"]["loop"]["hints"] else ""
        lines.append(f"""
#pagebreak()
#text(font: "IBM Plex Sans", size: 8pt, tracking: 1.6pt, fill: luma(80))[{"ANLEITUNG I" if is_de else "TUTORIAL I"}]
#v(3pt)
#text(font: "IBM Plex Serif", size: 17pt, weight: "bold")[{_esc(lbl_loop_name)} — {"Regeln & Beispiel" if is_de else "Rules & Worked Example"}]
#v(5pt)
#line(length: 100%, stroke: 0.9pt + black)
#v(9pt)
{loop_rules}
#v(12pt)
#text(font: "IBM Plex Serif", size: 10pt, weight: "semibold")[{"Schritt-für-Schritt-Beispiel (5×5)" if is_de else "Step-by-Step Worked Example (5×5)"}]
#v(8pt)
#grid(
  columns: (1fr, 1fr, 1fr),
  gutter: 10pt,
  align(center)[
    #image("{rel(assets['tut_loop_0'])}", width: 100%)
    #v(4pt)
    #text(font: "IBM Plex Serif", size: 8pt, style: "italic")[1. {"Ausgangsgitter" if is_de else "Start Grid"}]
  ],
  align(center)[
    #image("{rel(assets['tut_loop_1'])}", width: 100%)
    #v(4pt)
    #text(font: "IBM Plex Serif", size: 8pt, style: "italic")[2. {"Erste Deduktionen" if is_de else "Key Deductions"}]
  ],
  align(center)[
    #image("{rel(assets['tut_loop_2'])}", width: 100%)
    #v(4pt)
    #text(font: "IBM Plex Serif", size: 8pt, style: "italic")[3. {"Eindeutige Lösung" if is_de else "Unique Loop"}]
  ],
)
#v(12pt)
#box(stroke: (left: 1.4pt + black), inset: (left: 10pt, y: 5pt), width: 100%)[
  #text(size: 8.3pt)[*{"Erster Schritt:" if is_de else "First Logical Step:"}* {_esc(tl_h1)}]
]
""")

    if "bridges" in volume["tutorials"]:
        lbl_bridges_name = lbl_family["bridges"][0 if is_de else 1]
        bridges_rules = (
            """
- Verbinden Sie die Inseln durch *waagerechte oder senkrechte Brücken* (niemals diagonal).
- Zwischen zwei Inseln dürfen *höchstens zwei parallele Brücken* liegen; Brücken dürfen sich weder kreuzen noch andere Inseln überspringen.
- Die Zahl in jeder Insel gibt die *genaue Gesamtanzahl der dort endenden Brücken* an.
- *Zusammenhangs-Regel:* Am Ende müssen *alle Inseln ein einziges zusammenhängendes Netz* bilden – abgeschottete Teilgruppen sind verboten!
"""
            if is_de
            else """
- Connect the circular islands with *horizontal or vertical bridges* (never diagonal).
- At most *two parallel bridges* may connect any pair of islands; bridges cannot cross other bridges or pass through islands.
- The number inside each island equals the *exact total number of bridges* connected to it.
- *Single Network Rule:* Every island must be reachable from every other island—isolated closed clusters are strictly forbidden.
"""
        )
        tb_h1 = volume["tutorials"]["bridges"]["hints"][0]["de" if is_de else "en"] if volume["tutorials"]["bridges"]["hints"] else ""
        lines.append(f"""
#pagebreak()
#text(font: "IBM Plex Sans", size: 8pt, tracking: 1.6pt, fill: luma(80))[{"ANLEITUNG II" if is_de else "TUTORIAL II"}]
#v(3pt)
#text(font: "IBM Plex Serif", size: 17pt, weight: "bold")[{_esc(lbl_bridges_name)} — {"Regeln & Beispiel" if is_de else "Rules & Worked Example"}]
#v(5pt)
#line(length: 100%, stroke: 0.9pt + black)
#v(9pt)
{bridges_rules}
#v(12pt)
#text(font: "IBM Plex Serif", size: 10pt, weight: "semibold")[{"Schritt-für-Schritt-Beispiel (6×6)" if is_de else "Step-by-Step Worked Example (6×6)"}]
#v(8pt)
#grid(
  columns: (1fr, 1fr, 1fr),
  gutter: 10pt,
  align(center)[
    #image("{rel(assets['tut_bridges_0'])}", width: 100%)
    #v(4pt)
    #text(font: "IBM Plex Serif", size: 8pt, style: "italic")[1. {"Ausgangskarte" if is_de else "Start Islands"}]
  ],
  align(center)[
    #image("{rel(assets['tut_bridges_1'])}", width: 100%)
    #v(4pt)
    #text(font: "IBM Plex Serif", size: 8pt, style: "italic")[2. {"Sichere Brücken" if is_de else "Forced Bridges"}]
  ],
  align(center)[
    #image("{rel(assets['tut_bridges_2'])}", width: 100%)
    #v(4pt)
    #text(font: "IBM Plex Serif", size: 8pt, style: "italic")[3. {"Verbundenes Netz" if is_de else "Complete Network"}]
  ],
)
#v(12pt)
#box(stroke: (left: 1.4pt + black), inset: (left: 10pt, y: 5pt), width: 100%)[
  #text(size: 8.3pt)[*{"Erster Schritt:" if is_de else "First Logical Step:"}* {_esc(tb_h1)}]
]
""")

    if "nonogram" in volume["tutorials"]:
        tn = volume["tutorials"]["nonogram"]
        tut_name = tn["name_de"] if is_de else tn["name_en"]
        nono_rules = (
            """
- Färben Sie die richtigen Kästchen schwarz, um nach und nach ein *erkennbares Bildmotiv* sichtbar zu machen.
- Die Zahlen links neben jeder Zeile und über jeder Spalte nennen in *exakter Reihenfolge* die Längen aller zusammenhängenden schwarzen Blöcke dieser Linie.
- Zwischen zwei aufeinanderfolgenden Blöcken derselben Zeile oder Spalte muss *mindestens ein weißes (leeres) Feld* liegen.
- *Profi-Tipp (Überlappung & Ausschließen):* Beginnen Sie mit großen Zahlen (z. B. einer 8 in einem 8er-Raster oder einer 6, deren mittlere Felder sich immer überlappen). Markieren Sie sicher leere Felder mit einem kleinen *×* – die kräftigen *5×5-Hilfslinien* erleichtern das Abzählen!
"""
            if is_de
            else """
- Shade the correct squares black to gradually uncover a *crisp, recognizable hidden picture*.
- The numbers to the left of each row and above each column list the lengths of every unbroken black block in *exact order*.
- At least *one empty white square* must separate consecutive blocks within the same row or column.
- *Core Technique (Overlap & Mark):* Start with large clues (such as an 8 in an 8-cell line, or a 6 whose center cells overlap regardless of placement). Mark proven empty squares with a light *×*—the bold *5×5 architectural gridlines* make counting effortless!
"""
        )
        tn_h1 = tn["hints"][0]["de" if is_de else "en"] if len(tn["hints"]) > 0 else ""
        tn_h2 = tn["hints"][1]["de" if is_de else "en"] if len(tn["hints"]) > 1 else ""
        lines.append(f"""
#pagebreak()
#text(font: "IBM Plex Sans", size: 8.5pt, tracking: 1.8pt, fill: luma(80))[{"ANLEITUNG & STRATEGIE" if is_de else "RULES & STRATEGY"}]
#v(4pt)
#text(font: "IBM Plex Serif", size: 20pt, weight: "bold")[{_esc("Nonogramme — Regeln & Beispiel" if is_de else "Nonograms — Rules & Worked Example")}]
#v(6pt)
#line(length: 100%, stroke: 0.9pt + black)
#v(12pt)
{nono_rules}
#v(18pt)
#text(font: "IBM Plex Serif", size: 11.5pt, weight: "semibold")[{"Schritt-für-Schritt-Beispiel (8×8)" if is_de else "Step-by-Step Worked Example (8×8)"}]
#v(10pt)
#grid(
  columns: (1fr, 1fr, 1fr),
  gutter: 14pt,
  align(center)[
    #image("{rel(assets['tut_nono_0'])}", width: 100%)
    #v(5pt)
    #text(font: "IBM Plex Serif", size: 8.8pt, style: "italic")[1\\. {"Ausgangsgitter" if is_de else "Start Grid"}]
  ],
  align(center)[
    #image("{rel(assets['tut_nono_1'])}", width: 100%)
    #v(5pt)
    #text(font: "IBM Plex Serif", size: 8.8pt, style: "italic")[2\\. {"Erste Überlappungen" if is_de else "First Deductions"}]
  ],
  align(center)[
    #image("{rel(assets['tut_nono_2'])}", width: 100%)
    #v(5pt)
    #text(font: "IBM Plex Serif", size: 8.8pt, style: "italic")[3\\. {"Motiv:" if is_de else "Motif:"} {_esc(tut_name)}]
  ],
)
#v(18pt)
#box(stroke: (left: 1.6pt + black), inset: (left: 12pt, y: 7pt), width: 100%)[
  #text(size: 9pt)[
    *{"Schritt 1:" if is_de else "Step 1:"}* {_esc(tn_h1)} \\
    #v(4pt)
    *{"Schritt 2:" if is_de else "Step 2:"}* {_esc(tn_h2)}
  ]
]
""")

    # --- PUZZLE SECTIONS ---
    puzzles_by_sec: dict[str, list[dict]] = {}
    for p in volume["puzzles"]:
        puzzles_by_sec.setdefault(p["section_id"], []).append(p)

    for sec in spec["sections"]:
        sec_puzzles = puzzles_by_sec.get(sec["id"], [])
        sec_lbl = sec["label_de"] if is_de else sec["label_en"]
        t_pair = lbl_tier[int(sec["tier"])]
        t_lbl = t_pair[0] if is_de else t_pair[1]
        fam_lbl = lbl_family[sec["family"]][0 if is_de else 1]

        # Refined European book chapter divider page
        lines.append(f"""
#pagebreak()
#v({"3.0in" if is_large else "2.2in"})
#align(center)[
  #text(font: "IBM Plex Sans", size: {"9.5pt" if is_large else "8.5pt"}, tracking: 2pt, fill: luma(90))[{_esc(fam_lbl.upper())} · {_esc(t_lbl.upper())}]
  #v(12pt)
  #line(length: {"1.5in" if is_large else "1.2in"}, stroke: 0.7pt + black)
  #v(16pt)
  #text(font: "IBM Plex Serif", size: {"23pt" if is_large else "19pt"}, weight: "bold")[{_esc(sec_lbl)}]
  #v(12pt)
  #text(font: "IBM Plex Serif", size: {"10.5pt" if is_large else "9.5pt"}, style: "italic", fill: luma(70))[
    {len(sec_puzzles)} {"Aufgaben" if is_de else "Puzzles"} · {sec['rows']}×{sec['cols']} · {_difficulty_pips(int(sec['tier']))}
  ]
]
""")

        if sec["family"] == "nonogram":
            # 1 spacious large-print Nonogram per 8.5x11" page (guaranteed >= 5.5 mm squares!)
            for p in sec_puzzles:
                pid = p["id"]
                num = p["number"]
                if p["rows"] <= 10:
                    img_w, img_h = "5.20in", "6.40in"
                elif p["rows"] <= 15:
                    img_w, img_h = "6.55in", "7.80in"
                else:
                    img_w, img_h = "7.10in", "8.45in"
                reveal_hint = (
                    f"Motiv-Auflösung im Lösungsteil · {lbl_nr} {num:03d}"
                    if is_de
                    else f"Motif title revealed in Solutions · {lbl_nr} {num:03d}"
                )
                lines.append(f"""
#pagebreak()
#block(width: 100%, height: 100%)[
  #grid(
    columns: (auto, 1fr, auto),
    text(font: "IBM Plex Serif", size: 13pt, weight: "bold")[{lbl_nr} {num:03d}],
    align(center + horizon)[#text(font: "IBM Plex Serif", size: 9.5pt, style: "italic", fill: luma(80))[{_esc(fam_lbl)} · {p['rows']}×{p['cols']} · {_esc(t_lbl)}]],
    align(right + horizon)[#text(size: 10pt)[{_difficulty_pips(p['tier'])}]],
  )
  #v(4pt)
  #line(length: 100%, stroke: 0.5pt + luma(165))
  #v(1fr)
  #align(center)[#image("{rel(assets[pid + '_q'])}", width: {img_w}, height: {img_h}, fit: "contain")]
  #v(1fr)
  #line(length: 100%, stroke: 0.35pt + luma(200))
  #v(4pt)
  #align(center)[#text(font: "IBM Plex Serif", size: 8pt, style: "italic", fill: luma(110))[{_esc(reveal_hint)}]]
]
""")
        else:
            # 2 spacious puzzles stacked per 6x9" page (Vol. I Loop & Bridges)
            for i in range(0, len(sec_puzzles), 2):
                pair = sec_puzzles[i : i + 2]
                lines.append("#pagebreak()")
                for idx_in_page, p in enumerate(pair):
                    pid = p["id"]
                    num = p["number"]
                    img_w = "2.95in" if p["rows"] <= 8 else "3.15in"
                    lines.append(f"""
#block(width: 100%)[
  #grid(
    columns: (auto, 1fr, auto),
    text(font: "IBM Plex Serif", size: 10.5pt, weight: "bold")[{lbl_nr} {num:03d}],
    align(center)[#text(font: "IBM Plex Serif", size: 8.5pt, style: "italic", fill: luma(85))[{_esc(fam_lbl)} · {p['rows']}×{p['cols']} · {_esc(t_lbl)}]],
    text(size: 8.5pt)[{_difficulty_pips(p['tier'])}],
  )
  #v(3pt)
  #line(length: 100%, stroke: 0.4pt + luma(175))
  #v(6pt)
  #align(center)[#image("{rel(assets[pid + '_q'])}", width: {img_w}, height: 3.10in, fit: "contain")]
]
""")
                    if idx_in_page == 0 and len(pair) == 2:
                        lines.append("#v(0.24in)")

    # --- SOLUTIONS SECTION ---
    sol_sub = (
        f"Alle {n_puzzles} Lösungen und Bildmotive wurden doppelt auf Eindeutigkeit geprüft."
        if (is_de and is_nonogram_vol)
        else (
            f"Alle {n_puzzles} Lösungen wurden doppelt auf Eindeutigkeit geprüft."
            if is_de
            else (
                f"All {n_puzzles} solutions and motif reveals are doubly verified for uniqueness."
                if is_nonogram_vol
                else f"All {n_puzzles} solutions are doubly verified for uniqueness."
            )
        )
    )
    lines.append(f"""
#pagebreak()
#v({"3.1in" if is_large else "2.3in"})
#align(center)[
  #text(font: "IBM Plex Sans", size: {"9.5pt" if is_large else "8.5pt"}, tracking: 2pt, fill: luma(90))[{_esc(pub['brand']['imprint_name'].upper())}] <solutions_start>
  #v(12pt)
  #line(length: {"1.5in" if is_large else "1.2in"}, stroke: 0.7pt + black)
  #v(16pt)
  #text(font: "IBM Plex Serif", size: {"25pt" if is_large else "21pt"}, weight: "bold")[{_esc(lbl_solutions)}]
  #v(12pt)
  #text(font: "IBM Plex Serif", size: {"10.5pt" if is_large else "9.5pt"}, style: "italic", fill: luma(70))[
    {_esc(sol_sub)}
  ]
]
""")

    all_p = volume["puzzles"]
    if is_nonogram_vol:
        # 6 crisp picture solutions per 8.5x11" page (2 cols x 3 rows) with German/English reveal titles!
        for i in range(0, len(all_p), 6):
            chunk = all_p[i : i + 6]
            cells = []
            for p in chunk:
                pid = p["id"]
                m_name = p["name_de"] if is_de else p["name_en"]
                cap = f"{lbl_nr} {p['number']:03d} — {m_name}"
                cells.append(
                    f'[#align(center)[#image("{rel(assets[pid + "_a"])}", width: 2.38in, height: 2.38in, fit: "contain")#v(5pt)#text(font: "IBM Plex Serif", size: 9pt, weight: "semibold")[{_esc(cap)}]]]'
                )
            lines.append(f"""
#pagebreak()
#grid(
  columns: (1fr, 1fr),
  rows: (2.94in, 2.94in, 2.94in),
  gutter: 12pt,
  {",".join(cells)}
)
""")
    else:
        for i in range(0, len(all_p), 6):
            chunk = all_p[i : i + 6]
            cells = []
            for p in chunk:
                pid = p["id"]
                cells.append(
                    f'[#align(center)[#text(font: "IBM Plex Serif", size: 8pt, weight: "semibold")[{lbl_nr} {p["number"]:03d}]#v(2pt)#image("{rel(assets[pid + "_a"])}", width: 2.05in, height: 2.0in, fit: "contain")]]'
                )
            lines.append(f"""
#pagebreak()
#grid(
  columns: (1fr, 1fr),
  rows: (2.38in, 2.38in, 2.38in),
  gutter: 8pt,
  {",".join(cells)}
)
""")

    # --- FINAL COLOPHON / E-INK STYLUS PAGE ---
    eink_h = "Lieber mit dem Stift auf reMarkable oder Kindle Scribe?" if is_de else "Prefer Solving with a Stylus on reMarkable or Kindle Scribe?"
    eink_p = (
        f"Alle {n_puzzles} Aufgaben dieses Bandes erhalten Sie auch als übersichtliche, vollständig verlinkte E-Ink-Ausgabe (direkter Sprung zwischen Inhaltsverzeichnis, Aufgabe und Lösung). Probieren Sie zuerst unsere kostenlose Testdatei auf Ihrem Gerät aus:"
        if is_de
        else f"All {n_puzzles} puzzles in this volume are also available as an uncluttered, fully hyperlinked E-Ink edition (one-tap jump between Contents, Puzzle, and Solution). Try our free device-test PDF on your tablet first:"
    )
    lines.append(f"""
#pagebreak()
#v({"2.4in" if is_large else "1.6in"})
#box(stroke: 0.9pt + black, inset: {"24pt" if is_large else "18pt"}, width: 100%)[
  #align(center)[
    #text(font: "IBM Plex Sans", size: {"8.5pt" if is_large else "7.8pt"}, tracking: 1.8pt, fill: luma(80))[E-INK EDITION · REMARKABLE · KINDLE SCRIBE · SUPERNOTE]
    #v(10pt)
    #text(font: "IBM Plex Serif", size: {"16pt" if is_large else "13.5pt"}, weight: "bold")[{_esc(eink_h)}]
    #v(10pt)
    #text(size: {"9.6pt" if is_large else "8.8pt"})[{_esc(eink_p)}]
    #v(16pt)
    #image("{rel(assets['qr_bw'])}", width: {"1.4in" if is_large else "1.2in"})
    #v(10pt)
    #text(size: {"8.5pt" if is_large else "7.8pt"}, fill: luma(70))[{_esc(pub['brand']['website_url'])}]
  ]
]
""")

    typ_path.write_text("\n".join(lines), encoding="utf-8")


def _build_kdp_cover_typ(volume: dict, lang: str, page_count: int, assets: dict[str, Path], typ_path: Path) -> None:
    """Two-Tone European Clothbound Editorial Cover (Penguin/Pelican/Diogenes aesthetic)."""
    spec = volume["spec"]
    pub = volume["publisher"]
    t = spec["titles"][lang]
    w_trim = float(spec["trim_in"]["width"])
    h_trim = float(spec["trim_in"]["height"])
    is_large = w_trim >= 8.0
    n_puzzles = len(volume["puzzles"])
    families = {sec["family"] for sec in spec["sections"]}
    is_nonogram_vol = families == {"nonogram"}

    bleed = 0.125
    caliper = 0.0025 if spec["paper"] == "cream" else 0.002252
    spine = round(page_count * caliper, 4)

    total_w = round(2 * w_trim + spine + 2 * bleed, 4)
    total_h = round(h_trim + 2 * bleed, 4)
    bg = spec["cover_bg_hex"]
    cream = spec["paper_inset_hex"]
    brass = spec["accent_hex"]
    roman = spec.get("roman_number", "I")
    is_de = lang == "de"

    rel = lambda p: p.relative_to(typ_path.parent).as_posix()
    bullets_typ = "\n".join(f"- {_esc(b)}" for b in t["back_bullets"])
    if is_nonogram_vol:
        promise_txt = (
            f"Eindeutig lösbar · Ohne Raten · {n_puzzles} Motive"
            if is_de
            else f"Unique Solutions · Zero Guessing · {n_puzzles} Motifs"
        )
    else:
        promise_txt = (
            f"Eindeutig lösbar · Ohne Raten · {n_puzzles} Aufgaben"
            if is_de
            else f"Unique Solutions · Zero Guessing · {n_puzzles} Puzzles"
        )
    spine_txt = f"{pub['brand']['imprint_name']}  ·  {t['cover_line1']} {t['cover_line2']}"

    trim_label_de = f"{str(w_trim).rstrip('0').rstrip('.').replace('.', ',')}×{str(h_trim).rstrip('0').rstrip('.').replace('.', ',')} Zoll"
    trim_label_en = f"{str(w_trim).rstrip('0').rstrip('.')}×{str(h_trim).rstrip('0').rstrip('.')} in"
    if spec["paper"] == "cream":
        paper_note = f"Gedruckt auf Cremepapier · {trim_label_de}" if is_de else f"Printed on Cream Paper · {trim_label_en}"
    else:
        paper_note = f"Gedruckt auf weißem Papier · {trim_label_de}" if is_de else f"Printed on White Paper · {trim_label_en}"

    front_x = bleed + w_trim + spine
    back_x = bleed

    # Responsive editorial proportions for 8.5x11" vs 6x9"
    frame_dx = 0.42 if is_large else 0.32
    frame_dy = 0.56 if is_large else 0.50
    col_dx = 0.72 if is_large else 0.56
    col_dy = 0.84 if is_large else 0.72
    back_dx = 0.68 if is_large else 0.55
    back_dy = 0.80 if is_large else 0.65
    fs_series = "9.2pt" if is_large else "8pt"
    fs_t1 = "37pt" if is_large else "28.5pt"
    fs_t2 = "25.5pt" if is_large else "20.5pt"
    fs_sub = "11.5pt" if is_large else "10.2pt"
    plate_img_w = "4.30in" if is_large else "3.12in"
    plate_img_h = "4.30in" if is_large else "3.12in"
    fs_promise = "9.8pt" if is_large else "8.6pt"
    fs_back_h = "18.5pt" if is_large else "15.5pt"
    fs_back_b = "10.2pt" if is_large else "9pt"
    fs_back_li = "9.8pt" if is_large else "8.6pt"
    spine_fs = "8.5pt" if spine >= 0.32 else "7.5pt"

    cover_typ = f"""
#set page(width: {total_w}in, height: {total_h}in, margin: 0in, fill: rgb("{bg}"))
#set text(font: "IBM Plex Sans", fill: rgb("{cream}"), lang: "{lang}")

// Subtle continuous classic bookbinding brass rules across entire jacket (top & bottom)
#place(top + left, dy: {bleed + 0.36}in)[
  #rect(width: {total_w}in, height: 1.25pt, fill: rgb("{brass}"), stroke: none)
]
#place(bottom + left, dy: -{bleed + 0.36}in)[
  #rect(width: {total_w}in, height: 1.25pt, fill: rgb("{brass}"), stroke: none)
]

// ---------------- BACK COVER ----------------
#place(top + left, dx: {back_x + back_dx}in, dy: {bleed + back_dy}in)[
  #block(width: {w_trim - 2 * back_dx}in, height: {h_trim - 2 * back_dy}in)[
    #text(font: "IBM Plex Sans", size: {fs_series}, fill: rgb("{brass}"), tracking: 2.2pt)[{_esc(t['series'].upper())}]
    #v(12pt)
    #text(font: "IBM Plex Serif", size: {fs_back_h}, weight: "bold", fill: rgb("{cream}"))[{_esc(t['back_headline'])}]
    #v(12pt)
    #line(length: {"1.4in" if is_large else "1.1in"}, stroke: 0.9pt + rgb("{brass}"))
    #v(12pt)
    #text(size: {fs_back_b}, fill: rgb("#DFD9CC"))[{_esc(t['back_blurb'])}]
    #v(18pt)
    #set text(size: {fs_back_li}, fill: rgb("{cream}"))
    #set list(marker: text(fill: rgb("{brass}"))[◆], spacing: {"9pt" if is_large else "7pt"})
    {bullets_typ}
    #v(1fr)
    #grid(
      columns: (1fr, 2.05in),
      gutter: 14pt,
      align(bottom + left)[
        #text(font: "IBM Plex Serif", size: {"9pt" if is_large else "8.2pt"}, style: "italic", fill: rgb("#C5BEB0"))[
          {_esc(pub['brand']['imprint_name'])} \\
          {_esc(t['series'])} \\
          {_esc(paper_note)}
        ]
      ],
      // KDP ISBN barcode clear zone (2.0 x 1.2 in white box)
      align(bottom + right)[
        #rect(width: 2.0in, height: 1.2in, fill: white, stroke: none)
      ]
    )
  ]
]

// ---------------- SPINE ----------------
#place(top + left, dx: {bleed + w_trim}in, dy: {bleed + 0.75}in)[
  #box(width: {spine}in, height: {h_trim - 1.85}in)[
    #align(center + horizon)[
      #rotate(90deg, reflow: true)[
        #text(font: "IBM Plex Serif", size: {spine_fs}, weight: "semibold", fill: rgb("{cream}"), tracking: 0.6pt)[{_esc(spine_txt)}]
      ]
    ]
  ]
]
#place(top + left, dx: {bleed + w_trim}in, dy: {bleed + h_trim - 0.88}in)[
  #box(width: {spine}in, height: 0.42in)[
    #align(center + horizon)[
      #text(font: "IBM Plex Serif", size: 9pt, weight: "bold", fill: rgb("{brass}"))[{roman}]
    ]
  ]
]

// ---------------- FRONT COVER (European Two-Tone Clothbound + Cream Paper Plate) ----------------
// Outer refined brass hairline frame on front jacket
#place(top + left, dx: {front_x + frame_dx}in, dy: {bleed + frame_dy}in)[
  #rect(
    width: {w_trim - 2 * frame_dx}in,
    height: {h_trim - 2 * frame_dy}in,
    fill: none,
    stroke: 0.75pt + rgb("{brass}"),
  )
]

// Front Content Column
#place(top + left, dx: {front_x + col_dx}in, dy: {bleed + col_dy}in)[
  #block(width: {w_trim - 2 * col_dx}in, height: {h_trim - 2 * col_dy}in)[
    #align(center)[
      // Quiet literary series mark
      #text(font: "IBM Plex Sans", size: {fs_series}, tracking: 2.4pt, fill: rgb("{brass}"))[{_esc(pub['brand']['imprint_name'].upper())}  ·  {"BAND" if is_de else "VOL."} {roman}]
      #v({"14pt" if is_large else "12pt"})
      // Authoritative Classic Serif Title (instantly legible at 120px mobile thumbnail!)
      #text(font: "IBM Plex Serif", size: {fs_t1}, weight: "bold", fill: rgb("{cream}"))[{_esc(t['cover_line1'])}]
      #v(2pt)
      #text(font: "IBM Plex Serif", size: {fs_t2}, style: "italic", fill: rgb("{cream}"))[{_esc(t['cover_line2'])}]
      #v({"12pt" if is_large else "10pt"})
      #line(length: {"1.8in" if is_large else "1.5in"}, stroke: 0.9pt + rgb("{brass}"))
      #v({"11pt" if is_large else "9pt"})
      #text(font: "IBM Plex Sans", size: {fs_sub}, weight: "medium", fill: rgb("#E2DCD0"))[{_esc(t['cover_sub'])}]
      #v({"22pt" if is_large else "18pt"})

      // Tactile Warm-Cream Book-Paper Specimen Plate (Ink on Cream — zero dark-mode AI vibe!)
      #box(
        width: 100%,
        fill: rgb("{cream}"),
        stroke: (paint: rgb("{brass}"), thickness: 1.05pt),
        inset: (x: {"20pt" if is_large else "16pt"}, top: {"18pt" if is_large else "14pt"}, bottom: {"14pt" if is_large else "12pt"}),
      )[
        #align(center)[
          #image("{rel(assets['cover_specimen'])}", width: {plate_img_w}, height: {plate_img_h}, fit: "contain")
          #v({"9pt" if is_large else "7pt"})
          #line(length: 62%, stroke: 0.45pt + rgb("#B9B09E"))
          #v({"6pt" if is_large else "5pt"})
          #text(font: "IBM Plex Serif", size: {fs_promise}, style: "italic", fill: rgb("{bg}"))[
            {_esc(promise_txt)}
          ]
        ]
      ]
    ]
  ]
]
"""
    typ_path.write_text(cover_typ, encoding="utf-8")


def _build_eink_typ(
    volume: dict,
    lang: str,
    assets: dict[str, Path],
    typ_path: Path,
    sample_only: bool = False,
) -> None:
    """Hyperlinked E-Ink PDF (reMarkable 2/Paper Pro, Kindle Scribe, Supernote, Boox)."""
    spec = volume["spec"]
    pub = volume["publisher"]
    t = spec["titles"][lang]
    is_de = lang == "de"
    lbl_nr = "Nr." if is_de else "No."
    n_total = len(volume["puzzles"])
    families = {sec["family"] for sec in spec["sections"]}

    if sample_only:
        if "nonogram" in families:
            puzzles = [
                next(p for p in volume["puzzles"] if p["tier"] == 1),
                next(p for p in volume["puzzles"] if p["tier"] == 2),
                next(p for p in volume["puzzles"] if p["tier"] == 2 and p.get("motif_id") != "t2_01_bonsai"),
                next(p for p in volume["puzzles"] if p["tier"] == 3),
            ]
        else:
            puzzles = [
                next(p for p in volume["puzzles"] if p["family"] == "loop" and p["tier"] == 1),
                next(p for p in volume["puzzles"] if p["family"] == "loop" and p["tier"] == 2),
                next(p for p in volume["puzzles"] if p["family"] == "bridges" and p["tier"] == 1),
                next(p for p in volume["puzzles"] if p["family"] == "bridges" and p["tier"] == 2),
            ]
    else:
        puzzles = volume["puzzles"]

    rel = lambda p: p.relative_to(typ_path.parent).as_posix()

    btn_idx = "INHALT" if is_de else "INDEX"
    btn_sol = "LÖSUNG →" if is_de else "SOLUTION →"
    btn_back = "← ZUR AUFGABE" if is_de else "← BACK TO PUZZLE"
    btn_prev = "← VORIGE" if is_de else "← PREV"
    btn_next = "NÄCHSTE →" if is_de else "NEXT →"

    def _fam_short(f: str) -> str:
        if f == "nonogram":
            return "Nonogramm" if is_de else "Nonogram"
        if f == "loop":
            return "Rundweg" if is_de else "Loop"
        return "Brücken" if is_de else "Bridges"

    def _fam_long(f: str) -> str:
        if f == "nonogram":
            return "Nonogramm" if is_de else "Nonogram"
        if f == "loop":
            return "Rundweg" if is_de else "Loop Logic"
        return "Brückenrätsel" if is_de else "Bridges Logic"

    lines: list[str] = []
    lines.append(f"""
#set document(title: "{_esc(t['title'])} — E-Ink Edition", author: "{_esc(pub['brand']['imprint_name'])}")
#set page(width: 157mm, height: 209mm, margin: (x: 11mm, y: 10mm), fill: white)
#set text(font: "IBM Plex Sans", size: 9.5pt, fill: black, lang: "{lang}")

#let navbtn(target, label_txt, dark: false) = link(target)[
  #box(
    fill: if dark {{ black }} else {{ white }},
    stroke: 1.0pt + black,
    inset: (x: 10pt, y: 8.5pt),
    radius: 2pt,
  )[
    #text(font: "IBM Plex Sans", size: 8.5pt, weight: "semibold", fill: if dark {{ white }} else {{ black }})[#label_txt]
  ]
]
""")

    if sample_only:
        subtitle_tag = "Kostenloser E-Ink-Gerätetest (4 Aufgaben + Lösungen)" if is_de else "Free E-Ink Device Test (4 Puzzles + Solutions)"
        idx_buttons = []
        for p in puzzles:
            fam = _fam_short(p["family"])
            idx_buttons.append(f'navbtn(<p_{p["id"]}>, "{lbl_nr} {p["number"]:03d} · {fam} ({p["rows"]}×{p["cols"]})")')
        lines.append(f"""
<toc>
#v(6mm)
#text(font: "IBM Plex Sans", size: 8.5pt, tracking: 2pt, fill: luma(80))[{_esc(pub['brand']['imprint_name'].upper())} · E-INK EDITION]
#v(4pt)
#line(length: 100%, stroke: 1.2pt + black)
#v(12pt)
#text(font: "IBM Plex Serif", size: 19pt, weight: "bold")[{_esc(t['title'])}]
#v(4pt)
#text(font: "IBM Plex Serif", size: 10pt, style: "italic", fill: luma(60))[{_esc(subtitle_tag)}]
#v(16pt)
#text(size: 9pt)[
  {"Tippen Sie mit dem Stift auf eine Aufgabe, um Kontrast, Gittergröße und die 1-Klick-Navigation auf Ihrem reMarkable, Kindle Scribe oder Supernote zu testen:" if is_de else "Tap any puzzle below with your stylus to verify crispness, grid scale, and 1-tap navigation on your reMarkable, Kindle Scribe, or Supernote:"}
]
#v(14pt)
#grid(
  columns: (1fr, 1fr),
  gutter: 10pt,
  {",".join(idx_buttons)}
)
#v(1fr)
#box(stroke: 0.9pt + black, inset: 10pt, width: 100%)[
  #text(size: 8.2pt)[
    *{"Vollversion" if is_de else "Full Edition"} ({n_total} {"verlinkte Aufgaben" if is_de else "Hyperlinked Puzzles"} · DE + EN):* {_esc(pub['brand']['polar_checkout_url'])}
  ]
]
""")
    else:
        sec_btns = []
        for sec in spec["sections"]:
            sl = sec["label_de"] if is_de else sec["label_en"]
            sec_btns.append(f'navbtn(<sec_{sec["id"]}>, "{_esc(sl)}", dark: true)')
        lines.append(f"""
<toc>
#v(6mm)
#text(font: "IBM Plex Sans", size: 8.5pt, tracking: 2pt, fill: luma(80))[{_esc(pub['brand']['imprint_name'].upper())} · HYPERLINKED E-INK EDITION]
#v(4pt)
#line(length: 100%, stroke: 1.2pt + black)
#v(12pt)
#text(font: "IBM Plex Serif", size: 19pt, weight: "bold")[{_esc(t['title'])}]
#v(4pt)
#text(font: "IBM Plex Serif", size: 10pt, style: "italic", fill: luma(60))[{_esc(t['cover_sub'])}]
#v(18pt)
#stack(dir: ttb, spacing: 10pt, {", ".join(sec_btns)})
#v(1fr)
#text(font: "IBM Plex Serif", size: 8pt, style: "italic", fill: luma(80))[Edition {volume['edition_hash']} · {n_total} {"geprüfte Aufgaben" if is_de else "verified puzzles"}]
""")
        by_sec: dict[str, list[dict]] = {}
        for p in puzzles:
            by_sec.setdefault(p["section_id"], []).append(p)
        for sec in spec["sections"]:
            sl = sec["label_de"] if is_de else sec["label_en"]
            btns = [f'navbtn(<p_{p["id"]}>, "{lbl_nr} {p["number"]:03d}")' for p in by_sec.get(sec["id"], [])]
            lines.append(f"""
#pagebreak()
<sec_{sec['id']}>
#grid(
  columns: (auto, 1fr),
  gutter: 10pt,
  navbtn(<toc>, "{btn_idx}", dark: true),
  align(right + horizon)[#text(font: "IBM Plex Serif", size: 12pt, weight: "bold")[{_esc(sl)}]]
)
#v(10pt)
#grid(
  columns: (1fr, 1fr, 1fr, 1fr, 1fr),
  gutter: 7pt,
  {",".join(btns)}
)
""")

    for idx, p in enumerate(puzzles):
        pid = p["id"]
        fam = _fam_long(p["family"])
        prev_lbl = f"<p_{puzzles[idx-1]['id']}>" if idx > 0 else "<toc>"
        next_lbl = f"<p_{puzzles[idx+1]['id']}>" if idx + 1 < len(puzzles) else f"<a_{pid}>"
        q_w = "132mm" if p["family"] == "nonogram" else "126mm"
        q_h = "146mm" if p["family"] == "nonogram" else "142mm"
        lines.append(f"""
#pagebreak()
<p_{pid}>
#grid(
  columns: (auto, 1fr, auto),
  align: horizon,
  navbtn(<toc>, "{btn_idx}"),
  align(center)[#text(font: "IBM Plex Serif", size: 10.5pt, weight: "bold")[{lbl_nr} {p['number']:03d} · {_esc(fam)} · {p['rows']}×{p['cols']}]],
  navbtn(<a_{pid}>, "{btn_sol}", dark: true),
)
#v(6pt)
#line(length: 100%, stroke: 0.5pt + black)
#v(1fr)
#align(center)[#image("{rel(assets[pid + '_q'])}", width: {q_w}, height: {q_h}, fit: "contain")]
#v(1fr)
#grid(
  columns: (auto, 1fr, auto),
  navbtn({prev_lbl}, "{btn_prev}"),
  align(center + horizon)[#text(size: 8.5pt, fill: luma(80))[{_difficulty_pips(p['tier'])}]],
  navbtn({next_lbl}, "{btn_next}"),
)
""")

    for idx, p in enumerate(puzzles):
        pid = p["id"]
        sol_title = f"{'Lösung' if is_de else 'Solution'} {lbl_nr} {p['number']:03d}"
        if p["family"] == "nonogram":
            m_name = p["name_de"] if is_de else p["name_en"]
            sol_title = f"{sol_title} — {m_name}"
        lines.append(f"""
#pagebreak()
<a_{pid}>
#grid(
  columns: (auto, 1fr, auto),
  align: horizon,
  navbtn(<p_{pid}>, "{btn_back}", dark: true),
  align(center)[#text(font: "IBM Plex Serif", size: 10.5pt, weight: "bold")[{_esc(sol_title)}]],
  navbtn(<toc>, "{btn_idx}"),
)
#v(6pt)
#line(length: 100%, stroke: 0.5pt + black)
#v(1fr)
#align(center)[#image("{rel(assets[pid + '_a'])}", width: 118mm, height: 138mm, fit: "contain")]
#v(1fr)
""")

    typ_path.write_text("\n".join(lines), encoding="utf-8")


def render_all(volume_json: Path, out_dir: Path) -> dict[str, int]:
    volume = json.loads(volume_json.read_text(encoding="utf-8"))
    vid = volume["volume_id"]
    work_dir = out_dir / "_typst_work"
    svg_dir = work_dir / "svg"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    print("Rendering pure vector SVGs (European editorial ink plates)...")
    assets = _prepare_assets(volume, svg_dir)

    import pymupdf as fitz

    page_counts: dict[str, int] = {}
    for lang in ("de", "en"):
        print(f"Compiling KDP Print Interior ({lang.upper()})...")
        typ_int = work_dir / f"{vid}_interior_{lang}.typ"
        pdf_int = out_dir / f"{vid}_kdp_interior_{lang}.pdf"
        _build_kdp_interior_typ(volume, lang, assets, typ_int)
        typst.compile(str(typ_int), output=str(pdf_int))

        with fitz.open(pdf_int) as doc:
            pages = len(doc)
        page_counts[lang] = pages
        print(f"  -> {pdf_int.name}: {pages} pages")

        print(f"Compiling KDP Dynamic-Spine Editorial Cover ({lang.upper()}, {pages} pp)...")
        typ_cov = work_dir / f"{vid}_cover_{lang}.typ"
        pdf_cov = out_dir / f"{vid}_kdp_cover_{lang}.pdf"
        _build_kdp_cover_typ(volume, lang, pages, assets, typ_cov)
        typst.compile(str(typ_cov), output=str(pdf_cov))

        print(f"Compiling Hyperlinked E-Ink Full Edition ({lang.upper()})...")
        typ_eink = work_dir / f"{vid}_eink_{lang}.typ"
        pdf_eink = out_dir / f"{vid}_eink_full_{lang}.pdf"
        _build_eink_typ(volume, lang, assets, typ_eink, sample_only=False)
        typst.compile(str(typ_eink), output=str(pdf_eink))

        print(f"Compiling Free E-Ink Device-Test Sample ({lang.upper()})...")
        typ_samp = work_dir / f"{vid}_eink_sample_{lang}.typ"
        pdf_samp = out_dir / f"{vid}_eink_sample_{lang}.pdf"
        _build_eink_typ(volume, lang, assets, typ_samp, sample_only=True)
        typst.compile(str(typ_samp), output=str(pdf_samp))

    return page_counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    counts = render_all(args.volume, args.out_dir)
    print("Compiled page counts:", counts)


if __name__ == "__main__":
    main()
