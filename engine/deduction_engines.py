"""Pure-Deduction Logic Puzzle Engines for MonoGrid Editions Vol. III.

Implements three classic trademark-free logic puzzle families:
1. Skyscrapers (Hochhäuser / Skyscrapers) — Latin square + visibility clues
2. Star Battle (Sternenschlacht / Star Battle) — 1-star & 2-star irregular regions
3. Tents & Trees (Zeltlager / Tents & Trees) — 1-to-1 tree-tent bijection + counts

Every puzzle produced is doubly guaranteed:
- 100% solvable by transparent, human-understandable deductive rules (ZERO guessing!).
- Independently verified for exact uniqueness (`solutions == 1`), using Glucose3 SAT
  for Star Battle and Tents & Trees, and independent exact permutation search for Skyscrapers.
- Emits step-by-step DE/EN logical hint traces for worked tutorials and QR companion.
"""

from __future__ import annotations

import itertools
import random
from collections import deque
from dataclasses import dataclass
from typing import Optional

from pysat.card import CardEnc, EncType
from pysat.solvers import Glucose3


# =============================================================================
# SHARED HELPERS
# =============================================================================

DIRS4 = ((-1, 0), (1, 0), (0, -1), (0, 1))
DIRS8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def _coord_de(r: int, c: int) -> str:
    return f"Z{r + 1}/S{c + 1}"


def _coord_en(r: int, c: int) -> str:
    return f"R{r + 1}C{c + 1}"


# =============================================================================
# ENGINE 1: SKYSCRAPERS (HOCHHÄUSER)
# =============================================================================

def _visibility(seq: tuple[int, ...] | list[int]) -> int:
    vis = 0
    best = 0
    for h in seq:
        if h > best:
            best = h
            vis += 1
    return vis


_SKY_PERMS_CACHE: dict[int, list[tuple[tuple[int, ...], int, int]]] = {}
_SKY_PERMS_BY_CLUE: dict[int, dict[tuple[Optional[int], Optional[int]], list[tuple[tuple[int, ...], tuple[int, ...]]]]] = {}


def _get_sky_perms(n: int) -> list[tuple[tuple[int, ...], int, int]]:
    if n not in _SKY_PERMS_CACHE:
        entries: list[tuple[tuple[int, ...], int, int]] = []
        for p in itertools.permutations(range(1, n + 1)):
            entries.append((p, _visibility(p), _visibility(p[::-1])))
        _SKY_PERMS_CACHE[n] = entries
    return _SKY_PERMS_CACHE[n]


def _get_sky_perms_for_clues(
    n: int,
    lc: Optional[int],
    rc: Optional[int],
) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    by_n = _SKY_PERMS_BY_CLUE.setdefault(n, {})
    key = (lc, rc)
    if key not in by_n:
        by_n[key] = [
            (p, tuple(1 << v for v in p))
            for p, lv, rv in _get_sky_perms(n)
            if (lc is None or lv == lc) and (rc is None or rv == rc)
        ]
    return by_n[key]


@dataclass
class SkyscrapersPuzzle:
    n: int
    tier: int
    clues: dict[str, list[Optional[int]]]
    solution_grid: list[list[int]]
    difficulty_score: int
    hints: list[dict]

    def to_dict(self, puzzle_id: str, number: int, section_id: str) -> dict:
        return {
            "id": puzzle_id,
            "number": number,
            "section_id": section_id,
            "family": "skyscrapers",
            "rows": self.n,
            "cols": self.n,
            "tier": self.tier,
            "clues": self.clues,
            "solution_grid": self.solution_grid,
            "difficulty_score": self.difficulty_score,
            "hints": self.hints,
        }


class SkyscrapersHumanSolver:
    """Deterministic zero-guessing human-rule solver for Skyscrapers.

    Rules used (strictly single-cell / single-line, zero trial-and-error):
    1. Edge clue `1` -> adjacent tower is `N`.
    2. Edge clue `N` -> full ascending sequence `1..N`.
    3. Latin-square Naked Single (only one height fits a cell).
    4. Latin-square Hidden Single (only one cell in a row/col can hold height `v`).
    5. Exact row/column visibility domain intersection (GAC on AllDiff + Visibility).
    """

    def __init__(self, n: int, clues: dict[str, list[Optional[int]]]) -> None:
        self.n = n
        self.clues = clues
        self.full_mask = (1 << (n + 1)) - 2  # bits 1..n
        self.cand = [[self.full_mask] * n for _ in range(n)]
        self.val = [[0] * n for _ in range(n)]
        self.row_perms = [
            _get_sky_perms_for_clues(n, clues["left"][r], clues["right"][r]) for r in range(n)
        ]
        self.col_perms = [
            _get_sky_perms_for_clues(n, clues["top"][c], clues["bottom"][c]) for c in range(n)
        ]

    def _fix(self, r: int, c: int, v: int) -> bool:
        bit = 1 << v
        if not (self.cand[r][c] & bit):
            return False
        if self.val[r][c] == v:
            return True
        if self.val[r][c] != 0:
            return False
        self.val[r][c] = v
        self.cand[r][c] = bit
        for k in range(self.n):
            if k != c:
                self.cand[r][k] &= ~bit
                if self.cand[r][k] == 0:
                    return False
            if k != r:
                self.cand[k][c] &= ~bit
                if self.cand[k][c] == 0:
                    return False
        return True

    def solve(self, record_hints: bool = True) -> tuple[bool, list[list[int]], int, list[dict]]:
        n = self.n
        top = self.clues["top"]
        bot = self.clues["bottom"]
        left = self.clues["left"]
        right = self.clues["right"]

        score = 0
        hints: list[dict] = []

        def add_hint(rule: str, de: str, en: str, cells_set: list[list[int]]) -> None:
            if record_hints and len(hints) < 18:
                hints.append({"rule": rule, "de": de, "en": en, "cells_set": cells_set})

        # Phase 0: Immediate edge giveaways (1 and N) — clearest first steps for humans!
        for r in range(n):
            if left[r] == 1 and self.val[r][0] == 0:
                if not self._fix(r, 0, n):
                    return False, self.val, 0, []
                score += 1
                add_hint(
                    "vis_1",
                    f"Links von Zeile {r+1} steht die Sichtzahl 1: Das erste Feld ({_coord_de(r,0)}) muss der höchste Turm ({n}) sein.",
                    f"Left of row {r+1} is visibility clue 1: the nearest cell ({_coord_en(r,0)}) must be the tallest tower ({n}).",
                    [[r, 0, n]],
                )
            if right[r] == 1 and self.val[r][n - 1] == 0:
                if not self._fix(r, n - 1, n):
                    return False, self.val, 0, []
                score += 1
                add_hint(
                    "vis_1",
                    f"Rechts von Zeile {r+1} steht die Sichtzahl 1: Das äußerste Feld ({_coord_de(r,n-1)}) muss {n} sein.",
                    f"Right of row {r+1} is visibility clue 1: the edge cell ({_coord_en(r,n-1)}) must be {n}.",
                    [[r, n - 1, n]],
                )
            if left[r] == n:
                changed = []
                for c in range(n):
                    if self.val[r][c] == 0:
                        if not self._fix(r, c, c + 1):
                            return False, self.val, 0, []
                        changed.append([r, c, c + 1])
                if changed:
                    score += 1
                    add_hint(
                        "vis_n",
                        f"Links von Zeile {r+1} steht {n}: Alle Türme steigen von links nach rechts auf (1 bis {n}).",
                        f"Left of row {r+1} is clue {n}: every tower must ascend from left to right (1 to {n}).",
                        changed,
                    )
            if right[r] == n:
                changed = []
                for c in range(n):
                    v = n - c
                    if self.val[r][c] == 0:
                        if not self._fix(r, c, v):
                            return False, self.val, 0, []
                        changed.append([r, c, v])
                if changed:
                    score += 1
                    add_hint(
                        "vis_n",
                        f"Rechts von Zeile {r+1} steht {n}: Alle Türme steigen von rechts nach links auf ({n} bis 1).",
                        f"Right of row {r+1} is clue {n}: every tower must ascend from right to left ({n} down to 1).",
                        changed,
                    )

        for c in range(n):
            if top[c] == 1 and self.val[0][c] == 0:
                if not self._fix(0, c, n):
                    return False, self.val, 0, []
                score += 1
                add_hint(
                    "vis_1",
                    f"Über Spalte {c+1} steht die Sichtzahl 1: Das oberste Feld ({_coord_de(0,c)}) muss der höchste Turm ({n}) sein.",
                    f"Above column {c+1} is visibility clue 1: the top cell ({_coord_en(0,c)}) must be the tallest tower ({n}).",
                    [[0, c, n]],
                )
            if bot[c] == 1 and self.val[n - 1][c] == 0:
                if not self._fix(n - 1, c, n):
                    return False, self.val, 0, []
                score += 1
                add_hint(
                    "vis_1",
                    f"Unter Spalte {c+1} steht die Sichtzahl 1: Das unterste Feld ({_coord_de(n-1,c)}) muss {n} sein.",
                    f"Below column {c+1} is visibility clue 1: the bottom cell ({_coord_en(n-1,c)}) must be {n}.",
                    [[n - 1, c, n]],
                )
            if top[c] == n:
                changed = []
                for r in range(n):
                    if self.val[r][c] == 0:
                        if not self._fix(r, c, r + 1):
                            return False, self.val, 0, []
                        changed.append([r, c, r + 1])
                if changed:
                    score += 1
                    add_hint(
                        "vis_n",
                        f"Über Spalte {c+1} steht {n}: Die Spalte steigt von oben nach unten von 1 bis {n} auf.",
                        f"Above column {c+1} is clue {n}: the column ascends top-to-bottom from 1 to {n}.",
                        changed,
                    )
            if bot[c] == n:
                changed = []
                for r in range(n):
                    v = n - r
                    if self.val[r][c] == 0:
                        if not self._fix(r, c, v):
                            return False, self.val, 0, []
                        changed.append([r, c, v])
                if changed:
                    score += 1
                    add_hint(
                        "vis_n",
                        f"Unter Spalte {c+1} steht {n}: Die Spalte steigt von unten nach oben von 1 bis {n} auf.",
                        f"Below column {c+1} is clue {n}: the column ascends bottom-to-top from 1 to {n}.",
                        changed,
                    )

        # Iterative deterministic deduction loop
        while True:
            progressed = False

            # 1. Naked Singles
            for r in range(n):
                for c in range(n):
                    if self.val[r][c] == 0:
                        m = self.cand[r][c]
                        if m == 0:
                            return False, self.val, 0, []
                        if (m & (m - 1)) == 0:
                            v = m.bit_length() - 1
                            if not self._fix(r, c, v):
                                return False, self.val, 0, []
                            score += 1
                            add_hint(
                                "naked_single",
                                f"In Feld {_coord_de(r,c)} bleibt nur noch Höhe {v} als einziger gültiger Kandidat.",
                                f"Cell {_coord_en(r,c)} has only one remaining candidate: height {v}.",
                                [[r, c, v]],
                            )
                            progressed = True
            if progressed:
                continue

            # 2. Hidden Singles in rows & columns
            for r in range(n):
                for v in range(1, n + 1):
                    bit = 1 << v
                    if any(self.val[r][c] == v for c in range(n)):
                        continue
                    spots = [c for c in range(n) if self.cand[r][c] & bit]
                    if not spots:
                        return False, self.val, 0, []
                    if len(spots) == 1:
                        c = spots[0]
                        if not self._fix(r, c, v):
                            return False, self.val, 0, []
                        score += 2
                        add_hint(
                            "hidden_single",
                            f"In Zeile {r+1} kann Höhe {v} nur noch in Feld {_coord_de(r,c)} stehen.",
                            f"In row {r+1}, height {v} can only be placed in cell {_coord_en(r,c)}.",
                            [[r, c, v]],
                        )
                        progressed = True
            for c in range(n):
                for v in range(1, n + 1):
                    bit = 1 << v
                    if any(self.val[r][c] == v for r in range(n)):
                        continue
                    spots = [r for r in range(n) if self.cand[r][c] & bit]
                    if not spots:
                        return False, self.val, 0, []
                    if len(spots) == 1:
                        r = spots[0]
                        if not self._fix(r, c, v):
                            return False, self.val, 0, []
                        score += 2
                        add_hint(
                            "hidden_single",
                            f"In Spalte {c+1} kann Höhe {v} nur noch in Feld {_coord_de(r,c)} stehen.",
                            f"In column {c+1}, height {v} can only be placed in cell {_coord_en(r,c)}.",
                            [[r, c, v]],
                        )
                        progressed = True
            if progressed:
                continue

            # 3. Exact Row Visibility Domain Intersection
            for r in range(n):
                if all(self.val[r][c] != 0 for c in range(n)):
                    continue
                lc, rc = left[r], right[r]
                masks = self.cand[r]
                union = [0] * n
                valid_cnt = 0
                for _, pbits in self.row_perms[r]:
                    ok = True
                    for k in range(n):
                        if not (masks[k] & pbits[k]):
                            ok = False
                            break
                    if ok:
                        valid_cnt += 1
                        for k in range(n):
                            union[k] |= pbits[k]
                if valid_cnt == 0:
                    return False, self.val, 0, []
                changed_fixed: list[list[int]] = []
                pruned = False
                for c in range(n):
                    new_m = self.cand[r][c] & union[c]
                    if new_m == 0:
                        return False, self.val, 0, []
                    if new_m != self.cand[r][c]:
                        self.cand[r][c] = new_m
                        pruned = True
                        if self.val[r][c] == 0 and (new_m & (new_m - 1)) == 0:
                            v = new_m.bit_length() - 1
                            if not self._fix(r, c, v):
                                return False, self.val, 0, []
                            changed_fixed.append([r, c, v])
                if pruned:
                    score += 4 if changed_fixed else 3
                    clue_desc_de = " / ".join(
                        x for x in [f"links {lc}" if lc else "", f"rechts {rc}" if rc else ""] if x
                    ) or "lateinisches Quadrat"
                    clue_desc_en = " / ".join(
                        x for x in [f"left {lc}" if lc else "", f"right {rc}" if rc else ""] if x
                    ) or "Latin square"
                    if changed_fixed:
                        pos_de = ", ".join(f"{_coord_de(rr, cc)}={vv}" for rr, cc, vv in changed_fixed)
                        pos_en = ", ".join(f"{_coord_en(rr, cc)}={vv}" for rr, cc, vv in changed_fixed)
                        add_hint(
                            "row_visibility",
                            f"Sichtlogik in Zeile {r+1} ({clue_desc_de}) erzwingt direkt: {pos_de}.",
                            f"Visibility logic in row {r+1} ({clue_desc_en}) forces: {pos_en}.",
                            changed_fixed,
                        )
                    else:
                        add_hint(
                            "row_visibility",
                            f"Sichtlogik in Zeile {r+1} ({clue_desc_de}) schließt unmögliche Höhen aus.",
                            f"Visibility logic in row {r+1} ({clue_desc_en}) eliminates impossible heights.",
                            [],
                        )
                    progressed = True

            # 4. Exact Column Visibility Domain Intersection
            for c in range(n):
                if all(self.val[r][c] != 0 for r in range(n)):
                    continue
                tc, bc = top[c], bot[c]
                masks = [self.cand[r][c] for r in range(n)]
                union = [0] * n
                valid_cnt = 0
                for _, pbits in self.col_perms[c]:
                    ok = True
                    for k in range(n):
                        if not (masks[k] & pbits[k]):
                            ok = False
                            break
                    if ok:
                        valid_cnt += 1
                        for k in range(n):
                            union[k] |= pbits[k]
                if valid_cnt == 0:
                    return False, self.val, 0, []
                changed_fixed = []
                pruned = False
                for r in range(n):
                    new_m = self.cand[r][c] & union[r]
                    if new_m == 0:
                        return False, self.val, 0, []
                    if new_m != self.cand[r][c]:
                        self.cand[r][c] = new_m
                        pruned = True
                        if self.val[r][c] == 0 and (new_m & (new_m - 1)) == 0:
                            v = new_m.bit_length() - 1
                            if not self._fix(r, c, v):
                                return False, self.val, 0, []
                            changed_fixed.append([r, c, v])
                if pruned:
                    score += 4 if changed_fixed else 3
                    clue_desc_de = " / ".join(
                        x for x in [f"oben {tc}" if tc else "", f"unten {bc}" if bc else ""] if x
                    ) or "lateinisches Quadrat"
                    clue_desc_en = " / ".join(
                        x for x in [f"top {tc}" if tc else "", f"bottom {bc}" if bc else ""] if x
                    ) or "Latin square"
                    if changed_fixed:
                        pos_de = ", ".join(f"{_coord_de(rr, cc)}={vv}" for rr, cc, vv in changed_fixed)
                        pos_en = ", ".join(f"{_coord_en(rr, cc)}={vv}" for rr, cc, vv in changed_fixed)
                        add_hint(
                            "col_visibility",
                            f"Sichtlogik in Spalte {c+1} ({clue_desc_de}) erzwingt direkt: {pos_de}.",
                            f"Visibility logic in column {c+1} ({clue_desc_en}) forces: {pos_en}.",
                            changed_fixed,
                        )
                    else:
                        add_hint(
                            "col_visibility",
                            f"Sichtlogik in Spalte {c+1} ({clue_desc_de}) schließt unmögliche Höhen aus.",
                            f"Visibility logic in column {c+1} ({clue_desc_en}) eliminates impossible heights.",
                            [],
                        )
                    progressed = True

            if not progressed:
                break

        # Final verification of complete Latin square + all visibility clues
        if any(self.val[r][c] == 0 for r in range(n) for c in range(n)):
            return False, self.val, score, hints
        if not _verify_skyscrapers_solution(self.val, self.clues):
            return False, self.val, score, hints
        return True, self.val, score, hints


