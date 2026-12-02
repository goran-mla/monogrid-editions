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


def _difficulty_pips(tier: int) -> str:
    return "● " * tier + "○ " * (3 - tier)


def _prepare_assets(volume: dict, cache_dir: Path) -> dict[str, Path]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    cover_ink = volume["spec"]["cover_bg_hex"]

    qr_url = volume["publisher"]["brand"]["website_url"]
    paths["qr_bw"] = generate_qr_svg(qr_url, cache_dir / "qr_bw.svg", fg="#000000", bg="#FFFFFF")

    # Tactile ink-on-cream cover specimen plate (clean 9x9 Hard Loop with subtle shaded loop interior)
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

    # Tutorials (3 panels each)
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

    tb = volume["tutorials"]["bridges"]
    paths["tut_bridges_0"] = render_bridges_svg(tb, cache_dir / "tut_bridges_0.svg", show_solution=False, cell_px=28.0)
    mid_b = []
    for h in tb["hints"][:3]:
        mid_b.extend(tuple(x) for x in h.get("edges_set", []))
    paths["tut_bridges_1"] = render_bridges_svg(
        tb, cache_dir / "tut_bridges_1.svg", show_solution=False, partial_bridges=mid_b, cell_px=28.0
    )
    paths["tut_bridges_2"] = render_bridges_svg(tb, cache_dir / "tut_bridges_2.svg", show_solution=True, cell_px=28.0)

    for p in volume["puzzles"]:
        pid = p["id"]
        if p["family"] == "loop":
            paths[f"{pid}_q"] = render_loop_svg(p, cache_dir / f"{pid}_q.svg", show_solution=False, cell_px=26.0)
            paths[f"{pid}_a"] = render_loop_svg(p, cache_dir / f"{pid}_a.svg", show_solution=True, cell_px=18.0)
        else:
            paths[f"{pid}_q"] = render_bridges_svg(p, cache_dir / f"{pid}_q.svg", show_solution=False, cell_px=24.0)
            paths[f"{pid}_a"] = render_bridges_svg(p, cache_dir / f"{pid}_a.svg", show_solution=True, cell_px=17.0)

    return paths


