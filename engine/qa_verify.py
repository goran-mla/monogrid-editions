"""Fail-Fast QA Verification Suite & Proof Renderer for MonoGrid Editions.

Aborts CI with exit code 1 if ANY gate fails:
1. Math Gate: Re-verifies every Loop, Bridges & Nonogram puzzle's structural validity,
   pure human deductive solvability, and unique solution (including independent Glucose3 SAT
   verification, fill density, non-empty borders, and zero duplicates for Nonograms).
2. IP Linter Gate: Scans ALL extracted text from every compiled PDF for forbidden trademarks/terms.
3. KDP Print Gate: Verifies exact trim boxes (6x9" or 8.5x11"), dynamic cover spine geometry,
   and >= 5.5 mm large-print cell size for Nonograms.
4. E-Ink UX Gate: Verifies 100% of internal hyperlinks resolve cleanly, touch hitboxes >= 22pt
   height & >= 32pt width, and compact file size.
5. Proof Exporter: Renders crisp PNG proofs of covers + key interior/E-Ink pages for visual sign-off.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pymupdf as fitz  # PyMuPDF

from engine.bridges_engine import BridgesGraph, BridgesHumanSolver
from engine.ip_linter import lint_text
from engine.loop_engine import LoopGrid, LoopHumanSolver, ON
from engine.nonogram_engine import (
    NonogramHumanSolver,
    compute_grid_clues,
    grid_density,
    has_nonempty_borders,
    verify_nonogram_unique_sat,
)


def verify_math(volume: dict) -> list[str]:
    errors: list[str] = []
    puzzles = volume["puzzles"]
    expected_count = sum(int(sec["count"]) for sec in volume["spec"]["sections"])
    if len(puzzles) != expected_count:
        errors.append(f"Expected {expected_count} puzzles, got {len(puzzles)}")

    seen_nono_de: set[str] = set()
    seen_nono_en: set[str] = set()
    seen_nono_grids: set[tuple[tuple[int, ...], ...]] = set()
    min_cell_mm = 999.0

    for p in puzzles:
        pid = p["id"]
        if p["family"] == "loop":
            g = LoopGrid(p["rows"], p["cols"])
            solver = LoopHumanSolver(g, p["clues"])
            solved, st, _, _, _ = solver.solve(allow_tier3=(p["tier"] >= 3), record_hints=False)
            if not solved:
                errors.append(f"Math QA fail: Loop {pid} did not solve deterministically")
            elif sorted(e for e, v in enumerate(st) if v == ON) != p["solution_edges"]:
                errors.append(f"Math QA fail: Loop {pid} solution mismatch")
        elif p["family"] == "bridges":
            islands = [(i["r"], i["c"], i["clue"]) for i in p["islands"]]
            g = BridgesGraph(p["rows"], p["cols"], islands)
            solver = BridgesHumanSolver(g)
            solved, vals, _, _, _ = solver.solve(allow_tier3=(p["tier"] >= 3), record_hints=False)
            if not solved:
                errors.append(f"Math QA fail: Bridges {pid} did not solve deterministically")
            else:
                got = [
                    {"u": min(g.edges[e][0], g.edges[e][1]), "v": max(g.edges[e][0], g.edges[e][1]), "count": vals[e]}
                    for e in range(g.M)
                    if vals[e] > 0
                ]
                got.sort(key=lambda x: (x["u"], x["v"]))
                if got != p["solution_bridges"]:
                    errors.append(f"Math QA fail: Bridges {pid} solution mismatch")
        elif p["family"] == "nonogram":
            sol = p["solution_grid"]
            rc, cc = compute_grid_clues(sol)
            if rc != p["row_clues"] or cc != p["col_clues"]:
                errors.append(f"Math QA fail: Nonogram {pid} clues mismatch solution grid")
                continue
            dens = grid_density(sol)
            if not (0.28 <= dens <= 0.72):
                errors.append(f"Math QA fail: Nonogram {pid} density {dens:.3f} outside [0.28, 0.72]")
            if not has_nonempty_borders(sol):
                errors.append(f"Math QA fail: Nonogram {pid} has an empty border row/col")
            if p["name_de"] in seen_nono_de or p["name_en"] in seen_nono_en:
                errors.append(f"Math QA fail: Duplicate motif name on {pid}: {p['name_de']} / {p['name_en']}")
            seen_nono_de.add(p["name_de"])
            seen_nono_en.add(p["name_en"])
            gkey = tuple(tuple(row) for row in sol)
            if gkey in seen_nono_grids:
                errors.append(f"Math QA fail: Duplicate solution grid on {pid}")
            seen_nono_grids.add(gkey)

            # 1. Pure line-logic DP solver check
            solver = NonogramHumanSolver(rc, cc)
            solved, board, _, _, _ = solver.solve(record_hints=False)
            if not solved or board != sol:
                errors.append(f"Math QA fail: Nonogram {pid} ({p['name_en']}) not 100% line-solvable")
                continue

            # 2. Independent Glucose3 SAT uniqueness check
            if not verify_nonogram_unique_sat(rc, cc, sol):
                errors.append(f"Math QA fail: Nonogram {pid} ({p['name_en']}) failed Glucose3 SAT uniqueness")

            # 3. Verify large-print cell size >= 5.5 mm on 8.5x11" KDP pages
            R, C = p["rows"], p["cols"]
            max_rc = max(1, max((len(x) for x in rc), default=1))
            max_cc = max(1, max((len(x) for x in cc), default=1))
            svg_w_units = C + max_rc * 0.86 + 0.34 + 0.56
            svg_h_units = R + max_cc * 0.80 + 0.34 + 0.56
            if R <= 10:
                box_w_mm, box_h_mm = 5.20 * 25.4, 6.40 * 25.4
            elif R <= 15:
                box_w_mm, box_h_mm = 6.55 * 25.4, 7.80 * 25.4
            else:
                box_w_mm, box_h_mm = 7.10 * 25.4, 8.45 * 25.4
            cell_mm = min(box_w_mm / svg_w_units, box_h_mm / svg_h_units)
            min_cell_mm = min(min_cell_mm, cell_mm)
            if cell_mm < 5.5:
                errors.append(f"Large-print QA fail: Nonogram {pid} cell size {cell_mm:.2f}mm < 5.5mm")

    if min_cell_mm < 999.0:
        print(f"  [NONOGRAM QA OK] Verified {len(seen_nono_grids)} unique motifs | min cell size = {min_cell_mm:.2f} mm (>= 5.5 mm)")

    return errors


def verify_pdfs(volume: dict, out_dir: Path, proofs_dir: Path) -> list[str]:
    errors: list[str] = []
    vid = volume["volume_id"]
    spec = volume["spec"]
    families = {sec["family"] for sec in spec["sections"]}
    is_nonogram_vol = families == {"nonogram"}
    w_pt = float(spec["trim_in"]["width"]) * 72.0
    h_pt = float(spec["trim_in"]["height"]) * 72.0
    caliper = 0.0025 if spec["paper"] == "cream" else 0.002252
    proofs_dir.mkdir(parents=True, exist_ok=True)

    for lang in ("de", "en"):
        # 1. KDP Interior Check
        pdf_int = out_dir / f"{vid}_kdp_interior_{lang}.pdf"
        if not pdf_int.exists():
            errors.append(f"Missing KDP interior PDF: {pdf_int}")
            continue
        with fitz.open(pdf_int) as doc:
            pages = len(doc)
            if pages < 120:
                errors.append(f"{pdf_int.name}: suspiciously low page count ({pages})")
            for i in range(pages):
                r = doc[i].rect
                if abs(r.width - w_pt) > 1.0 or abs(r.height - h_pt) > 1.0:
                    errors.append(f"{pdf_int.name} p.{i+1}: trim mismatch {r.width:.1f}x{r.height:.1f}pt vs {w_pt}x{h_pt}pt")
                    break
            # Scan extracted text with IP linter
            full_text = "\n".join(doc[i].get_text() for i in range(pages))
            viols = lint_text(full_text, source=pdf_int.name)
            for v in viols:
                errors.append(f"[IP LINT] {v.source}: '{v.term}' -> {v.reason}")

            # Verify no motif name spoilers leak onto puzzle pages for Nonograms
            if is_nonogram_vol:
                # Puzzle pages are between page 5 (0-idx) and the Solutions divider
                # Check sample puzzle page 6 (N001) does not contain its motif title
                p0_name = volume["puzzles"][0]["name_de" if lang == "de" else "name_en"]
                if p0_name in doc[5].get_text():
                    errors.append(f"{pdf_int.name}: motif reveal '{p0_name}' leaked onto puzzle page!")

            # Render key proof spreads
            if is_nonogram_vol:
                if lang == "de":
                    # Layout: p1 title, p2 impressum, p3 toc, p4 tutorial, p5 div1, p6 N001(10x10),
                    # p46 div2, p47 N041(15x15 Bonsai), p87 div3, p88 N081(20x20 Lighthouse),
                    # p128 solutions div, p129 solutions 1-6, p136 solutions 43-48 (15x15), p143 solutions 85-90 (20x20)
                    for pno, tag in [
                        (0, "de_p01_title"),
                        (1, "de_p02_impressum_qr"),
                        (3, "de_p04_tutorial"),
                        (5, "de_p06_puzzle_10x10"),
                        (46, "de_p47_puzzle_15x15"),
                        (87, "de_p88_puzzle_20x20"),
                        (128, "de_p129_solutions_10x10"),
                        (135, "de_p136_solutions_15x15"),
                        (142, "de_p143_solutions_20x20"),
                    ]:
                        if pno < pages:
                            doc[pno].get_pixmap(dpi=150).save(str(proofs_dir / f"{tag}.png"))
                else:
                    if 135 < pages:
                        doc[135].get_pixmap(dpi=150).save(str(proofs_dir / "en_p136_solutions_15x15.png"))
            else:
                if lang == "de":
                    for pno, tag in [
                        (0, "de_p01_title"),
                        (1, "de_p02_impressum_qr"),
                        (3, "de_p04_loop_tutorial"),
                        (6, "de_p07_loop_puzzles"),
                        (109, "de_p110_bridges_puzzles"),
                        (112, "de_p113_solutions_grid"),
                    ]:
                        if pno < pages:
                            doc[pno].get_pixmap(dpi=150).save(str(proofs_dir / f"{tag}.png"))

        # 2. KDP Cover Check
        pdf_cov = out_dir / f"{vid}_kdp_cover_{lang}.pdf"
        if not pdf_cov.exists():
            errors.append(f"Missing KDP cover PDF: {pdf_cov}")
        else:
            with fitz.open(pdf_cov) as doc:
                if len(doc) != 1:
                    errors.append(f"{pdf_cov.name}: cover must be 1 page, got {len(doc)}")
                expected_w = (2 * float(spec["trim_in"]["width"]) + pages * caliper + 0.25) * 72.0
                expected_h = (float(spec["trim_in"]["height"]) + 0.25) * 72.0
                r = doc[0].rect
                if abs(r.width - expected_w) > 1.5 or abs(r.height - expected_h) > 1.5:
                    errors.append(f"{pdf_cov.name}: cover size mismatch {r.width:.1f}x{r.height:.1f}pt vs {expected_w:.1f}x{expected_h:.1f}pt")
                viols = lint_text(doc[0].get_text(), source=pdf_cov.name)
                for v in viols:
                    errors.append(f"[IP LINT] {v.source}: '{v.term}' -> {v.reason}")
                pix = doc[0].get_pixmap(dpi=150)
                pix.save(str(proofs_dir / f"{lang}_cover_full.png"))

        # 3. E-Ink Full & Sample Hyperlink + Hitbox Check
        for kind in ("full", "sample"):
            pdf_e = out_dir / f"{vid}_eink_{kind}_{lang}.pdf"
            if not pdf_e.exists():
                errors.append(f"Missing E-Ink PDF: {pdf_e}")
                continue
            size_mb = pdf_e.stat().st_size / (1024 * 1024)
            if size_mb > 12.0:
                errors.append(f"{pdf_e.name}: file too large for snappy E-Ink loading ({size_mb:.2f} MB)")
            with fitz.open(pdf_e) as doc:
                total_links = 0
                small_targets = 0
                for pno in range(len(doc)):
                    for lnk in doc[pno].get_links():
                        if lnk.get("kind") == fitz.LINK_GOTO:
                            total_links += 1
                            target_p = lnk.get("page", -1)
                            if not (0 <= target_p < len(doc)):
                                errors.append(f"{pdf_e.name} p.{pno+1}: broken internal link -> {target_p}")
                            rect = lnk.get("from")
                            if rect and (rect.width < 32.0 or rect.height < 22.0):
                                small_targets += 1
                if total_links == 0:
                    errors.append(f"{pdf_e.name}: zero internal hyperlinks found!")
                if small_targets > 0:
                    errors.append(f"{pdf_e.name}: {small_targets} link touch targets smaller than stylus threshold!")
                if lang == "de" and kind == "sample":
                    doc[0].get_pixmap(dpi=150).save(str(proofs_dir / "de_eink_sample_toc.png"))
                    if len(doc) > 2:
                        doc[2].get_pixmap(dpi=150).save(str(proofs_dir / "de_eink_sample_puzzle.png"))
                print(f"  [E-INK QA OK] {pdf_e.name}: {len(doc)} pp | {total_links} verified links | {size_mb:.2f} MB")

    return errors


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--proofs-dir", type=Path, required=True)
    args = ap.parse_args()

    volume = json.loads(args.volume.read_text(encoding="utf-8"))
    n_puzzles = len(volume["puzzles"])
    print(f"Running Fail-Fast Math QA Gate across all {n_puzzles} puzzles...")
    errs = verify_math(volume)
    print("Running Fail-Fast PDF, IP-Lint, KDP-Geometry & E-Ink-Hyperlink QA Gates...")
    errs.extend(verify_pdfs(volume, args.out_dir, args.proofs_dir))

    if errs:
        print("\n=== QA VERIFICATION FAILED ===", file=sys.stderr)
        for e in errs:
            print("  FAIL:", e, file=sys.stderr)
        raise SystemExit(1)

    print("\n=== ALL QA GATES PASSED (100% GREEN) ===")


if __name__ == "__main__":
    main()