def _verify_skyscrapers_solution(grid: list[list[int]], clues: dict[str, list[Optional[int]]]) -> bool:
    n = len(grid)
    target = set(range(1, n + 1))
    for r in range(n):
        if set(grid[r]) != target:
            return False
        if clues["left"][r] is not None and _visibility(grid[r]) != clues["left"][r]:
            return False
        if clues["right"][r] is not None and _visibility(grid[r][::-1]) != clues["right"][r]:
            return False
    for c in range(n):
        col = [grid[r][c] for r in range(n)]
        if set(col) != target:
            return False
        if clues["top"][c] is not None and _visibility(col) != clues["top"][c]:
            return False
        if clues["bottom"][c] is not None and _visibility(col[::-1]) != clues["bottom"][c]:
            return False
    return True


def verify_skyscrapers_unique(
    n: int,
    clues: dict[str, list[Optional[int]]],
    expected_sol: list[list[int]],
) -> bool:
    """Independent exact Glucose3 SAT uniqueness verifier for Skyscrapers (`solutions == 1`)."""
    if not _verify_skyscrapers_solution(expected_sol, clues):
        return False

    var = lambda r, c, v: (r * n + c) * n + v  # 1 .. n^3
    top_id = n * n * n
    clauses: list[list[int]] = []

    # 1. Latin square constraints (cell exact-1, row exact-1, col exact-1)
    for r in range(n):
        for c in range(n):
            vs = [var(r, c, v) for v in range(1, n + 1)]
            clauses.append(vs)
            for i in range(n):
                for j in range(i + 1, n):
                    clauses.append([-vs[i], -vs[j]])

    for r in range(n):
        for v in range(1, n + 1):
            vs = [var(r, c, v) for c in range(n)]
            clauses.append(vs)
            for i in range(n):
                for j in range(i + 1, n):
                    clauses.append([-vs[i], -vs[j]])

    for c in range(n):
        for v in range(1, n + 1):
            vs = [var(r, c, v) for r in range(n)]
            clauses.append(vs)
            for i in range(n):
                for j in range(i + 1, n):
                    clauses.append([-vs[i], -vs[j]])

    # 2. Row visibility constraints (for every row with at least one clue)
    left = clues["left"]
    right = clues["right"]
    for r in range(n):
        if left[r] is None and right[r] is None:
            continue
        valid_perms = _get_sky_perms_for_clues(n, left[r], right[r])
        if not valid_perms:
            return False
        pvars: list[int] = []
        for perm, _ in valid_perms:
            top_id += 1
            pv = top_id
            pvars.append(pv)
            for c in range(n):
                clauses.append([-pv, var(r, c, perm[c])])
        clauses.append(pvars)

    # 3. Column visibility constraints (for every column with at least one clue)
    top = clues["top"]
    bot = clues["bottom"]
    for c in range(n):
        if top[c] is None and bot[c] is None:
            continue
        valid_perms = _get_sky_perms_for_clues(n, top[c], bot[c])
        if not valid_perms:
            return False
        pvars = []
        for perm, _ in valid_perms:
            top_id += 1
            pv = top_id
            pvars.append(pv)
            for r in range(n):
                clauses.append([-pv, var(r, c, perm[r])])
        clauses.append(pvars)

    # 4. Block expected_sol and prove UNSAT (no second solution exists!)
    block = [-var(r, c, expected_sol[r][c]) for r in range(n) for c in range(n)]
    clauses.append(block)

    with Glucose3(bootstrap_with=clauses) as solver:
        return not solver.solve()


def _random_latin_square(n: int, rng: random.Random) -> list[list[int]]:
    grid = [[0] * n for _ in range(n)]
    row_used = [0] * n
    col_used = [0] * n

    def backtrack(idx: int) -> bool:
        if idx == n * n:
            return True
        r, c = divmod(idx, n)
        vals = list(range(1, n + 1))
        rng.shuffle(vals)
        for v in vals:
            bit = 1 << v
            if not (row_used[r] & bit) and not (col_used[c] & bit):
                grid[r][c] = v
                row_used[r] |= bit
                col_used[c] |= bit
                if backtrack(idx + 1):
                    return True
                grid[r][c] = 0
                row_used[r] &= ~bit
                col_used[c] &= ~bit
        return False

    backtrack(0)
    return grid


def generate_skyscrapers_puzzle(
    n: int,
    tier: int,
    seed: int,
    min_score: int = 12,
    max_score: int = 300,
) -> SkyscrapersPuzzle:
    rng = random.Random(seed)
    best_fallback: Optional[SkyscrapersPuzzle] = None

    for _attempt in range(80):
        sol = _random_latin_square(n, rng)
        clues: dict[str, list[Optional[int]]] = {
            "top": [_visibility([sol[r][c] for r in range(n)]) for c in range(n)],
            "bottom": [_visibility([sol[r][c] for r in range(n - 1, -1, -1)]) for c in range(n)],
            "left": [_visibility(sol[r]) for r in range(n)],
            "right": [_visibility(sol[r][::-1]) for r in range(n)],
        }

        # Order clue removal: for higher tiers, try removing trivial `1` and `n` giveaways first!
        slots = [(side, i) for side in ("top", "bottom", "left", "right") for i in range(n)]
        rng.shuffle(slots)
        if tier >= 3:
            slots.sort(key=lambda s: 0 if clues[s[0]][s[1]] in (1, n) else 1)
        elif tier == 2:
            slots.sort(key=lambda s: 0 if clues[s[0]][s[1]] == n else 1)

        for side, idx in slots:
            saved = clues[side][idx]
            clues[side][idx] = None
            solver = SkyscrapersHumanSolver(n, clues)
            solved, board, _, _ = solver.solve(record_hints=False)
            if not solved or board != sol:
                clues[side][idx] = saved

        # Final deterministic human solve + independent exact uniqueness check
        solver = SkyscrapersHumanSolver(n, clues)
        solved, board, score, hints = solver.solve(record_hints=True)
        if not solved or board != sol:
            continue
        if not verify_skyscrapers_unique(n, clues, sol):
            continue

        # Count clues kept — prefer clean, uncluttered clue sets
        clue_count = sum(1 for side in clues.values() for v in side if v is not None)
        puz = SkyscrapersPuzzle(
            n=n,
            tier=tier,
            clues=clues,
            solution_grid=sol,
            difficulty_score=score,
            hints=hints,
        )
        if best_fallback is None or score > best_fallback.difficulty_score:
            best_fallback = puz
        max_clues_ok = (3 * n + 2) if n >= 5 else (4 * n)
        if min_score <= score <= max_score and clue_count <= max_clues_ok:
            return puz

    if best_fallback is not None:
        return best_fallback
    raise RuntimeError(f"Failed to generate Skyscrapers {n}x{n} for seed={seed}")