def _build_kdp_interior_typ(volume: dict, lang: str, assets: dict[str, Path], typ_path: Path) -> None:
    spec = volume["spec"]
    pub = volume["publisher"]
    t = spec["titles"][lang]
    legal = pub["legal"]
    w_in = spec["trim_in"]["width"]
    h_in = spec["trim_in"]["height"]

    is_de = lang == "de"
    lbl_toc = "Inhalt" if is_de else "Contents"
    lbl_solutions = "Lösungen" if is_de else "Solutions"
    lbl_loop_name = "Rundweg" if is_de else "Loop Logic"
    lbl_bridges_name = "Brückenrätsel" if is_de else "Bridges Logic"
    lbl_nr = "Nr." if is_de else "No."
    lbl_tier = {1: ("Einstieg", "Foundation"), 2: ("Fordernd", "Challenging"), 3: ("Experte", "Expert")}

    rel = lambda p: p.relative_to(typ_path.parent).as_posix()

    lines: list[str] = []
    lines.append(f"""
#set document(title: "{_esc(t['title'])}", author: "{_esc(pub['brand']['imprint_name'])}")
#set page(
  width: {w_in}in,
  height: {h_in}in,
  margin: (inside: 0.78in, outside: 0.58in, top: 0.64in, bottom: 0.64in),
  header: context {{
    if counter(page).get().first() > 3 {{
      set text(font: "IBM Plex Serif", size: 8pt, style: "italic", fill: luma(95))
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
#set text(font: "IBM Plex Sans", size: 9.5pt, fill: black, lang: "{lang}")
#set par(leading: 0.65em)
""")

    # --- PAGE 1: CLASSIC EUROPEAN BOOK TITLE PAGE ---
    lines.append(f"""
#page(header: none)[
  #v(0.85in)
  #align(center)[
    #text(font: "IBM Plex Sans", size: 8.5pt, tracking: 2.2pt, fill: luma(80))[{_esc(pub['brand']['imprint_name'].upper())}]
    #v(14pt)
    #line(length: 1.4in, stroke: 0.6pt + black)
    #v(20pt)
    #text(font: "IBM Plex Serif", size: 24pt, weight: "bold")[{_esc(t['cover_line1'])}]
    #v(2pt)
    #text(font: "IBM Plex Serif", size: 17pt, style: "italic")[{_esc(t['cover_line2'])}]
    #v(12pt)
    #text(font: "IBM Plex Sans", size: 10pt, fill: luma(60))[{_esc(t['cover_sub'])}]
    #v(28pt)
    #image("{rel(assets['tut_loop_2'])}", width: 2.1in)
    #v(1fr)
    #line(length: 100%, stroke: 0.45pt + luma(160))
    #v(7pt)
    #text(font: "IBM Plex Serif", size: 8.5pt, style: "italic", fill: luma(70))[
      {_esc(t['series'])} · {"Eindeutig lösbar · Ohne Raten" if is_de else "Unique Solutions · Zero Guessing"}
    ]
  ]
]
""")

    # --- PAGE 2: IMPRESSUM + EU-GPSR (REAL GORAN S.P.) + QR COMPANION ---
    qr_title = "Online-Hinweisgeber & E-Ink-Probe" if is_de else "Interactive Hint Companion & E-Ink Sample"
    qr_desc = (
        "Wenn Sie bei einer Aufgabe festhängen, zeigt Ihnen unser kostenloser Begleiter per QR-Code genau den nächsten logischen Schritt – ohne die Lösung zu verraten. Dort finden Sie außerdem eine kostenlose Testdatei für reMarkable, Kindle Scribe und Supernote."
        if is_de
        else "Whenever you want a gentle nudge without spoiling the answer, scan this code for one logical deduction step at a time. Includes a free 5-page hyperlinked E-Ink device test PDF for reMarkable, Kindle Scribe, and Supernote."
    )
    gpsr_lbl = legal["eu_gpsr_note_de"] if is_de else legal["eu_gpsr_note_en"]
    imp_title = "Impressum & Herstellerangaben (EU-GPSR)" if is_de else "Imprint & EU-GPSR Information"
    verif_note = (
        "Editionsvermerk: Alle 200 Aufgaben dieses Bandes wurden mathematisch auf eine einzige eindeutige Lösung geprüft und sind rein deduktiv ohne Probieren lösbar."
        if is_de
        else "Editorial Note: Every one of the 200 puzzles in this volume has been mathematically verified to have one unique solution—solvable purely by human deduction without guessing."
    )

    lines.append(f"""
#page(header: none)[
  #v(0.25in)
  #text(font: "IBM Plex Serif", size: 11pt, weight: "semibold")[{_esc(imp_title)}]
  #v(5pt)
  #line(length: 100%, stroke: 0.6pt + black)
  #v(12pt)
  #set text(size: 8.6pt)
  *© {legal['copyright_year']} {_esc(pub['brand']['imprint_name'])}* \\
  {_esc(t['title'])} — {_esc(t['subtitle'])} \\
  {"Ausgabe" if is_de else "Edition"}: {volume['edition_hash']} · Seed {volume['seed']}
  #v(12pt)
  *{_esc(gpsr_lbl)}* \\
  {_esc(legal['company_name'])} \\
  {_esc(legal['street_address'])} \\
  {_esc(legal['postal_city'])} \\
  E-Mail: {_esc(legal['contact_email']).replace('@', '\\@')}
  #v(14pt)
  #box(stroke: (left: 1.5pt + black), inset: (left: 10pt, y: 4pt), width: 100%)[
    #text(font: "IBM Plex Serif", size: 8.5pt, style: "italic", fill: luma(40))[{_esc(verif_note)}]
  ]
  #v(1fr)
  #box(stroke: 0.8pt + black, inset: 12pt, width: 100%)[
    #grid(
      columns: (1.0in, 1fr),
      gutter: 12pt,
      align(center + horizon)[#image("{rel(assets['qr_bw'])}", width: 0.96in)],
      [
        #text(font: "IBM Plex Serif", size: 10pt, weight: "bold")[{_esc(qr_title)}]
        #v(4pt)
        #text(size: 8.2pt)[{_esc(qr_desc)}]
        #v(5pt)
        #text(size: 7.4pt, fill: luma(70))[{_esc(pub['brand']['website_url'])}]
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

    lines.append(f"""
#page(header: none)[
  #v(0.3in)
  #text(font: "IBM Plex Serif", size: 16pt, weight: "bold")[{_esc(lbl_toc)}]
  #v(5pt)
  #line(length: 100%, stroke: 0.8pt + black)
  #v(16pt)
  #table(
    columns: (1fr, auto, auto, auto),
    stroke: (x: none, y: 0.4pt + luma(200)),
    inset: (x: 4pt, y: 9pt),
    table.header(
      [*{"Abschnitt" if is_de else "Section"}*],
      [*{"Aufgaben" if is_de else "Puzzles"}*],
      [*{"Raster" if is_de else "Grid"}*],
      [*{"Stufe" if is_de else "Level"}*],
    ),
    {chr(10).join(toc_rows)}
  )
  #v(18pt)
  #text(font: "IBM Plex Serif", size: 9pt, style: "italic", fill: luma(60))[
    *{"Lösungsteil:" if is_de else "Solutions Section:"}* {"Alle 200 geprüften Lösungen finden Sie übersichtlich ab Seite" if is_de else "All 200 verified solutions begin cleanly on page"} #context counter(page).at(<solutions_start>).first().
  ]
]
""")

    # --- TUTORIAL 1: LOOP LOGIC (RUNDWEG) ---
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

    # --- TUTORIAL 2: BRIDGES LOGIC (BRÜCKENRÄTSEL) ---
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

    # --- PUZZLE SECTIONS (2 spacious puzzles stacked per page) ---
    puzzles_by_sec: dict[str, list[dict]] = {}
    for p in volume["puzzles"]:
        puzzles_by_sec.setdefault(p["section_id"], []).append(p)

    for sec in spec["sections"]:
        sec_puzzles = puzzles_by_sec.get(sec["id"], [])
        sec_lbl = sec["label_de"] if is_de else sec["label_en"]
        t_pair = lbl_tier[int(sec["tier"])]
        t_lbl = t_pair[0] if is_de else t_pair[1]
        fam_lbl = lbl_loop_name if sec["family"] == "loop" else lbl_bridges_name

        # Refined European book chapter divider page
        lines.append(f"""
