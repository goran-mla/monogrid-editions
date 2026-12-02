"""Generates a complete, deterministic, QA-verified volume JSON from a YAML spec.

Supports Loop, Bridges, and Nonogram puzzle families, extracts clean worked tutorial
specimens per family present in the volume, and runs the IP/trademark linter over all
metadata and motif names before writing output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import tomllib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

from engine.bridges_engine import generate_bridges_puzzle
from engine.deduction_engines import (
    generate_skyscrapers_puzzle,
    generate_star_battle_puzzle,
    generate_tents_puzzle,
)
from engine.ip_linter import lint_mapping
from engine.loop_engine import generate_loop_puzzle
from engine.nonogram_engine import build_verified_nonogram
from engine.nonogram_motifs import get_motifs_for_tier, get_tutorial_motif


_ID_PREFIX = {
    "loop": "L",
    "bridges": "B",
    "nonogram": "N",
    "skyscrapers": "SK",
    "star_battle": "SB",
    "tents": "TT",
}


def _gen_one(task: tuple[str, int, int, int, int, int, int, str, int, int, int]) -> dict:
    family, rows, cols, tier, seed, min_s, max_s, section_id, number, idx_in_sec, stars = task
    pid = f"{_ID_PREFIX.get(family, family[0].upper())}{number:03d}"
    if family == "loop":
        p = generate_loop_puzzle(rows, cols, tier, seed, min_score=min_s, max_score=max_s)
    elif family == "bridges":
        p = generate_bridges_puzzle(rows, cols, tier, seed, min_score=min_s, max_score=max_s)
    elif family == "nonogram":
        motifs = get_motifs_for_tier(tier)
        m = motifs[idx_in_sec]
        if m.rows != rows or m.cols != cols:
            raise ValueError(f"Motif {m.motif_id} size {m.rows}x{m.cols} != section {rows}x{cols}")
        p = build_verified_nonogram(
            m.grid,
            motif_id=m.motif_id,
            name_de=m.name_de,
            name_en=m.name_en,
            category=m.category,
            tier=tier,
            seed=seed,
            max_flips=8,
        )
    elif family == "skyscrapers":
        p = generate_skyscrapers_puzzle(rows, tier, seed, min_score=min_s, max_score=max_s)
    elif family == "star_battle":
        p = generate_star_battle_puzzle(rows, stars, tier, seed, min_score=min_s, max_score=max_s)
    elif family == "tents":
        p = generate_tents_puzzle(rows, cols, tier, seed, min_score=min_s, max_score=max_s)
    else:
        raise ValueError(f"Unknown puzzle family: {family}")
    return p.to_dict(puzzle_id=pid, number=number, section_id=section_id)


def build_volume(spec_path: Path, publisher_path: Path, out_path: Path, workers: int = 4) -> dict:
    t0 = time.time()
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    pub = tomllib.loads(publisher_path.read_text(encoding="utf-8"))

    # Fail-fast IP/trademark lint on spec & publisher config
    violations = lint_mapping(spec, path=str(spec_path)) + lint_mapping(pub, path=str(publisher_path))
    if violations:
        for v in violations:
            print(f"[IP LINTER FAIL] {v.source}: '{v.term}' -> {v.reason} (..{v.snippet}..)", file=sys.stderr)
        raise SystemExit(1)

    base_seed = int(spec["seed"])
    tasks: list[tuple[str, int, int, int, int, int, int, str, int, int, int]] = []
    num = 1
    for sec_idx, sec in enumerate(spec["sections"]):
        for i in range(int(sec["count"])):
            p_seed = base_seed + sec_idx * 10000 + i * 37 + 13
            tasks.append((
                sec["family"],
                int(sec["rows"]),
                int(sec["cols"]),
                int(sec["tier"]),
                p_seed,
                int(sec.get("min_score", 8)),
                int(sec.get("max_score", 300)),
                sec["id"],
                num,
                i,
                int(sec.get("stars", 1)),
            ))
            num += 1

    print(f"Generating {len(tasks)} solver-verified puzzles across {len(spec['sections'])} sections (workers={workers})...")
    with ProcessPoolExecutor(max_workers=workers) as ex:
        puzzles = list(ex.map(_gen_one, tasks))

    # Lint puzzle metadata (e.g. Nonogram motif names)
    p_viols = lint_mapping(
        [{"id": p["id"], "de": p.get("name_de", ""), "en": p.get("name_en", "")} for p in puzzles],
        path="puzzles",
    )
    if p_viols:
        for v in p_viols:
            print(f"[IP LINTER FAIL] {v.source}: '{v.term}' -> {v.reason}", file=sys.stderr)
        raise SystemExit(1)

    # Generate concise worked tutorial specimens for each family present in this volume
    families = {sec["family"] for sec in spec["sections"]}
    tutorials: dict[str, dict] = {}
    if "loop" in families:
        tut_loop = generate_loop_puzzle(5, 5, tier=1, seed=base_seed + 999001, min_score=6, max_score=60)
        tutorials["loop"] = tut_loop.to_dict("TUT_L", 0, "tutorial_loop")
    if "bridges" in families:
        tut_bridges = generate_bridges_puzzle(6, 6, tier=1, seed=base_seed + 999002, min_score=6, max_score=60)
        tutorials["bridges"] = tut_bridges.to_dict("TUT_B", 0, "tutorial_bridges")
    if "nonogram" in families:
        tm = get_tutorial_motif()
        tut_nono = build_verified_nonogram(
            tm.grid,
            motif_id=tm.motif_id,
            name_de=tm.name_de,
            name_en=tm.name_en,
            category=tm.category,
            tier=1,
            seed=base_seed + 999003,
            max_flips=4,
        )
        tutorials["nonogram"] = tut_nono.to_dict("TUT_N", 0, "tutorial_nonogram")
    if "skyscrapers" in families:
        tut_sky = generate_skyscrapers_puzzle(4, tier=1, seed=base_seed + 999004, min_score=8, max_score=100)
        tutorials["skyscrapers"] = tut_sky.to_dict("TUT_SK", 0, "tutorial_skyscrapers")
    if "star_battle" in families:
        tut_sb = generate_star_battle_puzzle(6, stars=1, tier=1, seed=base_seed + 999005, min_score=8, max_score=120)
        tutorials["star_battle"] = tut_sb.to_dict("TUT_SB", 0, "tutorial_star_battle")
    if "tents" in families:
        tut_tt = generate_tents_puzzle(6, 6, tier=1, seed=base_seed + 999006, min_score=8, max_score=120)
        tutorials["tents"] = tut_tt.to_dict("TUT_TT", 0, "tutorial_tents")

    canonical_bytes = json.dumps(puzzles, sort_keys=True).encode("utf-8")
    edition_hash = hashlib.sha256(canonical_bytes).hexdigest()[:10].upper()

    volume_data = {
        "volume_id": spec["volume_id"],
        "edition_hash": edition_hash,
        "seed": base_seed,
        "spec": spec,
        "publisher": pub,
        "tutorials": tutorials,
        "puzzles": puzzles,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(volume_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Done! Wrote {len(puzzles)} verified puzzles to {out_path} in {time.time() - t0:.1f}s (hash={edition_hash}).")
    return volume_data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--publisher", type=Path, default=Path("config/publisher.toml"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    build_volume(args.spec, args.publisher, args.out, workers=args.workers)


if __name__ == "__main__":
    main()