# =============================================================================
# ENGINE 2: STAR BATTLE (STERNENSCHLACHT)
# =============================================================================

SB_UNK = -1
SB_EMPTY = 0
SB_STAR = 1


@dataclass
class StarBattlePuzzle:
    n: int
    stars: int
    tier: int
    regions: list[list[int]]
    solution_grid: list[list[int]]
    difficulty_score: int
    hints: list[dict]

    def to_dict(self, puzzle_id: str, number: int, section_id: str) -> dict:
        return {
            "id": puzzle_id,
            "number": number,
            "section_id": section_id,
            "family": "star_battle",
            "rows": self.n,
            "cols": self.n,
            "stars": self.stars,
            "tier": self.tier,
            "regions": self.regions,
            "solution_grid": self.solution_grid,
            "difficulty_score": self.difficulty_score,
            "hints": self.hints,
        }


def _are_8_adj(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return abs(a[0] - b[0]) <= 1 and abs(a[1] - b[1]) <= 1 and a != b


class StarBattleHumanSolver:
    """Deterministic zero-guessing human-rule solver for 1-Star & 2-Star Star Battle.

    Rules used (100% classic human Star Battle reasoning, ZERO guessing):
    1. Group completion & forced placement (row, column, region).
    2. 8-neighborhood star exclusion.
    3. Single-group independent-set intersection (forced stars & common-neighbor exclusions).
    4. Single-group pointing/claiming between rows/cols and regions.
    5. Contiguous row/column band counting (contained & touching region subsets).
    6. Adjacent 2-row / 2-column strip non-adjacent column DP (2x2 box capacity rule).
    7. Small region-subset claiming (pairs of regions locked into rows/cols).
    """

    def __init__(self, n: int, stars: int, regions: list[list[int]]) -> None:
        self.n = n
        self.stars = stars
        self.regions = regions
        self.board = [[SB_UNK] * n for _ in range(n)]

        self.row_cells = [[(r, c) for c in range(n)] for r in range(n)]
        self.col_cells = [[(r, c) for r in range(n)] for c in range(n)]
        self.reg_cells: list[list[tuple[int, int]]] = [[] for _ in range(n)]
        for r in range(n):
            for c in range(n):
                self.reg_cells[regions[r][c]].append((r, c))

        self.nbrs: dict[tuple[int, int], list[tuple[int, int]]] = {}
        for r in range(n):
            for c in range(n):
                nb = []
                for dr, dc in DIRS8:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < n and 0 <= nc < n:
                        nb.append((nr, nc))
                self.nbrs[(r, c)] = nb

        self.groups: list[tuple[str, int, list[tuple[int, int]]]] = (
            [("reg", i, self.reg_cells[i]) for i in range(n)]
            + [("row", i, self.row_cells[i]) for i in range(n)]
            + [("col", i, self.col_cells[i]) for i in range(n)]
        )

    def _grp_label_de(self, kind: str, idx: int) -> str:
        if kind == "row":
            return f"Zeile {idx + 1}"
        if kind == "col":
            return f"Spalte {idx + 1}"
        return f"Gebiet {idx + 1}"

    def _grp_label_en(self, kind: str, idx: int) -> str:
        if kind == "row":
            return f"row {idx + 1}"
        if kind == "col":
            return f"column {idx + 1}"
        return f"region {idx + 1}"

    def _place_star(self, r: int, c: int, empties_out: list[list[int]]) -> bool:
        if self.board[r][c] == SB_EMPTY:
            return False
        if self.board[r][c] == SB_STAR:
            return True
        self.board[r][c] = SB_STAR
        for nr, nc in self.nbrs[(r, c)]:
            if self.board[nr][nc] == SB_STAR:
                return False
            if self.board[nr][nc] == SB_UNK:
                self.board[nr][nc] = SB_EMPTY
                empties_out.append([nr, nc])
        return True

    def _set_empty(self, r: int, c: int) -> bool:
        if self.board[r][c] == SB_STAR:
            return False
        self.board[r][c] = SB_EMPTY
        return True

    def _group_status(self, cells: list[tuple[int, int]]) -> tuple[int, list[tuple[int, int]]]:
        st = 0
        unk: list[tuple[int, int]] = []
        for r, c in cells:
            v = self.board[r][c]
            if v == SB_STAR:
                st += 1
            elif v == SB_UNK:
                unk.append((r, c))
        return st, unk

    def solve(self, record_hints: bool = True) -> tuple[bool, list[list[int]], int, list[dict]]:
        n, K = self.n, self.stars
        score = 0
        hints: list[dict] = []

        def add_hint(
            rule: str,
            de: str,
            en: str,
            stars_placed: list[list[int]],
            empties: list[list[int]],
        ) -> None:
            if record_hints and len(hints) < 18:
                hints.append(
                    {
                        "rule": rule,
                        "de": de,
                        "en": en,
                        "stars": stars_placed,
                        "empties": empties,
                    }
                )

        while True:
            progressed = False

            # 1. Basic Group Complete & Group Forced
            for kind, idx, cells in self.groups:
                st, unk = self._group_status(cells)
                if st > K or st + len(unk) < K:
                    return False, self.board, 0, []
                if st == K and unk:
                    emp = []
                    for r, c in unk:
                        self.board[r][c] = SB_EMPTY
                        emp.append([r, c])
                    score += 1
                    add_hint(
                        "group_complete",
                        f"{self._grp_label_de(kind, idx)} enthält bereits {K} Stern(e) – übrige Felder sind leer.",
                        f"{self._grp_label_en(kind, idx).capitalize()} already has {K} star(s)—remaining cells are empty.",
                        [],
                        emp,
                    )
                    progressed = True
                elif st + len(unk) == K and unk:
                    placed = []
                    emp = []
                    for r, c in unk:
                        if not self._place_star(r, c, emp):
                            return False, self.board, 0, []
                        placed.append([r, c])
                    score += 1
                    pos_de = ", ".join(_coord_de(r, c) for r, c in unk)
                    pos_en = ", ".join(_coord_en(r, c) for r, c in unk)
                    add_hint(
                        "group_forced",
                        f"In {self._grp_label_de(kind, idx)} bleiben genau {K - st} freie Felder ({pos_de}) – alle erhalten einen Stern.",
                        f"In {self._grp_label_en(kind, idx)}, exactly {K - st} cell(s) remain ({pos_en})—all must hold stars.",
                        placed,
                        emp,
                    )
                    progressed = True
            if progressed:
                continue

            # 2. Single-Group Independent-Set Intersection (forced stars + common-neighbor exclusions)
            for kind, idx, cells in self.groups:
                st, unk = self._group_status(cells)
                rem = K - st
                if rem <= 0:
                    continue
                if rem == 1:
                    valid_sets: list[tuple[tuple[int, int], ...]] = [(u,) for u in unk]
                elif rem == 2:
                    if len(unk) > 22:
                        continue
                    valid_sets = []
                    m = len(unk)
                    for i in range(m):
                        ui = unk[i]
                        for j in range(i + 1, m):
                            uj = unk[j]
                            if not _are_8_adj(ui, uj):
                                valid_sets.append((ui, uj))
                else:
                    continue

                if not valid_sets:
                    return False, self.board, 0, []

                # Cells present in ALL valid placements -> forced STAR
                in_all = set(valid_sets[0])
                in_any = set(valid_sets[0])
                for vs in valid_sets[1:]:
                    svs = set(vs)
                    in_all &= svs
                    in_any |= svs

                # Cells in unk present in NO valid placement -> forced EMPTY
                dead_unk = [u for u in unk if u not in in_any]

                if in_all or dead_unk:
                    placed = []
                    emp = []
                    for r, c in sorted(in_all):
                        if not self._place_star(r, c, emp):
                            return False, self.board, 0, []
                        placed.append([r, c])
                    for r, c in dead_unk:
                        if not self._set_empty(r, c):
                            return False, self.board, 0, []
                        emp.append([r, c])
                    score += 3
                    if placed:
                        pos_de = ", ".join(_coord_de(r, c) for r, c in placed)
                        pos_en = ", ".join(_coord_en(r, c) for r, c in placed)
                        add_hint(
                            "group_indep_star",
                            f"Abstandsregel in {self._grp_label_de(kind, idx)} erzwingt Stern(e) auf {pos_de}.",
                            f"Non-touching geometry in {self._grp_label_en(kind, idx)} forces star(s) at {pos_en}.",
                            placed,
                            emp,
                        )
                    else:
                        add_hint(
                            "group_indep_empty",
                            f"In {self._grp_label_de(kind, idx)} können {len(dead_unk)} Feld(er) keinen gültigen Sternabstand zulassen.",
                            f"In {self._grp_label_en(kind, idx)}, {len(dead_unk)} cell(s) cannot participate in any valid non-touching star placement.",
                            [],
                            emp,
                        )
                    progressed = True
                    break

                # Common 8-neighbor exclusion: any UNKNOWN cell outside `unk` (or inside)
                # that touches at least one star in EVERY valid placement of this group!
                first_attacked: set[tuple[int, int]] = set()
                for u in valid_sets[0]:
                    first_attacked.add(u)
                    first_attacked.update(self.nbrs[u])
                common_attacked = {
                    cell
                    for cell in first_attacked
                    if self.board[cell[0]][cell[1]] == SB_UNK and cell not in in_any
                }
                for vs in valid_sets[1:]:
                    if not common_attacked:
                        break
                    att = set()
                    for u in vs:
                        att.add(u)
                        att.update(self.nbrs[u])
                    common_attacked &= att

                if common_attacked:
                    emp = []
                    for r, c in sorted(common_attacked):
                        if not self._set_empty(r, c):
                            return False, self.board, 0, []
                        emp.append([r, c])
                    score += 3
                    pos_de = ", ".join(_coord_de(r, c) for r, c in sorted(common_attacked)[:3])
                    pos_en = ", ".join(_coord_en(r, c) for r, c in sorted(common_attacked)[:3])
                    add_hint(
                        "common_neighbor",
                        f"Jede mögliche Sternposition in {self._grp_label_de(kind, idx)} blockiert {pos_de} (Nachbarschaftsausschluss).",
                        f"Every valid star placement in {self._grp_label_en(kind, idx)} attacks {pos_en} (common-neighbor exclusion).",
                        [],
                        emp,
                    )
                    progressed = True
                    break
            if progressed:
                continue

            # 3. Single-Group Claiming (Region <-> Row / Col)
            for reg_i in range(n):
                st, unk = self._group_status(self.reg_cells[reg_i])
                rem = K - st
                if rem <= 0 or not unk:
                    continue
                rows_hit = {r for r, _ in unk}
                if len(rows_hit) == 1:
                    r0 = next(iter(rows_hit))
                    rst, runk = self._group_status(self.row_cells[r0])
                    if K - rst == rem:
                        other = [cell for cell in runk if self.regions[cell[0]][cell[1]] != reg_i]
                        if other:
                            emp = [[r, c] for r, c in other]
                            for r, c in other:
                                self.board[r][c] = SB_EMPTY
                            score += 3
                            add_hint(
                                "claiming",
                                f"Alle verbleibenden Felder von Gebiet {reg_i+1} liegen in Zeile {r0+1} – alle anderen Felder in Zeile {r0+1} sind leer.",
                                f"All remaining cells of region {reg_i+1} lie in row {r0+1}, saturating it—all other cells in row {r0+1} are empty.",
                                [],
                                emp,
                            )
                            progressed = True
                            break
                cols_hit = {c for _, c in unk}
                if len(cols_hit) == 1:
                    c0 = next(iter(cols_hit))
                    cst, cunk = self._group_status(self.col_cells[c0])
                    if K - cst == rem:
                        other = [cell for cell in cunk if self.regions[cell[0]][cell[1]] != reg_i]
                        if other:
                            emp = [[r, c] for r, c in other]
                            for r, c in other:
                                self.board[r][c] = SB_EMPTY
                            score += 3
                            add_hint(
                                "claiming",
                                f"Alle verbleibenden Felder von Gebiet {reg_i+1} liegen in Spalte {c0+1} – alle anderen Felder in Spalte {c0+1} sind leer.",
                                f"All remaining cells of region {reg_i+1} lie in column {c0+1}, saturating it—all other cells in column {c0+1} are empty.",
                                [],
                                emp,
                            )
                            progressed = True
                            break
            if progressed:
                continue

            # 4. Contiguous Row & Column Band Counting (Classic Star Battle Hall/Band Rule!)
            reg_rem = [0] * n
            reg_unk: list[list[tuple[int, int]]] = [[] for _ in range(n)]
            for i in range(n):
                st, unk = self._group_status(self.reg_cells[i])
                reg_rem[i] = K - st
                reg_unk[i] = unk

            row_rem = [K - self._group_status(self.row_cells[r])[0] for r in range(n)]
            col_rem = [K - self._group_status(self.col_cells[c])[0] for c in range(n)]

            # Row bands of width 1..4
            for w in range(1, min(5, n)):
                if progressed:
                    break
                for r0 in range(n - w + 1):
                    r_set = set(range(r0, r0 + w))
                    band_rem = sum(row_rem[r] for r in r_set)
                    if band_rem == 0:
                        continue
                    full_regs = [
                        i
                        for i in range(n)
                        if reg_rem[i] > 0 and all(r in r_set for r, _ in reg_unk[i])
                    ]
                    if sum(reg_rem[i] for i in full_regs) == band_rem:
                        full_set = set(full_regs)
                        elim = [
                            (r, c)
                            for r in r_set
                            for c in range(n)
                            if self.board[r][c] == SB_UNK and self.regions[r][c] not in full_set
                        ]
                        if elim:
                            emp = [[r, c] for r, c in elim]
                            for r, c in elim:
                                self.board[r][c] = SB_EMPTY
                            score += 4 + w
                            add_hint(
                                "band_contained",
                                f"Die vollständig in Zeilen {r0+1}–{r0+w} liegenden Gebiete benötigen bereits alle {band_rem} Sterne dieses Streifens.",
                                f"Regions completely inside rows {r0+1}–{r0+w} already account for all {band_rem} remaining stars in that band.",
                                [],
                                emp,
                            )
                            progressed = True
                            break
                    touch_regs = [
                        i
                        for i in range(n)
                        if reg_rem[i] > 0 and any(r in r_set for r, _ in reg_unk[i])
                    ]
                    if sum(reg_rem[i] for i in touch_regs) == band_rem:
                        elim = [
                            (r, c)
                            for i in touch_regs
                            for r, c in reg_unk[i]
                            if r not in r_set
                        ]
                        if elim:
                            emp = [[r, c] for r, c in elim]
                            for r, c in elim:
                                self.board[r][c] = SB_EMPTY
                            score += 4 + w
                            add_hint(
                                "band_touching",
                                f"Die Zeilen {r0+1}–{r0+w} berühren nur Gebiete mit exakt {band_rem} offenen Sternen – deren Felder außerhalb sind leer.",
                                f"Rows {r0+1}–{r0+w} only intersect regions totaling {band_rem} remaining stars—all cells of those regions outside the band are empty.",
                                [],
                                emp,
                            )
                            progressed = True
                            break

            if progressed:
                continue

            # Column bands of width 1..4
            for w in range(1, min(5, n)):
                if progressed:
                    break
                for c0 in range(n - w + 1):
                    c_set = set(range(c0, c0 + w))
                    band_rem = sum(col_rem[c] for c in c_set)
                    if band_rem == 0:
                        continue
                    full_regs = [
                        i
                        for i in range(n)
                        if reg_rem[i] > 0 and all(c in c_set for _, c in reg_unk[i])
                    ]
                    if sum(reg_rem[i] for i in full_regs) == band_rem:
                        full_set = set(full_regs)
                        elim = [
                            (r, c)
                            for r in range(n)
                            for c in c_set
                            if self.board[r][c] == SB_UNK and self.regions[r][c] not in full_set
                        ]
                        if elim:
                            emp = [[r, c] for r, c in elim]
                            for r, c in elim:
                                self.board[r][c] = SB_EMPTY
                            score += 4 + w
                            add_hint(
                                "band_contained",
                                f"Die vollständig in Spalten {c0+1}–{c0+w} liegenden Gebiete benötigen bereits alle {band_rem} Sterne dieses Streifens.",
                                f"Regions completely inside columns {c0+1}–{c0+w} already account for all {band_rem} remaining stars in that band.",
                                [],
                                emp,
                            )
                            progressed = True
                            break
                    touch_regs = [
                        i
                        for i in range(n)
                        if reg_rem[i] > 0 and any(c in c_set for _, c in reg_unk[i])
                    ]
                    if sum(reg_rem[i] for i in touch_regs) == band_rem:
                        elim = [
                            (r, c)
                            for i in touch_regs
                            for r, c in reg_unk[i]
                            if c not in c_set
                        ]
                        if elim:
                            emp = [[r, c] for r, c in elim]
                            for r, c in elim:
                                self.board[r][c] = SB_EMPTY
                            score += 4 + w
                            add_hint(
                                "band_touching",
                                f"Die Spalten {c0+1}–{c0+w} berühren nur Gebiete mit exakt {band_rem} offenen Sternen – deren Felder außerhalb sind leer.",
                                f"Columns {c0+1}–{c0+w} only intersect regions totaling {band_rem} remaining stars—all cells of those regions outside the band are empty.",
                                [],
                                emp,
                            )
                            progressed = True
                            break

            if progressed:
                continue

            # 5. Adjacent 2-Row & 2-Col Strip Non-Adjacent Column Packing (2x2 Box Rule!)
            # In any 2 adjacent rows (r, r+1), at most 1 star can sit in each column c,
            # and NO two adjacent columns c, c+1 can both hold a star in {r, r+1}.
            for orient in ("row", "col"):
                if progressed:
                    break
                for idx0 in range(n - 1):
                    if orient == "row":
                        rem_band = row_rem[idx0] + row_rem[idx0 + 1]
                    else:
                        rem_band = col_rem[idx0] + col_rem[idx0 + 1]
                    if rem_band <= 0:
                        continue
                    # For each cross-index k in 0..n-1, check if column/row k has an UNKNOWN cell in this 2-strip
                    avail = []
                    for k in range(n):
                        cells_k = (
                            [(idx0, k), (idx0 + 1, k)]
                            if orient == "row"
                            else [(k, idx0), (k, idx0 + 1)]
                        )
                        u_k = [cell for cell in cells_k if self.board[cell[0]][cell[1]] == SB_UNK]
                        avail.append(u_k)

                    # Exact 1D DP: choose `rem_band` non-adjacent indices k with len(avail[k]) > 0
                    can_take = [len(avail[k]) > 0 for k in range(n)]
                    # Forward DP: fwd[k][cnt][prev_taken]
                    fwd = [[[False, False] for _ in range(rem_band + 1)] for _ in range(n + 1)]
                    fwd[0][0][0] = True
                    for k in range(n):
                        for cnt in range(rem_band + 1):
                            if fwd[k][cnt][0] or fwd[k][cnt][1]:
                                fwd[k + 1][cnt][0] = True
                            if fwd[k][cnt][0] and can_take[k] and cnt < rem_band:
                                fwd[k + 1][cnt + 1][1] = True

                    if not (fwd[n][rem_band][0] or fwd[n][rem_band][1]):
                        return False, self.board, 0, []

                    # Backward DP: bwd[k][cnt][prev_taken]
                    bwd = [[[False, False] for _ in range(rem_band + 1)] for _ in range(n + 1)]
                    bwd[n][rem_band][0] = True
                    bwd[n][rem_band][1] = True
                    for k in range(n - 1, -1, -1):
                        for cnt in range(rem_band + 1):
                            # Not taking k
                            if bwd[k + 1][cnt][0]:
                                bwd[k][cnt][0] = True
                                bwd[k][cnt][1] = True
                            # Taking k (only if prev_taken == 0)
                            if can_take[k] and cnt < rem_band and bwd[k + 1][cnt + 1][1]:
                                bwd[k][cnt][0] = True

                    forced_in: list[int] = []
                    forced_out: list[int] = []
                    for k in range(n):
                        if not can_take[k]:
                            continue
                        possible_yes = any(
                            fwd[k][cnt][0] and bwd[k + 1][cnt + 1][1] for cnt in range(rem_band)
                        )
                        possible_no = any(
                            (fwd[k][cnt][0] or fwd[k][cnt][1]) and bwd[k + 1][cnt][0]
                            for cnt in range(rem_band + 1)
                        )
                        if not possible_yes:
                            forced_out.append(k)
                        elif not possible_no:
                            forced_in.append(k)

                    placed = []
                    emp = []
                    for k in forced_out:
                        for r, c in avail[k]:
                            if self.board[r][c] == SB_UNK:
                                self.board[r][c] = SB_EMPTY
                                emp.append([r, c])
                    for k in forced_in:
                        if len(avail[k]) == 1:
                            r, c = avail[k][0]
                            if not self._place_star(r, c, emp):
                                return False, self.board, 0, []
                            placed.append([r, c])
                        elif len(avail[k]) == 2:
                            # Adjacent columns k-1 and k+1 in this 2-strip MUST be empty (common neighbors!)
                            for kk in (k - 1, k + 1):
                                if 0 <= kk < n:
                                    for r, c in avail[kk]:
                                        if self.board[r][c] == SB_UNK:
                                            self.board[r][c] = SB_EMPTY
                                            emp.append([r, c])
                    if placed or emp:
                        score += 5
                        lbl_de = f"Zeilen {idx0+1}–{idx0+2}" if orient == "row" else f"Spalten {idx0+1}–{idx0+2}"
                        lbl_en = f"rows {idx0+1}–{idx0+2}" if orient == "row" else f"columns {idx0+1}–{idx0+2}"
                        add_hint(
                            "strip_2x2",
                            f"2×2-Block-Logik im Doppelstreifen ({lbl_de}) schränkt die möglichen Sternspalten direkt ein.",
                            f"2×2 block packing across the double strip ({lbl_en}) forces star positions and exclusions.",
                            placed,
                            emp,
                        )
                        progressed = True
                        break

            if progressed:
                continue

            # 6. Pair-of-Regions Subset Claiming (non-contiguous rows/cols!)
            active_regs = [i for i in range(n) if reg_rem[i] > 0 and reg_unk[i]]
            for a_idx in range(len(active_regs)):
                if progressed:
                    break
                r1 = active_regs[a_idx]
                for b_idx in range(a_idx + 1, len(active_regs)):
                    r2 = active_regs[b_idx]
                    need = reg_rem[r1] + reg_rem[r2]
                    rows_u = {r for r, _ in reg_unk[r1]} | {r for r, _ in reg_unk[r2]}
                    if len(rows_u) <= 3 and sum(row_rem[r] for r in rows_u) == need:
                        elim = [
                            (r, c)
                            for r in rows_u
                            for c in range(n)
                            if self.board[r][c] == SB_UNK and self.regions[r][c] not in (r1, r2)
                        ]
                        if elim:
                            emp = [[r, c] for r, c in elim]
                            for r, c in elim:
                                self.board[r][c] = SB_EMPTY
                            score += 6
                            add_hint(
                                "region_pair_subset",
                                f"Gebiete {r1+1} und {r2+1} belegen alle {need} offenen Sterne ihrer Zeilen – übrige Felder dort sind leer.",
                                f"Regions {r1+1} and {r2+1} claim all {need} remaining stars in their rows—all other cells in those rows are empty.",
                                [],
                                emp,
                            )
                            progressed = True
                            break
                    cols_u = {c for _, c in reg_unk[r1]} | {c for _, c in reg_unk[r2]}
                    if len(cols_u) <= 3 and sum(col_rem[c] for c in cols_u) == need:
                        elim = [
                            (r, c)
                            for r in range(n)
                            for c in cols_u
                            if self.board[r][c] == SB_UNK and self.regions[r][c] not in (r1, r2)
                        ]
                        if elim:
                            emp = [[r, c] for r, c in elim]
                            for r, c in elim:
                                self.board[r][c] = SB_EMPTY
                            score += 6
                            add_hint(
                                "region_pair_subset",
                                f"Gebiete {r1+1} und {r2+1} belegen alle {need} offenen Sterne ihrer Spalten – übrige Felder dort sind leer.",
                                f"Regions {r1+1} and {r2+1} claim all {need} remaining stars in their columns—all other cells in those columns are empty.",
                                [],
                                emp,
                            )
                            progressed = True
                            break

            if not progressed:
                break

        # Final structural verification
        if any(self.board[r][c] == SB_UNK for r in range(n) for c in range(n)):
            return False, self.board, score, hints
        if not _verify_star_battle_solution(self.n, self.stars, self.regions, self.board):
            return False, self.board, score, hints
        return True, self.board, score, hints


def _verify_star_battle_solution(
    n: int,
    stars: int,
    regions: list[list[int]],
    sol: list[list[int]],
) -> bool:
    for r in range(n):
        if sum(sol[r]) != stars:
            return False
    for c in range(n):
        if sum(sol[r][c] for r in range(n)) != stars:
            return False
    reg_cnt = [0] * n
    for r in range(n):
        for c in range(n):
            if sol[r][c] == 1:
                reg_cnt[regions[r][c]] += 1
                for dr, dc in DIRS8:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < n and 0 <= nc < n and sol[nr][nc] == 1:
                        return False
    return all(cnt == stars for cnt in reg_cnt)


def _regions_connected(n: int, regions: list[list[int]]) -> bool:
    cells_by_r: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for r in range(n):
        for c in range(n):
            rid = regions[r][c]
            if not (0 <= rid < n):
                return False
            cells_by_r[rid].append((r, c))
    for rid in range(n):
        cells = cells_by_r[rid]
        if not cells:
            return False
        seen = {cells[0]}
        q = deque([cells[0]])
        cset = set(cells)
        while q:
            cr, cc = q.popleft()
            for dr, dc in DIRS4:
                nb = (cr + dr, cc + dc)
                if nb in cset and nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        if len(seen) != len(cells):
            return False
    return True


def _build_star_battle_cnf(n: int, stars: int, regions: list[list[int]]) -> tuple[list[list[int]], int]:
    var = lambda r, c: r * n + c + 1
    top = n * n
    clauses: list[list[int]] = []

    for r in range(n):
        cnf = CardEnc.equals([var(r, c) for c in range(n)], bound=stars, top_id=top, encoding=EncType.seqcounter)
        clauses.extend(cnf.clauses)
        top = max(top, cnf.nv)
    for c in range(n):
        cnf = CardEnc.equals([var(r, c) for r in range(n)], bound=stars, top_id=top, encoding=EncType.seqcounter)
        clauses.extend(cnf.clauses)
        top = max(top, cnf.nv)

    reg_vars: list[list[int]] = [[] for _ in range(n)]
    for r in range(n):
        for c in range(n):
            reg_vars[regions[r][c]].append(var(r, c))
    for rid in range(n):
        cnf = CardEnc.equals(reg_vars[rid], bound=stars, top_id=top, encoding=EncType.seqcounter)
        clauses.extend(cnf.clauses)
        top = max(top, cnf.nv)

    for r in range(n):
        for c in range(n):
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < n and 0 <= nc < n:
                    clauses.append([-var(r, c), -var(nr, nc)])

    return clauses, top


def _sat_find_alt_star_battle(
    n: int,
    stars: int,
    regions: list[list[int]],
    sol1: list[list[int]],
) -> Optional[list[list[int]]]:
    """Returns an alternative Star Battle solution != sol1 via Glucose3, or None if sol1 is unique."""
    clauses, _ = _build_star_battle_cnf(n, stars, regions)
    var = lambda r, c: r * n + c + 1
    block = [-var(r, c) if sol1[r][c] == 1 else var(r, c) for r in range(n) for c in range(n)]
    clauses.append(block)
    with Glucose3(bootstrap_with=clauses) as solver:
        if not solver.solve():
            return None
        model = set(solver.get_model())
        return [[1 if var(r, c) in model else 0 for c in range(n)] for r in range(n)]


def verify_star_battle_unique_sat(
    n: int,
    stars: int,
    regions: list[list[int]],
    expected_sol: list[list[int]],
) -> bool:
    """Independent Glucose3 SAT uniqueness proof for Star Battle (`solutions == 1`)."""
    if not _regions_connected(n, regions):
        return False
    if not _verify_star_battle_solution(n, stars, regions, expected_sol):
        return False
    return _sat_find_alt_star_battle(n, stars, regions, expected_sol) is None


def _sample_random_star_placement(n: int, stars: int, rng: random.Random) -> list[list[int]]:
    """Fast randomized backtracking sampler for a valid K-star grid (row/col + 8-neighbor)."""
    grid = [[0] * n for _ in range(n)]
    col_cnt = [0] * n

    # Precompute valid non-adjacent row patterns of length n with `stars` ones
    if stars == 1:
        row_pats = [(c,) for c in range(n)]
    else:
        row_pats = [(c1, c2) for c1 in range(n) for c2 in range(c1 + 2, n)]

    def dfs(r: int, prev_cols: tuple[int, ...]) -> bool:
        if r == n:
            return all(cc == stars for cc in col_cnt)
        rem_rows = n - r
        pats = row_pats[:]
        rng.shuffle(pats)
        for pat in pats:
            ok = True
            for c in pat:
                if col_cnt[c] >= stars:
                    ok = False
                    break
                for pc in prev_cols:
                    if abs(c - pc) <= 1:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                continue
            # Check remaining column feasibility
            for c in pat:
                col_cnt[c] += 1
            if all(stars - col_cnt[c] <= (rem_rows + 1) // 2 if stars == 2 else (stars - col_cnt[c] <= rem_rows - 1) for c in range(n)):
                for c in pat:
                    grid[r][c] = 1
                if dfs(r + 1, pat):
                    return True
                for c in pat:
                    grid[r][c] = 0
            for c in pat:
                col_cnt[c] -= 1
        return False

    # Note: tight feasibility bound for rem_rows - 1 rows remaining after row r:
    # Actually simplest exact bound: max stars a col can still get in (n - 1 - r) rows is ceil((n - 1 - r)/2)
    def dfs_clean(r: int, prev_cols: tuple[int, ...]) -> bool:
        if r == n:
            return all(cc == stars for cc in col_cnt)
        after_rows = n - 1 - r
        max_future_if_now = after_rows // 2
        max_future_if_not = (after_rows + 1) // 2
        pats = row_pats[:]
        rng.shuffle(pats)
        for pat in pats:
            ok = True
            for c in pat:
                if col_cnt[c] >= stars:
                    ok = False
                    break
                for pc in prev_cols:
                    if abs(c - pc) <= 1:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                continue
            pset = set(pat)
            feasible = True
            for c in range(n):
                need = stars - (col_cnt[c] + (1 if c in pset else 0))
                cap = max_future_if_now if c in pset else max_future_if_not
                if need > cap:
                    feasible = False
                    break
            if not feasible:
                continue
            for c in pat:
                col_cnt[c] += 1
                grid[r][c] = 1
            if dfs_clean(r + 1, pat):
                return True
            for c in pat:
                col_cnt[c] -= 1
                grid[r][c] = 0
        return False

    if not dfs_clean(0, ()):
        raise RuntimeError(f"Failed to sample {stars}-star placement on {n}x{n}")
    return grid


def _build_initial_regions(
    n: int,
    stars: int,
    sol: list[list[int]],
    rng: random.Random,
) -> Optional[list[list[int]]]:
    """Partitions the N x N grid into N connected regions, each containing `stars` stars."""
    star_pos = [(r, c) for r in range(n) for c in range(n) if sol[r][c] == 1]
    reg = [[-1] * n for _ in range(n)]

    if stars == 1:
        rng.shuffle(star_pos)
        for rid, (r, c) in enumerate(star_pos):
            reg[r][c] = rid
    else:
        # Pair the 2N stars into N pairs and connect each pair with a disjoint BFS path
        order = star_pos[:]
        rng.shuffle(order)
        used = [False] * len(order)
        pairs: list[tuple[tuple[int, int], tuple[int, int]]] = []
        for i in range(len(order)):
            if used[i]:
                continue
            used[i] = True
            a = order[i]
            # Prefer closer partner to keep regions organic and non-tangled
            cands = [
                (abs(a[0] - order[j][0]) + abs(a[1] - order[j][1]) + rng.uniform(0, 2.5), j)
                for j in range(i + 1, len(order))
                if not used[j]
            ]
            cands.sort()
            j = cands[0][1]
            used[j] = True
            pairs.append((a, order[j]))

        star_set = set(star_pos)
        for rid, (a, b) in enumerate(pairs):
            # Shortest BFS path from a to b through unassigned cells (and a, b)
            q = deque([a])
            parent: dict[tuple[int, int], Optional[tuple[int, int]]] = {a: None}
            found = False
            while q:
                cr, cc = q.popleft()
                if (cr, cc) == b:
                    found = True
                    break
                dirs = list(DIRS4)
                rng.shuffle(dirs)
                for dr, dc in dirs:
                    nr, nc = cr + dr, cc + dc
                    if 0 <= nr < n and 0 <= nc < n and (nr, nc) not in parent:
                        if (nr, nc) == b or (reg[nr][nc] == -1 and (nr, nc) not in star_set):
                            parent[(nr, nc)] = (cr, cc)
                            q.append((nr, nc))
            if not found:
                return None
            cur: Optional[tuple[int, int]] = b
            while cur is not None:
                reg[cur[0]][cur[1]] = rid
                cur = parent[cur]

    # Grow regions outward randomly until every cell is assigned
    sizes = [0] * n
    for r in range(n):
        for c in range(n):
            if reg[r][c] != -1:
                sizes[reg[r][c]] += 1

    unassigned = sum(1 for r in range(n) for c in range(n) if reg[r][c] == -1)
    while unassigned > 0:
        # Collect frontier edges (assigned_rid -> unassigned cell), bias slightly toward smaller regions
        frontier: list[tuple[float, int, int, int]] = []
        for r in range(n):
            for c in range(n):
                if reg[r][c] == -1:
                    adj_rids = set()
                    for dr, dc in DIRS4:
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < n and 0 <= nc < n and reg[nr][nc] != -1:
                            adj_rids.add(reg[nr][nc])
                    for rid in adj_rids:
                        frontier.append((sizes[rid] + rng.uniform(0, 3.8), rid, r, c))
        if not frontier:
            return None
        frontier.sort()
        _, rid, r, c = frontier[0]
        reg[r][c] = rid
        sizes[rid] += 1
        unassigned -= 1

    return reg


def _can_remove_cell(n: int, reg: list[list[int]], rid: int, rem_r: int, rem_c: int, min_size: int) -> bool:
    cells = [(r, c) for r in range(n) for c in range(n) if reg[r][c] == rid and (r, c) != (rem_r, rem_c)]
    if len(cells) < min_size:
        return False
    cset = set(cells)
    seen = {cells[0]}
    q = deque([cells[0]])
    while q:
        cr, cc = q.popleft()
        for dr, dc in DIRS4:
            nb = (cr + dr, cc + dc)
            if nb in cset and nb not in seen:
                seen.add(nb)
                q.append(nb)
    return len(seen) == len(cells)


def generate_star_battle_puzzle(
    n: int,
    stars: int,
    tier: int,
    seed: int,
    min_score: int = 12,
    max_score: int = 400,
) -> StarBattlePuzzle:
    rng = random.Random(seed)
    min_reg_size = 2 if stars == 1 else 3
    best_fallback: Optional[StarBattlePuzzle] = None

    for _outer in range(120):
        sol = _sample_random_star_placement(n, stars, rng)
        reg = _build_initial_regions(n, stars, sol, rng)
        if reg is None:
            continue

        # SAT-guided boundary refinement: break alternative solutions without disturbing `sol`!
        unique = False
        for _step in range(45):
            alt = _sat_find_alt_star_battle(n, stars, reg, sol)
            if alt is None:
                unique = True
                break

            # Candidate moves: reassign a non-sol-star cell where alt has a star to an adjacent region
            cands: list[tuple[int, int, int, int]] = []
            for r in range(n):
                for c in range(n):
                    if sol[r][c] == 0 and alt[r][c] == 1:
                        old_rid = reg[r][c]
                        nbr_rids = {
                            reg[r + dr][c + dc]
                            for dr, dc in DIRS4
                            if 0 <= r + dr < n and 0 <= c + dc < n and reg[r + dr][c + dc] != old_rid
                        }
                        for new_rid in nbr_rids:
                            cands.append((r, c, old_rid, new_rid))
            rng.shuffle(cands)
            moved = False
            for r, c, old_rid, new_rid in cands:
                if _can_remove_cell(n, reg, old_rid, r, c, min_reg_size):
                    reg[r][c] = new_rid
                    moved = True
                    break
            if not moved:
                # Fallback: random legal non-star boundary perturbation
                any_cands = []
                for r in range(n):
                    for c in range(n):
                        if sol[r][c] == 0:
                            old_rid = reg[r][c]
                            for dr, dc in DIRS4:
                                nr, nc = r + dr, c + dc
                                if 0 <= nr < n and 0 <= nc < n and reg[nr][nc] != old_rid:
                                    any_cands.append((r, c, old_rid, reg[nr][nc]))
                rng.shuffle(any_cands)
                for r, c, old_rid, new_rid in any_cands[:12]:
                    if _can_remove_cell(n, reg, old_rid, r, c, min_reg_size):
                        reg[r][c] = new_rid
                        moved = True
                        break
                if not moved:
                    break

        if not unique:
            continue

        # Check pure human deductive solvability (ZERO guessing!)
        solver = StarBattleHumanSolver(n, stars, reg)
        solved, board, score, hints = solver.solve(record_hints=True)
        if not solved or board != sol:
            continue

        # Avoid overly degenerate regions (e.g. a 1-cell region or >2 single-row regions)
        reg_sizes = [0] * n
        for r in range(n):
            for c in range(n):
                reg_sizes[reg[r][c]] += 1
        if min(reg_sizes) < min_reg_size:
            continue

        # Double-verify with independent Glucose3 SAT proof
        if not verify_star_battle_unique_sat(n, stars, reg, sol):
            continue

        # Canonicalize region IDs in reading order (0..n-1) for neatness
        remap: dict[int, int] = {}
        next_id = 0
        norm_reg = [[0] * n for _ in range(n)]
        for r in range(n):
            for c in range(n):
                old = reg[r][c]
                if old not in remap:
                    remap[old] = next_id
                    next_id += 1
                norm_reg[r][c] = remap[old]

        # Re-run human solver on normalized IDs so hints reference reading-order region numbers
        solver2 = StarBattleHumanSolver(n, stars, norm_reg)
        solved2, board2, score2, hints2 = solver2.solve(record_hints=True)
        if not solved2 or board2 != sol:
            continue

        puz = StarBattlePuzzle(
            n=n,
            stars=stars,
            tier=tier,
            regions=norm_reg,
            solution_grid=sol,
            difficulty_score=score2,
            hints=hints2,
        )
        if best_fallback is None or score2 > best_fallback.difficulty_score:
            best_fallback = puz
        if min_score <= score2 <= max_score:
            return puz

    if best_fallback is not None:
        return best_fallback
    raise RuntimeError(f"Failed to generate Star Battle {n}x{n} ({stars}*) for seed={seed}")


# =============================================================================
# ENGINE 3: TENTS & TREES (ZELTLAGER)
# =============================================================================

TT_UNK = -1
TT_GRASS = 0
TT_TENT = 1
TT_TREE = 2


@dataclass
class TentsPuzzle:
    rows: int
    cols: int
    tier: int
    trees: list[list[int]]
    row_clues: list[int]
    col_clues: list[int]
    solution_grid: list[list[int]]
    difficulty_score: int
    hints: list[dict]

    def to_dict(self, puzzle_id: str, number: int, section_id: str) -> dict:
        return {
            "id": puzzle_id,
            "number": number,
            "section_id": section_id,
            "family": "tents",
            "rows": self.rows,
            "cols": self.cols,
            "tier": self.tier,
            "trees": self.trees,
            "row_clues": self.row_clues,
            "col_clues": self.col_clues,
            "solution_grid": self.solution_grid,
            "difficulty_score": self.difficulty_score,
            "hints": self.hints,
        }


class TentsHumanSolver:
    """Deterministic zero-guessing human-rule solver for Tents & Trees.

    Rules used (100% transparent human reasoning, ZERO guessing):
    1. Zero-count rows & columns -> all grass.
    2. Cells not orthogonally adjacent to any tree -> grass.
    3. 8-neighborhood exclusion around every placed tent.
    4. Row/column saturation (remaining tents == 0 or == unknown count).
    5. Exact 1D non-touching line packing DP (forced tents, forced grass,
       plus adjacent-pair pigeonhole exclusion on neighboring rows/cols).
    6. Forced 1-to-1 tree-to-spot pairing, orphan-cell elimination (no unpaired tree),
       2-spot tree corner exclusion, and tree-cluster row/col claiming.
    """

    def __init__(
        self,
        rows: int,
        cols: int,
        trees: list[list[int]],
        row_clues: list[int],
        col_clues: list[int],
    ) -> None:
        self.R = rows
        self.C = cols
        self.trees = [(r, c) for r, c in trees]
        self.tree_set = set(self.trees)
        self.row_clues = row_clues
        self.col_clues = col_clues
        self.board = [[TT_UNK] * cols for _ in range(rows)]
        for r, c in self.trees:
            self.board[r][c] = TT_TREE

        self.tree_adj: list[list[tuple[int, int]]] = []
        self.cell_trees: dict[tuple[int, int], list[int]] = {}
        for ti, (r, c) in enumerate(self.trees):
            adj = []
            for dr, dc in DIRS4:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in self.tree_set:
                    adj.append((nr, nc))
                    self.cell_trees.setdefault((nr, nc), []).append(ti)
            self.tree_adj.append(adj)

        self.paired_tree: dict[int, tuple[int, int]] = {}
        self.paired_tent: dict[tuple[int, int], int] = {}

    def _place_tent(self, r: int, c: int, grass_out: list[list[int]]) -> bool:
        if self.board[r][c] in (TT_GRASS, TT_TREE):
            return False
        if self.board[r][c] == TT_TENT:
            return True
        self.board[r][c] = TT_TENT
        for dr, dc in DIRS8:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.R and 0 <= nc < self.C:
                if self.board[nr][nc] == TT_TENT:
                    return False
                if self.board[nr][nc] == TT_UNK:
                    self.board[nr][nc] = TT_GRASS
                    grass_out.append([nr, nc])
        return True

    def _sync_pairings(self) -> bool:
        """Locks unambiguous 1-to-1 pairings between already-placed tents and trees."""
        changed = True
        while changed:
            changed = False
            # Any placed unpaired tent adjacent to only 1 unpaired tree -> pair them!
            for r in range(self.R):
                for c in range(self.C):
                    if self.board[r][c] == TT_TENT and (r, c) not in self.paired_tent:
                        unpaired_ts = [ti for ti in self.cell_trees.get((r, c), []) if ti not in self.paired_tree]
                        if not unpaired_ts:
                            return False
                        if len(unpaired_ts) == 1:
                            ti = unpaired_ts[0]
                            self.paired_tree[ti] = (r, c)
                            self.paired_tent[(r, c)] = ti
                            changed = True
            # Any unpaired tree whose ONLY available spot (UNK or unpaired TENT) is an unpaired TENT -> pair them!
            for ti in range(len(self.trees)):
                if ti in self.paired_tree:
                    continue
                spots = [
                    cell
                    for cell in self.tree_adj[ti]
                    if self.board[cell[0]][cell[1]] == TT_UNK
                    or (self.board[cell[0]][cell[1]] == TT_TENT and cell not in self.paired_tent)
                ]
                if not spots:
                    return False
                if len(spots) == 1 and self.board[spots[0][0]][spots[0][1]] == TT_TENT:
                    cell = spots[0]
                    self.paired_tree[ti] = cell
                    self.paired_tent[cell] = ti
                    changed = True
        return True

    def solve(self, record_hints: bool = True) -> tuple[bool, list[list[int]], int, list[dict]]:
        R, C = self.R, self.C
        score = 0
        hints: list[dict] = []

        def add_hint(
            rule: str,
            de: str,
            en: str,
            tents: list[list[int]],
            grass: list[list[int]],
        ) -> None:
            if record_hints and len(hints) < 18:
                hints.append(
                    {"rule": rule, "de": de, "en": en, "tents": tents, "grass": grass}
                )

        # Initial Setup Rule 1: Zero-count rows & columns
        zero_grass: list[list[int]] = []
        for r in range(R):
            if self.row_clues[r] == 0:
                for c in range(C):
                    if self.board[r][c] == TT_UNK:
                        self.board[r][c] = TT_GRASS
                        zero_grass.append([r, c])
        for c in range(C):
            if self.col_clues[c] == 0:
                for r in range(R):
                    if self.board[r][c] == TT_UNK:
                        self.board[r][c] = TT_GRASS
                        zero_grass.append([r, c])
        if zero_grass:
            score += 1
            add_hint(
                "zero_line",
                f"Alle Zeilen und Spalten mit der Vorgabe 0 enthalten kein Zelt ({len(zero_grass)} Felder als Wiese markieren).",
                f"All rows and columns with clue 0 contain no tents (mark {len(zero_grass)} cells as empty grass).",
                [],
                zero_grass,
            )

        # Initial Setup Rule 2: Non-tree-adjacent cells
        no_tree_grass: list[list[int]] = []
        for r in range(R):
            for c in range(C):
                if self.board[r][c] == TT_UNK and (r, c) not in self.cell_trees:
                    self.board[r][c] = TT_GRASS
                    no_tree_grass.append([r, c])
        if no_tree_grass:
            score += 1
            add_hint(
                "no_tree_adj",
                f"Felder ohne waagerecht oder senkrecht angrenzenden Baum bleiben leer ({len(no_tree_grass)} Felder).",
                f"Cells not orthogonally adjacent to any tree must remain empty ({len(no_tree_grass)} cells).",
                [],
                no_tree_grass,
            )

        while True:
            if not self._sync_pairings():
                return False, self._extract_sol(), 0, []
            progressed = False

            # 1. Row & Column Completion / Forced Saturation
            for r in range(R):
                tents_cnt = sum(1 for c in range(C) if self.board[r][c] == TT_TENT)
                unk = [(r, c) for c in range(C) if self.board[r][c] == TT_UNK]
                rem = self.row_clues[r] - tents_cnt
                if rem < 0 or rem > len(unk):
                    return False, self._extract_sol(), 0, []
                if rem == 0 and unk:
                    gr = [[rr, cc] for rr, cc in unk]
                    for rr, cc in unk:
                        self.board[rr][cc] = TT_GRASS
                    score += 1
                    add_hint(
                        "line_complete",
                        f"Zeile {r+1} hat bereits alle {self.row_clues[r]} Zelte – übrige Felder sind leer.",
                        f"Row {r+1} already has all {self.row_clues[r]} tents—remaining cells are grass.",
                        [],
                        gr,
                    )
                    progressed = True
                elif rem == len(unk) and unk:
                    ts, gr = [], []
                    for rr, cc in unk:
                        if not self._place_tent(rr, cc, gr):
                            return False, self._extract_sol(), 0, []
                        ts.append([rr, cc])
                    score += 2
                    pos_de = ", ".join(_coord_de(rr, cc) for rr, cc in unk)
                    pos_en = ", ".join(_coord_en(rr, cc) for rr, cc in unk)
                    add_hint(
                        "line_forced",
                        f"In Zeile {r+1} passen die {rem} offenen Zelte genau auf {pos_de}.",
                        f"In row {r+1}, the {rem} remaining tent(s) must go on {pos_en}.",
                        ts,
                        gr,
                    )
                    progressed = True

            for c in range(C):
                tents_cnt = sum(1 for r in range(R) if self.board[r][c] == TT_TENT)
                unk = [(r, c) for r in range(R) if self.board[r][c] == TT_UNK]
                rem = self.col_clues[c] - tents_cnt
                if rem < 0 or rem > len(unk):
                    return False, self._extract_sol(), 0, []
                if rem == 0 and unk:
                    gr = [[rr, cc] for rr, cc in unk]
                    for rr, cc in unk:
                        self.board[rr][cc] = TT_GRASS
                    score += 1
                    add_hint(
                        "line_complete",
                        f"Spalte {c+1} hat bereits alle {self.col_clues[c]} Zelte – übrige Felder sind leer.",
                        f"Column {c+1} already has all {self.col_clues[c]} tents—remaining cells are grass.",
                        [],
                        gr,
                    )
                    progressed = True
                elif rem == len(unk) and unk:
                    ts, gr = [], []
                    for rr, cc in unk:
                        if not self._place_tent(rr, cc, gr):
                            return False, self._extract_sol(), 0, []
                        ts.append([rr, cc])
                    score += 2
                    pos_de = ", ".join(_coord_de(rr, cc) for rr, cc in unk)
                    pos_en = ", ".join(_coord_en(rr, cc) for rr, cc in unk)
                    add_hint(
                        "line_forced",
                        f"In Spalte {c+1} passen die {rem} offenen Zelte genau auf {pos_de}.",
                        f"In column {c+1}, the {rem} remaining tent(s) must go on {pos_en}.",
                        ts,
                        gr,
                    )
                    progressed = True

            if progressed:
                continue

            # 2. Forced Tree-to-Single-Spot Pairing + Orphan Cell Elimination
            orphan_gr = []
            for r in range(R):
                for c in range(C):
                    if self.board[r][c] == TT_UNK:
                        if not any(ti not in self.paired_tree for ti in self.cell_trees.get((r, c), [])):
                            self.board[r][c] = TT_GRASS
                            orphan_gr.append([r, c])
            if orphan_gr:
                score += 2
                add_hint(
                    "orphan_grass",
                    f"Alle Nachbarbäume von {len(orphan_gr)} Feld(ern) sind bereits fest zugeordnet – diese Felder bleiben leer.",
                    f"All neighboring trees of {len(orphan_gr)} cell(s) are already paired with tents—those cells must be grass.",
                    [],
                    orphan_gr,
                )
                continue

            for ti, (tr, tc) in enumerate(self.trees):
                if ti in self.paired_tree:
                    continue
                spots = [
                    cell
                    for cell in self.tree_adj[ti]
                    if self.board[cell[0]][cell[1]] == TT_UNK
                    or (self.board[cell[0]][cell[1]] == TT_TENT and cell not in self.paired_tent)
                ]
                if not spots:
                    return False, self._extract_sol(), 0, []
                if len(spots) == 1:
                    sr, sc = spots[0]
                    if self.board[sr][sc] == TT_UNK:
                        gr: list[list[int]] = []
                        if not self._place_tent(sr, sc, gr):
                            return False, self._extract_sol(), 0, []
                        self.paired_tree[ti] = (sr, sc)
                        self.paired_tent[(sr, sc)] = ti
                        score += 2
                        add_hint(
                            "tree_forced",
                            f"Baum {_coord_de(tr,tc)} hat nur noch einen freien Zeltplatz auf {_coord_de(sr,sc)}.",
                            f"Tree {_coord_en(tr,tc)} has only one remaining tent spot at {_coord_en(sr,sc)}.",
                            [[sr, sc]],
                            gr,
                        )
                        progressed = True
                        break
            if progressed:
                continue

            # 3. Exact 1D Non-Touching Line Packing DP + Adjacent-Pair Pigeonhole Exclusion
            for is_row in (True, False):
                if progressed:
                    break
                n_lines = R if is_row else C
                line_len = C if is_row else R
                for idx in range(n_lines):
                    cells = [(idx, k) for k in range(line_len)] if is_row else [(k, idx) for k in range(line_len)]
                    clue = self.row_clues[idx] if is_row else self.col_clues[idx]
                    tents_cnt = sum(1 for r, c in cells if self.board[r][c] == TT_TENT)
                    rem = clue - tents_cnt
                    if rem <= 0:
                        continue
                    can = [self.board[r][c] == TT_UNK for r, c in cells]

                    # Forward DP: fwd[k][cnt][prev_taken]
                    fwd = [[[False, False] for _ in range(rem + 1)] for _ in range(line_len + 1)]
                    fwd[0][0][0] = True
                    for k in range(line_len):
                        for cnt in range(rem + 1):
                            if fwd[k][cnt][0] or fwd[k][cnt][1]:
                                fwd[k + 1][cnt][0] = True
                            if fwd[k][cnt][0] and can[k] and cnt < rem:
                                fwd[k + 1][cnt + 1][1] = True
                    if not (fwd[line_len][rem][0] or fwd[line_len][rem][1]):
                        return False, self._extract_sol(), 0, []

                    # Backward DP
                    bwd = [[[False, False] for _ in range(rem + 1)] for _ in range(line_len + 1)]
                    bwd[line_len][rem][0] = True
                    bwd[line_len][rem][1] = True
                    for k in range(line_len - 1, -1, -1):
                        for cnt in range(rem + 1):
                            if bwd[k + 1][cnt][0]:
                                bwd[k][cnt][0] = True
                                bwd[k][cnt][1] = True
                            if can[k] and cnt < rem and bwd[k + 1][cnt + 1][1]:
                                bwd[k][cnt][0] = True

                    ts, gr = [], []
                    for k in range(line_len):
                        if not can[k]:
                            continue
                        pyes = any(fwd[k][cnt][0] and bwd[k + 1][cnt + 1][1] for cnt in range(rem))
                        pno = any((fwd[k][cnt][0] or fwd[k][cnt][1]) and bwd[k + 1][cnt][0] for cnt in range(rem + 1))
                        r, c = cells[k]
                        if not pyes:
                            self.board[r][c] = TT_GRASS
                            gr.append([r, c])
                        elif not pno:
                            if not self._place_tent(r, c, gr):
                                return False, self._extract_sol(), 0, []
                            ts.append([r, c])

                    if ts or gr:
                        score += 4
                        ln_de = f"Zeile {idx+1}" if is_row else f"Spalte {idx+1}"
                        ln_en = f"row {idx+1}" if is_row else f"column {idx+1}"
                        add_hint(
                            "line_packing",
                            f"Abstands-Packlogik in {ln_de} ({rem} offene Zelte ohne Berührung) legt Felder eindeutig fest.",
                            f"Non-touching packing in {ln_en} ({rem} remaining tents) uniquely determines cell states.",
                            ts,
                            gr,
                        )
                        progressed = True
                        break

                    # Adjacent-pair pigeonhole exclusion: if pair (k, k+1) MUST hold 1 tent
                    # (i.e. NO valid placement leaves both k and k+1 empty!), then every cell
                    # in adjacent line idx±1 touching BOTH cells[k] and cells[k+1] is GRASS!
                    pair_gr = []
                    for k in range(line_len - 1):
                        if not (can[k] and can[k + 1]):
                            continue
                        can_skip_both = any(
                            (fwd[k][cnt][0] or fwd[k][cnt][1]) and bwd[k + 2][cnt][0]
                            for cnt in range(rem + 1)
                        )
                        if not can_skip_both:
                            for d_adj in (-1, 1):
                                adj_idx = idx + d_adj
                                if 0 <= adj_idx < n_lines:
                                    for kk in (k, k + 1):
                                        rr, cc = (adj_idx, kk) if is_row else (kk, adj_idx)
                                        if self.board[rr][cc] == TT_UNK:
                                            self.board[rr][cc] = TT_GRASS
                                            pair_gr.append([rr, cc])
                    if pair_gr:
                        score += 4
                        ln_de = f"Zeile {idx+1}" if is_row else f"Spalte {idx+1}"
                        ln_en = f"row {idx+1}" if is_row else f"column {idx+1}"
                        add_hint(
                            "pair_pigeonhole",
                            f"Ein Zeltpaar-Abschnitt in {ln_de} muss genau ein Zelt aufnehmen und sperrt die direkt angrenzenden Nachbarfelder.",
                            f"A forced adjacent pair in {ln_en} must contain a tent, excluding directly adjacent cells in the neighboring line.",
                            [],
                            pair_gr,
                        )
                        progressed = True
                        break

            if progressed:
                continue

            # 4. Tree 2-Spot Corner Exclusion
            for ti, (tr, tc) in enumerate(self.trees):
                if ti in self.paired_tree:
                    continue
                spots = [
                    cell
                    for cell in self.tree_adj[ti]
                    if self.board[cell[0]][cell[1]] == TT_UNK
                    or (self.board[cell[0]][cell[1]] == TT_TENT and cell not in self.paired_tent)
                ]
                if len(spots) == 2 and all(self.board[r][c] == TT_UNK for r, c in spots):
                    (r1, c1), (r2, c2) = spots
                    # Common 8-neighbors of both spots
                    n1 = {
                        (r1 + dr, c1 + dc)
                        for dr, dc in DIRS8
                        if 0 <= r1 + dr < R and 0 <= c1 + dc < C
                    }
                    n2 = {
                        (r2 + dr, c2 + dc)
                        for dr, dc in DIRS8
                        if 0 <= r2 + dr < R and 0 <= c2 + dc < C
                    }
                    common = [cell for cell in (n1 & n2) if self.board[cell[0]][cell[1]] == TT_UNK]
                    if common:
                        gr = [[r, c] for r, c in common]
                        for r, c in common:
                            self.board[r][c] = TT_GRASS
                        score += 3
                        add_hint(
                            "tree_corner",
                            f"Das Zelt von Baum {_coord_de(tr,tc)} steht auf einem von zwei Eckfeldern und sperrt den gemeinsamen Nachbarn.",
                            f"The tent for tree {_coord_en(tr,tc)} must occupy one of two adjacent spots, blocking their common diagonal corner.",
                            [],
                            gr,
                        )
                        progressed = True
                        break

            if progressed:
                continue

            # 5. Unpaired-Tree Row/Col Claiming
            # If k disjoint unpaired trees (none adjacent to an unpaired placed tent) have ALL
            # their candidate spots in row r (or col c), and k == rem(r), exclude other cells in row r!
            unpaired_t_in_row: dict[int, list[tuple[int, set[tuple[int, int]]]]] = {}
            unpaired_t_in_col: dict[int, list[tuple[int, set[tuple[int, int]]]]] = {}
            for ti in range(len(self.trees)):
                if ti in self.paired_tree:
                    continue
                if any(self.board[r][c] == TT_TENT and (r, c) not in self.paired_tent for r, c in self.tree_adj[ti]):
                    continue
                spots = {cell for cell in self.tree_adj[ti] if self.board[cell[0]][cell[1]] == TT_UNK}
                if not spots:
                    return False, self._extract_sol(), 0, []
                rs = {r for r, _ in spots}
                cs = {c for _, c in spots}
                if len(rs) == 1:
                    unpaired_t_in_row.setdefault(next(iter(rs)), []).append((ti, spots))
                if len(cs) == 1:
                    unpaired_t_in_col.setdefault(next(iter(cs)), []).append((ti, spots))

            for r, items in unpaired_t_in_row.items():
                rem = self.row_clues[r] - sum(1 for c in range(C) if self.board[r][c] == TT_TENT)
                if rem <= 0 or len(items) < rem:
                    continue
                # Even if spots overlap, each tree needs its own distinct tent, so k distinct trees claim >= k tents in row r!
                claimed_cells = set().union(*(sp for _, sp in items))
                if len(items) == rem:
                    elim = [(r, c) for c in range(C) if self.board[r][c] == TT_UNK and (r, c) not in claimed_cells]
                    if elim:
                        gr = [[rr, cc] for rr, cc in elim]
                        for rr, cc in elim:
                            self.board[rr][cc] = TT_GRASS
                        score += 5
                        add_hint(
                            "tree_line_claim",
                            f"{rem} unzugeordnete Bäume müssen ihre Zelte in Zeile {r+1} platzieren – übrige Felder dort sind leer.",
                            f"{rem} unpaired tree(s) must place their tents in row {r+1}—all other cells in row {r+1} must be grass.",
                            [],
                            gr,
                        )
                        progressed = True
                        break
            if progressed:
                continue

            for c, items in unpaired_t_in_col.items():
                rem = self.col_clues[c] - sum(1 for r in range(R) if self.board[r][c] == TT_TENT)
                if rem <= 0 or len(items) < rem:
                    continue
                claimed_cells = set().union(*(sp for _, sp in items))
                if len(items) == rem:
                    elim = [(r, c) for r in range(R) if self.board[r][c] == TT_UNK and (r, c) not in claimed_cells]
                    if elim:
                        gr = [[rr, cc] for rr, cc in elim]
                        for rr, cc in elim:
                            self.board[rr][cc] = TT_GRASS
                        score += 5
                        add_hint(
                            "tree_line_claim",
                            f"{rem} unzugeordnete Bäume müssen ihre Zelte in Spalte {c+1} platzieren – übrige Felder dort sind leer.",
                            f"{rem} unpaired tree(s) must place their tents in column {c+1}—all other cells in column {c+1} must be grass.",
                            [],
                            gr,
                        )
                        progressed = True
                        break

            if not progressed:
                break

        sol = self._extract_sol()
        if any(self.board[r][c] == TT_UNK for r in range(R) for c in range(C)):
            return False, sol, score, hints
        if not _verify_tents_solution_basic(R, C, self.trees, self.row_clues, self.col_clues, sol):
            return False, sol, score, hints
        return True, sol, score, hints

    def _extract_sol(self) -> list[list[int]]:
        return [[1 if self.board[r][c] == TT_TENT else 0 for c in range(self.C)] for r in range(self.R)]


def _verify_tents_solution_basic(
    rows: int,
    cols: int,
    trees: list[tuple[int, int]] | list[list[int]],
    row_clues: list[int],
    col_clues: list[int],
    sol: list[list[int]],
) -> bool:
    tree_set = {(r, c) for r, c in trees}
    tents = []
    for r in range(rows):
        if sum(sol[r]) != row_clues[r]:
            return False
        for c in range(cols):
            if sol[r][c] == 1:
                if (r, c) in tree_set:
                    return False
                tents.append((r, c))
                for dr, dc in DIRS8:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols and sol[nr][nc] == 1:
                        return False
    for c in range(cols):
        if sum(sol[r][c] for r in range(rows)) != col_clues[c]:
            return False
    if len(tents) != len(tree_set):
        return False
    return True


def verify_tents_unique_sat(
    rows: int,
    cols: int,
    trees: list[list[int]],
    row_clues: list[int],
    col_clues: list[int],
    expected_sol: list[list[int]],
) -> bool:
    """Independent Glucose3 SAT uniqueness proof for Tents & Trees (including exact 1-to-1 bijection!)."""
    if not _verify_tents_solution_basic(rows, cols, trees, row_clues, col_clues, expected_sol):
        return False

    tree_list = [(r, c) for r, c in trees]
    tree_set = set(tree_list)

    # Tent variables for non-tree cells
    t_var: dict[tuple[int, int], int] = {}
    vid = 1
    for r in range(rows):
        for c in range(cols):
            if (r, c) not in tree_set:
                t_var[(r, c)] = vid
                vid += 1

    # Matching edge variables m(tree_i, cell_j)
    m_var: dict[tuple[int, tuple[int, int]], int] = {}
    tree_edges: list[list[int]] = [[] for _ in range(len(tree_list))]
    cell_edges: dict[tuple[int, int], list[int]] = {cell: [] for cell in t_var}

    for ti, (r, c) in enumerate(tree_list):
        for dr, dc in DIRS4:
            nb = (r + dr, c + dc)
            if nb in t_var:
                m_var[(ti, nb)] = vid
                tree_edges[ti].append(vid)
                cell_edges[nb].append(vid)
                vid += 1

    top = vid - 1
    clauses: list[list[int]] = []

    # 1. Every tree matches exactly 1 adjacent non-tree cell
    for ti in range(len(tree_list)):
        edges = tree_edges[ti]
        if not edges:
            return False
        cnf = CardEnc.equals(edges, bound=1, top_id=top, encoding=EncType.seqcounter)
        clauses.extend(cnf.clauses)
        top = max(top, cnf.nv)

    # 2. Every non-tree cell matches at most 1 tree, and t_var(cell) <-> OR(cell_edges[cell])
    for cell, tv in t_var.items():
        edges = cell_edges[cell]
        if not edges:
            clauses.append([-tv])
        else:
            if len(edges) > 1:
                cnf = CardEnc.atmost(edges, bound=1, top_id=top, encoding=EncType.pairwise)
                clauses.extend(cnf.clauses)
                top = max(top, cnf.nv)
            for mv in edges:
                clauses.append([-mv, tv])
            clauses.append([-tv] + edges)

    # 3. 8-neighborhood exclusion on tents
    for (r, c), tv in t_var.items():
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            nb = (r + dr, c + dc)
            if nb in t_var:
                clauses.append([-tv, -t_var[nb]])

    # 4. Row and column counts
    for r in range(rows):
        rvars = [t_var[(r, c)] for c in range(cols) if (r, c) in t_var]
        if row_clues[r] == 0:
            for v in rvars:
                clauses.append([-v])
        else:
            cnf = CardEnc.equals(rvars, bound=row_clues[r], top_id=top, encoding=EncType.seqcounter)
            clauses.extend(cnf.clauses)
            top = max(top, cnf.nv)

    for c in range(cols):
        cvars = [t_var[(r, c)] for r in range(rows) if (r, c) in t_var]
        if col_clues[c] == 0:
            for v in cvars:
                clauses.append([-v])
        else:
            cnf = CardEnc.equals(cvars, bound=col_clues[c], top_id=top, encoding=EncType.seqcounter)
            clauses.extend(cnf.clauses)
            top = max(top, cnf.nv)

    with Glucose3(bootstrap_with=clauses) as solver:
        # First verify expected_sol itself admits a valid 1-to-1 bijection!
        assump = [tv if expected_sol[r][c] == 1 else -tv for (r, c), tv in t_var.items()]
        if not solver.solve(assumptions=assump):
            return False
        # Now block expected_sol over tent variables and prove UNSAT (no other tent layout exists!)
        block = [-tv if expected_sol[r][c] == 1 else tv for (r, c), tv in t_var.items()]
        solver.add_clause(block)
        if solver.solve():
            return False
    return True


def generate_tents_puzzle(
    rows: int,
    cols: int,
    tier: int,
    seed: int,
    min_score: int = 12,
    max_score: int = 400,
) -> TentsPuzzle:
    rng = random.Random(seed)
    target_tents = max(5, round((rows * cols) / 5.0))
    best_fallback: Optional[TentsPuzzle] = None

    for _attempt in range(250):
        # 1. Place non-touching tents
        cells = [(r, c) for r in range(rows) for c in range(cols)]
        rng.shuffle(cells)
        sol = [[0] * cols for _ in range(rows)]
        blocked = [[False] * cols for _ in range(rows)]
        tents: list[tuple[int, int]] = []
        want = target_tents + rng.choice([-1, 0, 0, 1]) if rows >= 8 else target_tents

        for r, c in cells:
            if len(tents) >= want:
                break
            if blocked[r][c]:
                continue
            sol[r][c] = 1
            tents.append((r, c))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols:
                        blocked[nr][nc] = True

        if len(tents) < max(5, target_tents - 1):
            continue

        # 2. Pair each tent with one random free orthogonal neighbor for its tree
        tent_set = set(tents)
        tree_set: set[tuple[int, int]] = set()
        order = tents[:]
        rng.shuffle(order)
        ok_trees = True
        for r, c in order:
            nbs = [
                (r + dr, c + dc)
                for dr, dc in DIRS4
                if 0 <= r + dr < rows and 0 <= c + dc < cols and (r + dr, c + dc) not in tent_set and (r + dr, c + dc) not in tree_set
            ]
            if not nbs:
                ok_trees = False
                break
            tree_set.add(rng.choice(nbs))
        if not ok_trees:
            continue

        trees = sorted([r, c] for r, c in tree_set)
        row_clues = [sum(sol[r]) for r in range(rows)]
        col_clues = [sum(sol[r][c] for r in range(rows)) for c in range(cols)]

        # Avoid completely empty top/bottom/left/right border rows/cols? Actually 0-clue rows/cols
        # are a classic Tents & Trees feature (just limit to at most 2 zero-rows and 2 zero-cols)
        if row_clues.count(0) > 2 or col_clues.count(0) > 2:
            continue

        # 3. Deterministic human-rule solver check
        solver = TentsHumanSolver(rows, cols, trees, row_clues, col_clues)
        solved, board, score, hints = solver.solve(record_hints=True)
        if not solved or board != sol:
            continue

        # 4. Independent Glucose3 SAT uniqueness proof (with full bijection!)
        if not verify_tents_unique_sat(rows, cols, trees, row_clues, col_clues, sol):
            continue

        puz = TentsPuzzle(
            rows=rows,
            cols=cols,
            tier=tier,
            trees=trees,
            row_clues=row_clues,
            col_clues=col_clues,
            solution_grid=sol,
            difficulty_score=score,
            hints=hints,
        )
        if best_fallback is None or score > best_fallback.difficulty_score:
            best_fallback = puz
        if min_score <= score <= max_score:
            return puz

    if best_fallback is not None:
        return best_fallback
    raise RuntimeError(f"Failed to generate Tents & Trees {rows}x{cols} for seed={seed}")