#pagebreak()
#v(2.2in)
#align(center)[
  #text(font: "IBM Plex Sans", size: 8.5pt, tracking: 2pt, fill: luma(90))[{_esc(fam_lbl.upper())} · {_esc(t_lbl.upper())}]
  #v(10pt)
  #line(length: 1.2in, stroke: 0.7pt + black)
  #v(14pt)
  #text(font: "IBM Plex Serif", size: 19pt, weight: "bold")[{_esc(sec_lbl)}]
  #v(10pt)
  #text(font: "IBM Plex Serif", size: 9.5pt, style: "italic", fill: luma(70))[
    {len(sec_puzzles)} {"Aufgaben" if is_de else "Puzzles"} · {sec['rows']}×{sec['cols']} · {_difficulty_pips(int(sec['tier']))}
  ]
]
""")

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
    lines.append(f"""
#pagebreak()
#v(2.3in)
#align(center)[
  #text(font: "IBM Plex Sans", size: 8.5pt, tracking: 2pt, fill: luma(90))[{_esc(pub['brand']['imprint_name'].upper())}] <solutions_start>
  #v(10pt)
  #line(length: 1.2in, stroke: 0.7pt + black)
  #v(14pt)
  #text(font: "IBM Plex Serif", size: 21pt, weight: "bold")[{_esc(lbl_solutions)}]
  #v(10pt)
  #text(font: "IBM Plex Serif", size: 9.5pt, style: "italic", fill: luma(70))[
    {"Alle 200 Lösungen wurden doppelt auf Eindeutigkeit geprüft." if is_de else "All 200 solutions are doubly verified for uniqueness."}
  ]
]
""")

    all_p = volume["puzzles"]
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
        "Alle 200 Aufgaben dieses Bandes erhalten Sie auch als übersichtliche, vollständig verlinkte E-Ink-Ausgabe (direkter Sprung zwischen Inhaltsverzeichnis, Aufgabe und Lösung). Probieren Sie zuerst unsere kostenlose Testdatei auf Ihrem Gerät aus:"
        if is_de
        else "All 200 puzzles in this volume are also available as an uncluttered, fully hyperlinked E-Ink edition (one-tap jump between Contents, Puzzle, and Solution). Try our free device-test PDF on your tablet first:"
    )
    lines.append(f"""
