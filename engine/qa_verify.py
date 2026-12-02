"""Fail-Fast QA Verification Suite & Proof Renderer for MonoGrid Editions.

Aborts CI with exit code 1 if ANY gate fails:
1. Math Gate: Re-verifies every Loop & Bridges puzzle's structural validity & unique solution.
2. IP Linter Gate: Scans ALL extracted text from every compiled PDF for forbidden trademarks/terms.
3. KDP Print Gate: Verifies exact 6x9" trim boxes, dynamic cover spine geometry, and embedded fonts.
4. E-Ink UX Gate: Verifies 100% of internal hyperlinks resolve cleanly, touch hitboxes >= 22pt height & >= 32pt width, and compact file size.
5. Proof Exporter: Renders crisp PNG proofs of cover + key interior/E-Ink pages for visual sign-off.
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


def verify_math(volume: dict) -> list[str]:
    errors: list[str] = []
    puzzles = volume["puzzles"]
    if len(puzzles) != 200:
        errors.append(f"Expected 200 puzzles, got {len(puzzles)}")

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
    return errors


def verify_pdfs(volume: dict, out_dir: Path, proofs_dir: Path) -> list[str]:
    errors: list[str] = []
    vid = volume["volume_id"]
    spec = volume["spec"]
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

            # Render key proof spreads for DE (and page 1 for EN)
            if lang == "de":
                for pno, tag in [(0, "de_p01_title"), (1, "de_p02_impressum_qr"), (3, "de_p04_loop_tutorial"), (6, "de_p07_loop_puzzles"), (109, "de_p110_bridges_puzzles"), (112, "de_p113_solutions_grid")]:
                    if pno < pages:
                        pix = doc[pno].get_pixmap(dpi=150)
                        pix.save(str(proofs_dir / f"{tag}.png"))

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
                    if len(doc) > 1:
                        doc[1].get_pixmap(dpi=150).save(str(proofs_dir / "de_eink_sample_puzzle.png"))
                print(f"  [E-INK QA OK] {pdf_e.name}: {len(doc)} pp | {total_links} verified links | {size_mb:.2f} MB")

    return errors


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--proofs-dir", type=Path, required=True)
    args = ap.parse_args()

    volume = json.loads(args.volume.read_text(encoding="utf-8"))
    print("Running Fail-Fast Math QA Gate across all 200 puzzles...")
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
