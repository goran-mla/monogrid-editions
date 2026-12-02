"""Generates a complete, deterministic, QA-verified volume JSON from a YAML spec.

Also extracts one clean worked tutorial puzzle per puzzle family (small 5x5 Loop
and 6x6 Bridges with explicit step-by-step intermediate board states) and runs the
IP/trademark linter over all metadata before writing output.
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
from engine.ip_linter import lint_mapping
from engine.loop_engine import generate_loop_puzzle


def _gen_one(task: tuple[str, int, int, int, int, int, int, str, int]) -> dict:
    family, rows, cols, tier, seed, min_s, max_s, section_id, number = task
    pid = f"{family[0].upper()}{number:03d}"
    if family == "loop":
        p = generate_loop_puzzle(rows, cols, tier, seed, min_score=min_s, max_score=max_s)
    elif family == "bridges":
        p = generate_bridges_puzzle(rows, cols, tier, seed, min_score=min_s, max_score=max_s)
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
    tasks: list[tuple[str, int, int, int, int, int, int, str, int]] = []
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
            ))
            num += 1

    print(f"Generating {len(tasks)} solver-verified puzzles across {len(spec['sections'])} sections (workers={workers})...")
    with ProcessPoolExecutor(max_workers=workers) as ex:
        puzzles = list(ex.map(_gen_one, tasks))

    # Generate concise 5x5 Loop & 6x6 Bridges worked tutorial specimens
    tut_loop = generate_loop_puzzle(5, 5, tier=1, seed=base_seed + 999001, min_score=6, max_score=60)
    tut_bridges = generate_bridges_puzzle(6, 6, tier=1, seed=base_seed + 999002, min_score=6, max_score=60)

    canonical_bytes = json.dumps(puzzles, sort_keys=True).encode("utf-8")
    edition_hash = hashlib.sha256(canonical_bytes).hexdigest()[:10].upper()

    volume_data = {
        "volume_id": spec["volume_id"],
        "edition_hash": edition_hash,
        "seed": base_seed,
        "spec": spec,
        "publisher": pub,
        "tutorials": {
            "loop": tut_loop.to_dict("TUT_L", 0, "tutorial_loop"),
            "bridges": tut_bridges.to_dict("TUT_B", 0, "tutorial_bridges"),
        },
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
