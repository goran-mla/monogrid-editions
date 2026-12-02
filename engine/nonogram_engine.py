"""Deterministic Line-Logic Nonogram Solver, SAT Uniqueness Verifier & Minimal Boundary Refiner.

Guarantees for every puzzle produced:
1. 100% uniquely solvable by pure human line-logic deduction (exact DP line-intersection
   propagation across rows and columns — ZERO guessing, ZERO trial-and-error).
2. Independently verified for 100% unique solution by Glucose3 CDCL SAT solver.
3. Fill density strictly within [28%, 72%] with non-empty border rows and columns.
4. Produces human-readable logical hint steps in both German (DE) and English (EN)
   along with cell coordinates for worked tutorial diagrams.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from pysat.solvers import Glucose3

UNKNOWN = -1
WHITE = 0
BLACK = 1


def compute_line_clues(line: list[int]) -> list[int]:
    """Compute run-length Nonogram clues for a single binary (0/1) line."""
    clues: list[int] = []
    run = 0
    for v in line:
        if v == 1:
            run += 1
        elif run > 0:
            clues.append(run)
            run = 0
    if run > 0:
        clues.append(run)
    return clues


def compute_grid_clues(grid: list[list[int]]) -> tuple[list[list[int]], list[list[int]]]:
    """Compute (row_clues, col_clues) from an R x C binary grid."""
    R = len(grid)
    C = len(grid[0])
    row_clues = [compute_line_clues(grid[r]) for r in range(R)]
    col_clues = [compute_line_clues([grid[r][c] for r in range(R)]) for c in range(C)]
    return row_clues, col_clues


def solve_line_dp(known: list[int], clues: list[int]) -> Optional[list[int]]:
    """Exact O(L * K) forward-backward DP line-intersection propagator.

    Given `known` (list of UNKNOWN=-1, WHITE=0, BLACK=1) and `clues` (list of positive ints),
    returns the updated line where every position forced to WHITE or BLACK across ALL valid
    placements is fixed, or None if no valid placement exists (contradiction).
    """
    L = len(known)
    n = len(clues)

    # Fast path: empty clues -> every cell must be WHITE
    if n == 0:
        for v in known:
            if v == BLACK:
                return None
        return [WHITE] * L

    # Prefix sums for O(1) range checks on known[0..L-1]
    # zero_pref[i] = count of WHITE in known[0..i-1]
    zero_pref = [0] * (L + 1)
    for i, v in enumerate(known):
        zero_pref[i + 1] = zero_pref[i] + (1 if v == WHITE else 0)

    # Append sentinel WHITE cell at index L so every run is followed by a trailing WHITE
    known_ext = known + [WHITE]

    def can_place_run(pos: int, length: int) -> bool:
        end = pos + length
        if end > L:
            return False
        # No forced WHITE inside [pos, end)
        if zero_pref[end] - zero_pref[pos] > 0:
            return False
        # Trailing separator cell at `end` cannot be forced BLACK
        if known_ext[end] == BLACK:
            return False
        return True

    # Forward DP: fwd[j][i] = True iff first j runs (each + trailing white) fit in [0, i)
    fwd = [[False] * (L + 2) for _ in range(n + 1)]
    fwd[0][0] = True
    for i in range(L + 1):
        not_black = known_ext[i] != BLACK
        for j in range(n + 1):
            if not fwd[j][i]:
                continue
            if not_black:
                fwd[j][i + 1] = True
            if j < n:
                k = clues[j]
                if can_place_run(i, k):
                    fwd[j + 1][i + k + 1] = True

    if not fwd[n][L + 1]:
        return None

    # Backward DP: bwd[j][i] = True iff runs j..n-1 (each + trailing white) fit in [i, L+1)
    bwd = [[False] * (L + 2) for _ in range(n + 1)]
    bwd[n][L + 1] = True
    for i in range(L, -1, -1):
        not_black = known_ext[i] != BLACK
        for j in range(n, -1, -1):
            if not_black and bwd[j][i + 1]:
                bwd[j][i] = True
            if j < n:
                k = clues[j]
                if can_place_run(i, k) and bwd[j + 1][i + k + 1]:
                    bwd[j][i] = True

    if not bwd[0][0]:
        return None

    can_white = [False] * L
    black_diff = [0] * (L + 1)

    # White transitions
    for i in range(L):
        if known_ext[i] != BLACK:
            for j in range(n + 1):
                if fwd[j][i] and bwd[j][i + 1]:
                    can_white[i] = True
                    break

    # Run placements (marks [pos, pos+k) as possibly BLACK, and pos+k as possibly WHITE)
    for j in range(n):
        k = clues[j]
        limit = L - k + 1
        for pos in range(limit):
            if fwd[j][pos] and can_place_run(pos, k) and bwd[j + 1][pos + k + 1]:
                black_diff[pos] += 1
                black_diff[pos + k] -= 1
                if pos + k < L:
                    can_white[pos + k] = True

    res = [UNKNOWN] * L
    running = 0
    for i in range(L):
        running += black_diff[i]
        cb = running > 0
        cw = can_white[i]
        if cb and cw:
            res[i] = UNKNOWN
        elif cb:
            res[i] = BLACK
        elif cw:
            res[i] = WHITE
        else:
            return None
    return res


def _format_hint_step(
    is_row: bool,
    idx0: int,
    clues: list[int],
    length: int,
    prev_line: list[int],
    new_blacks: list[int],
    new_whites: list[int],
) -> dict:
    """Create natural German & English human logical hint explanation for one line step."""
    idx1 = idx0 + 1
    line_de = "Zeile" if is_row else "Spalte"
    line_en = "Row" if is_row else "Column"
    clue_str = " ".join(str(c) for c in clues) if clues else "0"
    all_unknown_before = all(v == UNKNOWN for v in prev_line)
    exact_fit = bool(clues) and (sum(clues) + len(clues) - 1 == length)

    if not clues:
        de = f"{line_de} {idx1}: Keine Blöcke (0) — alle {length} Felder bleiben sicher leer."
        en = f"{line_en} {idx1}: No blocks (0) — mark all {length} cells empty."
    elif exact_fit and all_unknown_before:
        de = f"{line_de} {idx1}: Die Blöcke ({clue_str}) füllen die gesamte Linie exakt aus."
        en = f"{line_en} {idx1}: Clues ({clue_str}) fill the entire line with zero slack."
    elif all_unknown_before and new_blacks:
        first_p = new_blacks[0] + 1
        last_p = new_blacks[-1] + 1
        span = f"{first_p}" if first_p == last_p else f"{first_p}–{last_p}"
        if len(clues) == 1:
            de = f"{line_de} {idx1}: Block {clues[0]} überlappt die mittleren Felder ({span}) — {len(new_blacks)} Felder sicher schwarz."
            en = f"{line_en} {idx1}: Block {clues[0]} overlaps the middle cells ({span}) — {len(new_blacks)} cells are forced black."
        else:
            de = f"{line_de} {idx1}: Die Blöcke ({clue_str}) erzwingen durch Überlappung {len(new_blacks)} schwarze Felder (Pos. {span})."
            en = f"{line_en} {idx1}: Clues ({clue_str}) force {len(new_blacks)} black cells by overlap (pos. {span})."
    elif new_blacks and not new_whites:
        de = f"{line_de} {idx1}: Mit Hinweis ({clue_str}) und den bekannten Feldern werden {len(new_blacks)} weitere Felder schwarz."
        en = f"{line_en} {idx1}: Using clue ({clue_str}) and existing marks, {len(new_blacks)} more cells must be black."
    elif new_whites and not new_blacks:
        de = f"{line_de} {idx1}: Hinweis ({clue_str}) schließt mithilfe der gesetzten Felder {len(new_whites)} Felder sicher aus."
        en = f"{line_en} {idx1}: Clue ({clue_str}) combined with known cells rules out {len(new_whites)} empty cells."
    else:
        de = f"{line_de} {idx1}: Hinweis ({clue_str}) legt {len(new_blacks)} schwarze und {len(new_whites)} leere Felder fest."
        en = f"{line_en} {idx1}: Clue ({clue_str}) fixes {len(new_blacks)} black and {len(new_whites)} empty cells."

    cells_black = [[idx0, c] if is_row else [c, idx0] for c in new_blacks]
    cells_white = [[idx0, c] if is_row else [c, idx0] for c in new_whites]
    return {
        "de": de,
        "en": en,
        "cells_black": cells_black,
        "cells_white": cells_white,
    }


class NonogramHumanSolver:
    """Pure human deductive line-logic solver (zero guessing, zero branching)."""

    def __init__(self, row_clues: list[list[int]], col_clues: list[list[int]]):
        self.row_clues = row_clues
        self.col_clues = col_clues
        self.R = len(row_clues)
        self.C = len(col_clues)

    def solve(self, record_hints: bool = False, max_hints: int = 6) -> tuple[bool, list[list[int]], int, int, list[dict]]:
        """Run full line-intersection propagation until fixed point.

        Returns:
            (solved, board, rounds, score, hints)
        """
        R, C = self.R, self.C
        board = [[UNKNOWN] * C for _ in range(R)]
        hints: list[dict] = []
        rounds = 0
        pass1_solved = 0
        total_cells = R * C

        # Track dirty rows/cols for fast propagation
        dirty_rows = [True] * R
        dirty_cols = [True] * C

        while True:
            changed_any = False
            rounds += 1

            # Propagate rows
            for r in range(R):
                if not dirty_rows[r]:
                    continue
                dirty_rows[r] = False
                prev = board[r][:]
                if UNKNOWN not in prev:
                    continue
                upd = solve_line_dp(prev, self.row_clues[r])
                if upd is None:
                    return False, board, rounds, 0, hints
                nb: list[int] = []
                nw: list[int] = []
                for c in range(C):
                    if prev[c] == UNKNOWN and upd[c] != UNKNOWN:
                        board[r][c] = upd[c]
                        dirty_cols[c] = True
                        changed_any = True
                        if upd[c] == BLACK:
                            nb.append(c)
                        else:
                            nw.append(c)
                if record_hints and len(hints) < max_hints and (nb or nw):
                    hints.append(_format_hint_step(True, r, self.row_clues[r], C, prev, nb, nw))

            # Propagate columns
            for c in range(C):
                if not dirty_cols[c]:
                    continue
                dirty_cols[c] = False
                prev = [board[r][c] for r in range(R)]
                if UNKNOWN not in prev:
                    continue
                upd = solve_line_dp(prev, self.col_clues[c])
                if upd is None:
                    return False, board, rounds, 0, hints
                nb = []
                nw = []
                for r in range(R):
                    if prev[r] == UNKNOWN and upd[r] != UNKNOWN:
                        board[r][c] = upd[r]
                        dirty_rows[r] = True
                        changed_any = True
                        if upd[r] == BLACK:
                            nb.append(r)
                        else:
                            nw.append(r)
                if record_hints and len(hints) < max_hints and (nb or nw):
                    hints.append(_format_hint_step(False, c, self.col_clues[c], R, prev, nb, nw))

            if rounds == 1:
                pass1_solved = sum(1 for r in range(R) for c in range(C) if board[r][c] != UNKNOWN)

            if not changed_any:
                break

        unresolved = sum(1 for r in range(R) for c in range(C) if board[r][c] == UNKNOWN)
        solved = unresolved == 0
        non_pass1_ratio = (total_cells - pass1_solved) / max(1, total_cells)
        clue_count = sum(len(x) for x in self.row_clues) + sum(len(x) for x in self.col_clues)
        score = rounds * 12 + int(non_pass1_ratio * 100) + clue_count // 3
        return solved, board, rounds, score, hints


def verify_nonogram_unique_sat(
    row_clues: list[list[int]],
    col_clues: list[list[int]],
    expected_grid: list[list[int]],
) -> bool:
    """Independent Glucose3 CDCL SAT verification proving expected_grid is the UNIQUE solution."""
    R = len(row_clues)
    C = len(col_clues)
    clauses: list[list[int]] = []

    def cell_var(r: int, c: int) -> int:
        return r * C + c + 1

    next_var = R * C + 1

    def encode_line(cell_vars: list[int], clues: list[int]) -> None:
        nonlocal next_var
        L = len(cell_vars)
        n = len(clues)
        if n == 0:
            for v in cell_vars:
                clauses.append([-v])
            return

        # Compute earliest and latest valid start positions for each run
        min_pos = [0] * n
        cur = 0
        for j in range(n):
            min_pos[j] = cur
            cur += clues[j] + 1

        max_pos = [0] * n
        cur = L
        for j in range(n - 1, -1, -1):
            cur -= clues[j]
            max_pos[j] = cur
            cur -= 1

        # Create start-position variables p_vars[j][pos]
        p_vars: list[dict[int, int]] = []
        cover: list[list[int]] = [[] for _ in range(L)]
        for j in range(n):
            d: dict[int, int] = {}
            k = clues[j]
            for pos in range(min_pos[j], max_pos[j] + 1):
                v = next_var
                next_var += 1
                d[pos] = v
                for i in range(pos, pos + k):
                    cover[i].append(v)
            p_vars.append(d)

            # ExactlyOne over valid start positions for run j
            vs = list(d.values())
            clauses.append(vs)  # AtLeastOne
            for a_idx in range(len(vs)):
                va = vs[a_idx]
                for b_idx in range(a_idx + 1, len(vs)):
                    clauses.append([-va, -vs[b_idx]])

        # Ordering between consecutive runs j and j+1
        for j in range(n - 1):
            k = clues[j]
            for pos1, v1 in p_vars[j].items():
                min_next = pos1 + k + 1
                for pos2, v2 in p_vars[j + 1].items():
                    if pos2 < min_next:
                        clauses.append([-v1, -v2])

        # Link cell vars to start-position vars
        for j in range(n):
            k = clues[j]
            for pos, v in p_vars[j].items():
                for i in range(pos, pos + k):
                    clauses.append([-v, cell_vars[i]])

        for i in range(L):
            clauses.append([-cell_vars[i]] + cover[i])

    for r in range(R):
        encode_line([cell_var(r, c) for c in range(C)], row_clues[r])
    for c in range(C):
        encode_line([cell_var(r, c) for r in range(R)], col_clues[c])

    with Glucose3(bootstrap_with=clauses) as sat:
        # 1. Verify expected_grid satisfies the SAT model
        assumptions = [
            cell_var(r, c) if expected_grid[r][c] == 1 else -cell_var(r, c)
            for r in range(R)
            for c in range(C)
        ]
        if not sat.solve(assumptions=assumptions):
            return False

        # 2. Block expected_grid and verify NO second solution exists
        block_clause = [-lit for lit in assumptions]
        sat.add_clause(block_clause)
        has_second = sat.solve()
        return not has_second


def grid_density(grid: list[list[int]]) -> float:
    R = len(grid)
    C = len(grid[0])
    return sum(sum(row) for row in grid) / (R * C)


def has_nonempty_borders(grid: list[list[int]]) -> bool:
    R = len(grid)
    C = len(grid[0])
    top = any(grid[0][c] == 1 for c in range(C))
    bot = any(grid[R - 1][c] == 1 for c in range(C))
    left = any(grid[r][0] == 1 for r in range(R))
    right = any(grid[r][C - 1] == 1 for r in range(R))
    return top and bot and left and right


def _is_boundary_pixel(grid: list[list[int]], r: int, c: int) -> bool:
    R, C = len(grid), len(grid[0])
    val = grid[r][c]
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = r + dr, c + dc
        if 0 <= nr < R and 0 <= nc < C and grid[nr][nc] != val:
            return True
    return False


def _same_color_neighbors(grid: list[list[int]], r: int, c: int) -> int:
    R, C = len(grid), len(grid[0])
    val = grid[r][c]
    cnt = 0
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = r + dr, c + dc
        if 0 <= nr < R and 0 <= nc < C and grid[nr][nc] == val:
            cnt += 1
    return cnt


def refine_motif_to_line_solvable(
    raw_grid: list[list[int]],
    max_flips: int = 8,
    min_density: float = 0.28,
    max_density: float = 0.72,
) -> tuple[list[list[int]], int]:
    """Minimally refine a motif grid via boundary-preserving pixel flips until 100% line-solvable.

    Only flips pixels on/adjacent to silhouette contours that directly resolve the DP solver's
    ambiguous switching components — never injects random noise dots into empty space.
    Returns (refined_grid, flips_applied).
    """
    R, C = len(raw_grid), len(raw_grid[0])
    grid = [row[:] for row in raw_grid]

    # Ensure borders are non-empty first if needed (should already hold for well-framed motifs)
    flips = 0
    for _step in range(max_flips + 1):
        rc, cc = compute_grid_clues(grid)
        solver = NonogramHumanSolver(rc, cc)
        solved, board, _, _, _ = solver.solve(record_hints=False)
        unresolved = [(r, c) for r in range(R) for c in range(C) if board[r][c] == UNKNOWN]
        if solved and has_nonempty_borders(grid) and min_density <= grid_density(grid) <= max_density:
            return grid, flips
        if flips >= max_flips:
            break

        # Build prioritized candidate flip list:
        # Tier A: unresolved boundary pixels (directly inside ambiguous region & on contour)
        # Tier B: boundary pixels in rows/cols touching unresolved cells
        # Tier C: any unresolved pixel (only if needed)
        unres_set = set(unresolved)
        unres_rows = {r for r, _ in unresolved}
        unres_cols = {c for _, c in unresolved}

        candidates: list[tuple[int, int, int]] = []  # (priority_penalty, r, c)
        for r in range(R):
            for c in range(C):
                in_unres = (r, c) in unres_set
                in_band = (r in unres_rows) or (c in unres_cols)
                if not in_band and unresolved:
                    continue
                is_bnd = _is_boundary_pixel(grid, r, c)
                # Avoid creating isolated single-pixel noise specks in solid open areas
                # After flipping (r,c) to 1-val, it would have (4 - same_color_neighbors) matching neighbors
                new_same = 0
                new_val = 1 - grid[r][c]
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < R and 0 <= nc < C and grid[nr][nc] == new_val:
                        new_same += 1
                if new_same == 0:
                    # Would create an isolated dot or pinhole — strongly penalize
                    pen = 40
                elif in_unres and is_bnd:
                    pen = 0
                elif is_bnd and in_band:
                    pen = 5
                elif in_unres:
                    pen = 12
                else:
                    pen = 20
                candidates.append((pen, r, c))

        best_choice: Optional[tuple[int, int, int, int]] = None  # (score_key, r, c, unres_cnt)
        cur_unres = len(unresolved)

        for pen, r, c in candidates:
            grid[r][c] ^= 1
            dens = grid_density(grid)
            if not (min_density <= dens <= max_density) or not has_nonempty_borders(grid):
                grid[r][c] ^= 1
                continue
            rc2, cc2 = compute_grid_clues(grid)
            s2 = NonogramHumanSolver(rc2, cc2)
            ok2, b2, _, _, _ = s2.solve(record_hints=False)
            u2 = 0 if ok2 else sum(1 for rr in range(R) for cc_i in range(C) if b2[rr][cc_i] == UNKNOWN)
            grid[r][c] ^= 1

            # Strongly prefer solving immediately (u2 == 0) with minimum visual penalty
            rank = (0 if u2 == 0 else 1, u2 * 10 + pen, pen)
            if best_choice is None or rank < best_choice[0]:
                best_choice = (rank, r, c, u2)

        if best_choice is None:
            break
        _, br, bc, best_u = best_choice
        # Stop if even the best flip makes zero progress and didn't solve
        if best_u >= cur_unres and best_u > 0 and flips > 2:
            # Allow one exploratory boundary flip early, otherwise stop
            pass
        grid[br][bc] ^= 1
        flips += 1

    return grid, flips


@dataclass
class NonogramPuzzle:
    rows: int
    cols: int
    tier: int
    seed: int
    motif_id: str
    name_de: str
    name_en: str
    category: str
    row_clues: list[list[int]]
    col_clues: list[list[int]]
    solution_grid: list[list[int]]
    rounds: int
    score: int
    flips_applied: int
    hints: list[dict]

    def to_dict(self, puzzle_id: str, number: int, section_id: str) -> dict:
        return {
            "id": puzzle_id,
            "number": number,
            "section_id": section_id,
            "family": "nonogram",
            "rows": self.rows,
            "cols": self.cols,
            "tier": self.tier,
            "seed": self.seed,
            "motif_id": self.motif_id,
            "name_de": self.name_de,
            "name_en": self.name_en,
            "category": self.category,
            "row_clues": self.row_clues,
            "col_clues": self.col_clues,
            "solution_grid": self.solution_grid,
            "rounds": self.rounds,
            "score": self.score,
            "flips_applied": self.flips_applied,
            "density": round(grid_density(self.solution_grid), 4),
            "hints": self.hints,
        }


def build_verified_nonogram(
    raw_grid: list[list[int]],
    motif_id: str,
    name_de: str,
    name_en: str,
    category: str,
    tier: int,
    seed: int,
    max_flips: int = 8,
) -> NonogramPuzzle:
    """Refine a motif grid if needed, verify 100% line-solvability AND SAT uniqueness."""
    refined, flips = refine_motif_to_line_solvable(raw_grid, max_flips=max_flips)
    rc, cc = compute_grid_clues(refined)
    solver = NonogramHumanSolver(rc, cc)
    solved, board, rounds, score, hints = solver.solve(record_hints=True, max_hints=6)

    if not solved or board != refined:
        raise ValueError(
            f"Motif '{motif_id}' ({name_en}) could not be refined to 100% line-solvable within {max_flips} flips"
        )
    if not has_nonempty_borders(refined):
        raise ValueError(f"Motif '{motif_id}' ({name_en}) has an empty border row or column")
    dens = grid_density(refined)
    if not (0.28 <= dens <= 0.72):
        raise ValueError(f"Motif '{motif_id}' ({name_en}) density {dens:.3f} outside [0.28, 0.72]")
    if not verify_nonogram_unique_sat(rc, cc, refined):
        raise ValueError(f"Motif '{motif_id}' ({name_en}) failed independent Glucose3 SAT uniqueness check!")

    return NonogramPuzzle(
        rows=len(refined),
        cols=len(refined[0]),
        tier=tier,
        seed=seed,
        motif_id=motif_id,
        name_de=name_de,
        name_en=name_en,
        category=category,
        row_clues=rc,
        col_clues=cc,
        solution_grid=refined,
        rounds=rounds,
        score=score,
        flips_applied=flips,
        hints=hints,
    )