#pagebreak()
#v(1.6in)
#box(stroke: 0.9pt + black, inset: 18pt, width: 100%)[
  #align(center)[
    #text(font: "IBM Plex Sans", size: 7.8pt, tracking: 1.8pt, fill: luma(80))[E-INK EDITION · REMARKABLE · KINDLE SCRIBE · SUPERNOTE]
    #v(8pt)
    #text(font: "IBM Plex Serif", size: 13.5pt, weight: "bold")[{_esc(eink_h)}]
    #v(8pt)
    #text(size: 8.8pt)[{_esc(eink_p)}]
    #v(14pt)
    #image("{rel(assets['qr_bw'])}", width: 1.2in)
    #v(8pt)
    #text(size: 7.8pt, fill: luma(70))[{_esc(pub['brand']['website_url'])}]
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
    bleed = 0.125
    caliper = 0.0025 if spec["paper"] == "cream" else 0.002252
    spine = round(page_count * caliper, 4)

    total_w = round(2 * w_trim + spine + 2 * bleed, 4)
    total_h = round(h_trim + 2 * bleed, 4)
    bg = spec["cover_bg_hex"]           # Deep Prussian Editorial Indigo (#1B3142)
    cream = spec["paper_inset_hex"]     # Warm Book Cream (#F5EFE2)
    brass = spec["accent_hex"]          # Muted Bookbinding Brass (#B5893D)
    roman = spec.get("roman_number", "I")
    is_de = lang == "de"

    rel = lambda p: p.relative_to(typ_path.parent).as_posix()
    bullets_typ = "\n".join(f"- {_esc(b)}" for b in t["back_bullets"])
    promise_txt = "Eindeutig lösbar · Ohne Raten · 200 Aufgaben" if is_de else "Unique Solutions · Zero Guessing · 200 Puzzles"
    spine_txt = f"{pub['brand']['imprint_name']}  ·  {t['cover_line1']} {t['cover_line2']}"

    front_x = bleed + w_trim + spine
    back_x = bleed

    cover_typ = f"""
#set page(width: {total_w}in, height: {total_h}in, margin: 0in, fill: rgb("{bg}"))
#set text(font: "IBM Plex Sans", fill: rgb("{cream}"), lang: "{lang}")

// Subtle continuous classic bookbinding brass rules across entire jacket (top & bottom)
#place(top + left, dy: {bleed + 0.34}in)[
  #rect(width: {total_w}in, height: 1.2pt, fill: rgb("{brass}"), stroke: none)
]
#place(bottom + left, dy: -{bleed + 0.34}in)[
  #rect(width: {total_w}in, height: 1.2pt, fill: rgb("{brass}"), stroke: none)
]

// ---------------- BACK COVER ----------------
#place(top + left, dx: {back_x + 0.55}in, dy: {bleed + 0.65}in)[
  #block(width: {w_trim - 1.1}in, height: {h_trim - 1.3}in)[
    #text(font: "IBM Plex Sans", size: 8pt, fill: rgb("{brass}"), tracking: 2pt)[{_esc(t['series'].upper())}]
    #v(10pt)
    #text(font: "IBM Plex Serif", size: 15.5pt, weight: "bold", fill: rgb("{cream}"))[{_esc(t['back_headline'])}]
    #v(10pt)
    #line(length: 1.1in, stroke: 0.9pt + rgb("{brass}"))
    #v(10pt)
    #text(size: 9pt, fill: rgb("#DFD9CC"))[{_esc(t['back_blurb'])}]
    #v(14pt)
    #set text(size: 8.6pt, fill: rgb("{cream}"))
    #set list(marker: text(fill: rgb("{brass}"))[◆], spacing: 7pt)
    {bullets_typ}
    #v(1fr)
    #grid(
      columns: (1fr, 2.05in),
      gutter: 12pt,
      align(bottom + left)[
        #text(font: "IBM Plex Serif", size: 8.2pt, style: "italic", fill: rgb("#C5BEB0"))[
          {_esc(pub['brand']['imprint_name'])} \\
          {_esc(t['series'])} \\
          {"Gedruckt auf Cremepapier · 6×9 Zoll" if is_de else "Printed on Cream Paper · 6×9 in"}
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
  #box(width: {spine}in, height: {h_trim - 1.8}in)[
    #align(center + horizon)[
      #rotate(90deg, reflow: true)[
        #text(font: "IBM Plex Serif", size: 8.5pt, weight: "semibold", fill: rgb("{cream}"), tracking: 0.6pt)[{_esc(spine_txt)}]
      ]
    ]
  ]
]
#place(top + left, dx: {bleed + w_trim}in, dy: {bleed + h_trim - 0.85}in)[
  #box(width: {spine}in, height: 0.4in)[
    #align(center + horizon)[
      #text(font: "IBM Plex Serif", size: 9pt, weight: "bold", fill: rgb("{brass}"))[{roman}]
    ]
  ]
]

// ---------------- FRONT COVER (European Two-Tone Clothbound + Cream Paper Plate) ----------------
// Outer refined brass hairline frame on front jacket
#place(top + left, dx: {front_x + 0.32}in, dy: {bleed + 0.50}in)[
  #rect(
    width: {w_trim - 0.64}in,
    height: {h_trim - 1.00}in,
    fill: none,
    stroke: 0.7pt + rgb("{brass}"),
  )
]

// Front Content Column
#place(top + left, dx: {front_x + 0.56}in, dy: {bleed + 0.72}in)[
  #block(width: {w_trim - 1.12}in, height: {h_trim - 1.44}in)[
    #align(center)[
      // Quiet literary series mark
      #text(font: "IBM Plex Sans", size: 8pt, tracking: 2.4pt, fill: rgb("{brass}"))[{_esc(pub['brand']['imprint_name'].upper())}  ·  {"BAND" if is_de else "VOL."} {roman}]
      #v(12pt)
      // Authoritative Classic Serif Title (instantly legible at 120px mobile thumbnail!)
      #text(font: "IBM Plex Serif", size: 28.5pt, weight: "bold", fill: rgb("{cream}"))[{_esc(t['cover_line1'])}]
      #v(1pt)
      #text(font: "IBM Plex Serif", size: 20.5pt, style: "italic", fill: rgb("{cream}"))[{_esc(t['cover_line2'])}]
      #v(10pt)
      #line(length: 1.5in, stroke: 0.9pt + rgb("{brass}"))
      #v(9pt)
      #text(font: "IBM Plex Sans", size: 10.2pt, weight: "medium", fill: rgb("#E2DCD0"))[{_esc(t['cover_sub'])}]
      #v(18pt)

      // Tactile Warm-Cream Book-Paper Specimen Plate (Ink on Cream — zero dark-mode AI vibe!)
      #box(
        width: 100%,
        fill: rgb("{cream}"),
        stroke: (paint: rgb("{brass}"), thickness: 1.0pt),
        inset: (x: 16pt, top: 14pt, bottom: 12pt),
      )[
        #align(center)[
          #image("{rel(assets['cover_specimen'])}", width: 3.12in)
          #v(7pt)
          #line(length: 60%, stroke: 0.45pt + rgb("#B9B09E"))
          #v(5pt)
          #text(font: "IBM Plex Serif", size: 8.6pt, style: "italic", fill: rgb("{bg}"))[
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

    if sample_only:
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
            fam = ("Rundweg" if p["family"] == "loop" else "Brücken") if is_de else ("Loop" if p["family"] == "loop" else "Bridges")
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
    *{"Vollversion (200 verlinkte Aufgaben · DE + EN):" if is_de else "Full Edition (200 Hyperlinked Puzzles · DE + EN):"}* {_esc(pub['brand']['polar_checkout_url'])}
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
#text(font: "IBM Plex Serif", size: 8pt, style: "italic", fill: luma(80))[Edition {volume['edition_hash']} · 200 {"geprüfte Aufgaben" if is_de else "verified puzzles"}]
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
        fam = ("Rundweg" if p["family"] == "loop" else "Brückenrätsel") if is_de else ("Loop Logic" if p["family"] == "loop" else "Bridges Logic")
        prev_lbl = f"<p_{puzzles[idx-1]['id']}>" if idx > 0 else "<toc>"
        next_lbl = f"<p_{puzzles[idx+1]['id']}>" if idx + 1 < len(puzzles) else f"<a_{pid}>"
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
#align(center)[#image("{rel(assets[pid + '_q'])}", width: 126mm, height: 142mm, fit: "contain")]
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
        lines.append(f"""
#pagebreak()
<a_{pid}>
#grid(
  columns: (auto, 1fr, auto),
  align: horizon,
  navbtn(<p_{pid}>, "{btn_back}", dark: true),
  align(center)[#text(font: "IBM Plex Serif", size: 10.5pt, weight: "bold")[{"Lösung" if is_de else "Solution"} {lbl_nr} {p['number']:03d}]],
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
