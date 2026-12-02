"""Deterministic Loop Logic (Rundweg) Generator, Human-Rule Solver & SAT Verifier.

Guarantees:
1. Every puzzle has a single simple closed orthogonal loop (Jordan curve).
2. Every puzzle is solved end-to-end by named human deduction rules (zero blind guessing).
3. Every puzzle is independently proven to have EXACTLY ONE valid single-loop
   solution using Glucose3 SAT + subtour elimination.
"""

from __future__ import annotations

import itertools
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from pysat.solvers import Glucose3

UNKNOWN = 0
ON = 1
OFF = -1


@dataclass
class HintStep:
    rule: str
    de: str
    en: str
    highlight_cells: list[tuple[int, int]] = field(default_factory=list)
    edges_on: list[int] = field(default_factory=list)
    edges_off: list[int] = field(default_factory=list)


@dataclass
class LoopPuzzle:
    rows: int
    cols: int
    clues: list[list[Optional[int]]]
    solution_edges: list[int]  # sorted edge indices that are ON
    difficulty_score: int
    tier: int
    rule_counts: dict[str, int]
    hints: list[dict]
    seed: int

    def to_dict(self, puzzle_id: str, number: int, section_id: str) -> dict:
        return {
            "id": puzzle_id,
            "number": number,
            "section_id": section_id,
            "family": "loop",
            "rows": self.rows,
            "cols": self.cols,
            "clues": self.clues,
            "solution_edges": self.solution_edges,
            "difficulty_score": self.difficulty_score,
            "tier": self.tier,
            "rule_counts": self.rule_counts,
            "hints": self.hints,
            "seed": self.seed,
        }


class LoopGrid:
    """Topology helper for an R x C cell grid with (R+1) x (C+1) vertices."""

    def __init__(self, rows: int, cols: int) -> None:
        self.R = rows
        self.C = cols
        self.num_h = (rows + 1) * cols
        self.num_v = rows * (cols + 1)
        self.num_edges = self.num_h + self.num_v

        # Precompute cell -> 4 edges (top, right, bottom, left)
        self.cell_edges: list[list[tuple[int, int, int, int]]] = []
        for r in range(rows):
            row_list = []
            for c in range(cols):
                row_list.append((
                    self.h_edge(r, c),
                    self.v_edge(r, c + 1),
                    self.h_edge(r + 1, c),
                    self.v_edge(r, c),
                ))
            self.cell_edges.append(row_list)

        # Precompute vertex -> incident edges & edge -> 2 endpoints
        self.vertex_edges: list[list[int]] = [[] for _ in range((rows + 1) * (cols + 1))]
        self.edge_verts: list[tuple[int, int]] = [(0, 0)] * self.num_edges

        for r in range(rows + 1):
            for c in range(cols):
                e = self.h_edge(r, c)
                v1 = self.vid(r, c)
                v2 = self.vid(r, c + 1)
                self.edge_verts[e] = (v1, v2)
                self.vertex_edges[v1].append(e)
                self.vertex_edges[v2].append(e)

        for r in range(rows):
            for c in range(cols + 1):
                e = self.v_edge(r, c)
                v1 = self.vid(r, c)
                v2 = self.vid(r + 1, c)
                self.edge_verts[e] = (v1, v2)
                self.vertex_edges[v1].append(e)
                self.vertex_edges[v2].append(e)

    def h_edge(self, r: int, c: int) -> int:
        return r * self.C + c

    def v_edge(self, r: int, c: int) -> int:
        return self.num_h + r * (self.C + 1) + c

    def vid(self, r: int, c: int) -> int:
        return r * (self.C + 1) + c

    def edge_to_coords(self, e: int) -> tuple[str, int, int]:
        """Returns ('h', r, c) or ('v', r, c)."""
        if e < self.num_h:
            return ("h", e // self.C, e % self.C)
        ev = e - self.num_h
        return ("v", ev // (self.C + 1), ev % (self.C + 1))

    def cell_corner_edges(self, r: int, c: int) -> list[tuple[int, tuple[int, int], tuple[int, int]]]:
        """For each of the 4 corners of cell (r,c), return (vid, (e_in1, e_in2), (e_opp1, e_opp2))."""
        t, ri, b, le = self.cell_edges[r][c]
        return [
            (self.vid(r, c), (t, le), (b, ri)),          # top-left
            (self.vid(r, c + 1), (t, ri), (b, le)),      # top-right
            (self.vid(r + 1, c + 1), (b, ri), (t, le)),  # bottom-right
            (self.vid(r + 1, c), (b, le), (t, ri)),      # bottom-left
        ]


def _is_connected_region(inside: list[list[bool]], target: bool) -> bool:
    R, C = len(inside), len(inside[0])
    # For outside (target=False), include virtual border ring of False cells
    if not target:
        total = 0
        start = None
        for r in range(R):
            for c in range(C):
                if not inside[r][c]:
                    total += 1
                    if r == 0 or r == R - 1 or c == 0 or c == C - 1:
                        start = (r, c)
        if total == 0:
            return True
        # BFS from all border False cells simultaneously
        visited = [[False] * C for _ in range(R)]
        q: deque[tuple[int, int]] = deque()
        for r in range(R):
            for c in range(C):
                if not inside[r][c] and (r == 0 or r == R - 1 or c == 0 or c == C - 1):
                    visited[r][c] = True
                    q.append((r, c))
        seen = 0
        while q:
            r, c = q.popleft()
            seen += 1
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < R and 0 <= nc < C and not visited[nr][nc] and not inside[nr][nc]:
                    visited[nr][nc] = True
                    q.append((nr, nc))
        return seen == total

    # target == True
    total = 0
    start = None
    for r in range(R):
        for c in range(C):
            if inside[r][c]:
                total += 1
                if start is None:
                    start = (r, c)
    if total == 0 or start is None:
        return False
    visited = [[False] * C for _ in range(R)]
    visited[start[0]][start[1]] = True
    q = deque([start])
    seen = 0
    while q:
        r, c = q.popleft()
        seen += 1
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < R and 0 <= nc < C and not visited[nr][nc] and inside[nr][nc]:
                visited[nr][nc] = True
                q.append((nr, nc))
    return seen == total


def _has_checkerboard_at_cell(inside: list[list[bool]], r: int, c: int) -> bool:
    """Checks 4 vertices around cell (r,c) for illegal degree-4 pinch points."""
    R, C = len(inside), len(inside[0])

    def val(rr: int, cc: int) -> bool:
        if 0 <= rr < R and 0 <= cc < C:
            return inside[rr][cc]
        return False

    for vr in (r, r + 1):
        for vc in (c, c + 1):
            a = val(vr - 1, vc - 1)
            b = val(vr - 1, vc)
            d = val(vr, vc - 1)
            e = val(vr, vc)
            if (a and e and not b and not d) or (b and d and not a and not e):
                return True
    return False


def generate_random_loop(grid: LoopGrid, rng: random.Random) -> tuple[list[int], list[list[int]]]:
    """Generates a winding single simple closed loop using Jordan-region mutation."""
    R, C = grid.R, grid.C
    inside = [[False] * C for _ in range(R)]
    inside[rng.randrange(R)][rng.randrange(C)] = True
    inside_count = 1
    target_min = max(4, int(R * C * 0.36))
    target_max = int(R * C * 0.62)

    # First grow organically to target size with meandering bias
    for _ in range(R * C * 8):
        candidates = []
        for r in range(R):
            for c in range(C):
                adj_in = 0
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < R and 0 <= nc < C and inside[nr][nc]:
                        adj_in += 1
                if not inside[r][c] and adj_in >= 1:
                    # Prefer cells with 1 or 2 inside neighbors to create winding arms
                    weight = 3 if adj_in == 1 else (2 if adj_in == 2 else 1)
                    candidates.append((r, c, True, weight))
                elif inside[r][c] and inside_count > target_min and adj_in <= 3:
                    candidates.append((r, c, False, 1))

        if not candidates:
            break
        # Bias adding when below target_min, balanced otherwise
        if inside_count < target_min:
            add_cands = [x for x in candidates if x[2]]
            if add_cands:
                candidates = add_cands
        elif inside_count > target_max:
            rem_cands = [x for x in candidates if not x[2]]
            if rem_cands:
                candidates = rem_cands

        total_w = sum(x[3] for x in candidates)
        pick = rng.randrange(total_w)
        acc = 0
        chosen = candidates[0]
        for cand in candidates:
            acc += cand[3]
            if pick < acc:
                chosen = cand
                break

        r, c, new_val, _ = chosen
        old_val = inside[r][c]
        inside[r][c] = new_val
        if (
            not _has_checkerboard_at_cell(inside, r, c)
            and _is_connected_region(inside, True)
            and _is_connected_region(inside, False)
        ):
            inside_count += 1 if new_val else -1
        else:
            inside[r][c] = old_val

    # Extract boundary edges
    on_edges: list[int] = []
    for r in range(R + 1):
        for c in range(C):
            up = inside[r - 1][c] if r > 0 else False
            dn = inside[r][c] if r < R else False
            if up != dn:
                on_edges.append(grid.h_edge(r, c))
    for r in range(R):
        for c in range(C + 1):
            lt = inside[r][c - 1] if c > 0 else False
            rt = inside[r][c] if c < C else False
            if lt != rt:
                on_edges.append(grid.v_edge(r, c))

    on_set = set(on_edges)
    full_clues = [
        [sum(1 for e in grid.cell_edges[r][c] if e in on_set) for c in range(C)]
        for r in range(R)
    ]
    return sorted(on_edges), full_clues


def _extract_loops(grid: LoopGrid, on_edges: set[int]) -> list[list[int]]:
    """Extracts connected edge components (cycles/paths) from ON edges."""
    adj: dict[int, list[tuple[int, int]]] = {}
    for e in on_edges:
        u, v = grid.edge_verts[e]
        adj.setdefault(u, []).append((v, e))
        adj.setdefault(v, []).append((u, e))

    visited_edges: set[int] = set()
    components: list[list[int]] = []
    for e in on_edges:
        if e in visited_edges:
            continue
        comp: list[int] = []
        q = deque([e])
        visited_edges.add(e)
        while q:
            cur = q.popleft()
            comp.append(cur)
            u, v = grid.edge_verts[cur]
            for node in (u, v):
                for _, ne in adj.get(node, ()):
                    if ne not in visited_edges:
                        visited_edges.add(ne)
                        q.append(ne)
        components.append(comp)
    return components


def _is_valid_single_loop(grid: LoopGrid, clues: list[list[Optional[int]]], state: list[int]) -> bool:
    on_edges = {e for e, s in enumerate(state) if s == ON}
    if not on_edges:
        return False
    # Check vertex degrees
    deg: dict[int, int] = {}
    for e in on_edges:
        u, v = grid.edge_verts[e]
        deg[u] = deg.get(u, 0) + 1
        deg[v] = deg.get(v, 0) + 1
    if any(d != 2 for d in deg.values()):
        return False
    # Check single connected component
    comps = _extract_loops(grid, on_edges)
    if len(comps) != 1:
        return False
    # Check all clues
    for r in range(grid.R):
        for c in range(grid.C):
            cl = clues[r][c]
            if cl is not None:
                if sum(1 for e in grid.cell_edges[r][c] if e in on_edges) != cl:
                    return False
    return True


class LoopHumanSolver:
    """Deterministic rule-based human solver for Loop Logic puzzles."""

    def __init__(self, grid: LoopGrid, clues: list[list[Optional[int]]]) -> None:
        self.grid = grid
        self.clues = clues

    def _propagate_tier1_tier2(
        self,
        state: list[int],
        rule_counts: dict[str, int],
        record_hints: bool = False,
        hints: Optional[list[HintStep]] = None,
    ) -> tuple[bool, bool]:
        """Runs Tier 1 and Tier 2 deterministic human rules until fixpoint.

        Returns (ok, solved). ok=False means a logical contradiction was hit.
        """
        R, C = self.grid.R, self.grid.C
        cell_edges = self.grid.cell_edges
        vertex_edges = self.grid.vertex_edges
        clues = self.clues

        def set_edge(e: int, val: int) -> bool:
            cur = state[e]
            if cur == val:
                return True
            if cur != UNKNOWN:
                return False
            state[e] = val
            return True

        # Initial static Tier 1 + Tier 2 pattern seed (zero cells, adjacent 3-3, diag 3-3)
        for r in range(R):
            for c in range(C):
                cl = clues[r][c]
                if cl == 0:
                    changed = []
                    for e in cell_edges[r][c]:
                        if state[e] == UNKNOWN:
                            if not set_edge(e, OFF):
                                return False, False
                            changed.append(e)
                        elif state[e] == ON:
                            return False, False
                    if changed:
                        rule_counts["zero_cell"] = rule_counts.get("zero_cell", 0) + 1
                        if record_hints and hints is not None and len(hints) < 8:
                            hints.append(HintStep(
                                rule="zero_cell",
                                de=f"Feld ({r+1}, {c+1}) zeigt 0: Alle vier Kanten bleiben leer.",
                                en=f"Cell ({r+1}, {c+1}) is 0: mark all four surrounding edges empty.",
                                highlight_cells=[(r, c)],
                                edges_off=changed,
                            ))

        # Static 3-3 adjacent & diagonal 3-3 patterns (100% mathematically sound)
        for r in range(R):
            for c in range(C):
                if clues[r][c] != 3:
                    continue
                # Horizontal adjacent 3-3
                if c + 1 < C and clues[r][c + 1] == 3:
                    t1, r1, b1, l1 = cell_edges[r][c]
                    t2, r2, b2, l2 = cell_edges[r][c + 1]
                    # r1 == l2 is shared; l1, r1, r2 must be ON; vertical extensions at top/bot of shared edge OFF
                    on_list = [l1, r1, r2]
                    off_list = []
                    if r > 0:
                        off_list.append(self.grid.v_edge(r - 1, c + 1))
                    if r + 1 < R:
                        off_list.append(self.grid.v_edge(r + 1, c + 1))
                    ch_on, ch_off = [], []
                    for e in on_list:
                        if state[e] == UNKNOWN:
                            if not set_edge(e, ON):
                                return False, False
                            ch_on.append(e)
                        elif state[e] == OFF:
                            return False, False
                    for e in off_list:
                        if state[e] == UNKNOWN:
                            if not set_edge(e, OFF):
                                return False, False
                            ch_off.append(e)
                        elif state[e] == ON:
                            return False, False
                    if ch_on or ch_off:
                        rule_counts["adj_3_3"] = rule_counts.get("adj_3_3", 0) + 1
                        if record_hints and hints is not None and len(hints) < 8:
                            hints.append(HintStep(
                                rule="adj_3_3",
                                de=f"Benachbarte 3–3 bei ({r+1},{c+1})–({r+1},{c+2}): Die drei parallelen Kanten sind sicher Linien.",
                                en=f"Adjacent 3–3 pair at ({r+1},{c+1})–({r+1},{c+2}): all three parallel edges must be lines.",
                                highlight_cells=[(r, c), (r, c + 1)],
                                edges_on=ch_on,
                                edges_off=ch_off,
                            ))
                # Vertical adjacent 3-3
                if r + 1 < R and clues[r + 1][c] == 3:
                    t1, r1, b1, l1 = cell_edges[r][c]
                    t2, r2, b2, l2 = cell_edges[r + 1][c]
                    on_list = [t1, b1, b2]
                    off_list = []
                    if c > 0:
                        off_list.append(self.grid.h_edge(r + 1, c - 1))
                    if c + 1 < C:
                        off_list.append(self.grid.h_edge(r + 1, c + 1))
                    ch_on, ch_off = [], []
                    for e in on_list:
                        if state[e] == UNKNOWN:
                            if not set_edge(e, ON):
                                return False, False
                            ch_on.append(e)
                        elif state[e] == OFF:
                            return False, False
                    for e in off_list:
                        if state[e] == UNKNOWN:
                            if not set_edge(e, OFF):
                                return False, False
                            ch_off.append(e)
                        elif state[e] == ON:
                            return False, False
                    if ch_on or ch_off:
                        rule_counts["adj_3_3"] = rule_counts.get("adj_3_3", 0) + 1
                        if record_hints and hints is not None and len(hints) < 8:
                            hints.append(HintStep(
                                rule="adj_3_3",
                                de=f"Benachbarte 3–3 bei ({r+1},{c+1})–({r+2},{c+1}): Die drei waagerechten Kanten sind Linien.",
                                en=f"Adjacent 3–3 pair at ({r+1},{c+1})–({r+2},{c+1}): all three horizontal edges must be lines.",
                                highlight_cells=[(r, c), (r + 1, c)],
                                edges_on=ch_on,
                                edges_off=ch_off,
                            ))
                # Diagonal 3-3 (down-right & down-left)
                for dc in (1, -1):
                    nr, nc = r + 1, c + dc
                    if 0 <= nr < R and 0 <= nc < C and clues[nr][nc] == 3:
                        t1, r1, b1, l1 = cell_edges[r][c]
                        t2, r2, b2, l2 = cell_edges[nr][nc]
                        if dc == 1:
                            on_list = [t1, l1, b2, r2]
                        else:
                            on_list = [t1, r1, b2, l2]
                        ch_on = []
                        for e in on_list:
                            if state[e] == UNKNOWN:
                                if not set_edge(e, ON):
                                    return False, False
                                ch_on.append(e)
                            elif state[e] == OFF:
                                return False, False
                        if ch_on:
                            rule_counts["diag_3_3"] = rule_counts.get("diag_3_3", 0) + 1
                            if record_hints and hints is not None and len(hints) < 8:
                                hints.append(HintStep(
                                    rule="diag_3_3",
                                    de=f"Diagonale 3–3 bei ({r+1},{c+1}) und ({nr+1},{nc+1}): Die äußeren Eckkanten müssen Linien sein.",
                                    en=f"Diagonal 3–3 pair at ({r+1},{c+1}) & ({nr+1},{nc+1}): their outer corner edges must be lines.",
                                    highlight_cells=[(r, c), (nr, nc)],
                                    edges_on=ch_on,
                                ))

        # Iterative fixpoint loop
        while True:
            progress = False

            # --- TIER 1A: Cell clue completion ---
            for r in range(R):
                for c in range(C):
                    cl = clues[r][c]
                    if cl is None:
                        continue
                    edges = cell_edges[r][c]
                    on_c = 0
                    unk = []
                    for e in edges:
                        s = state[e]
                        if s == ON:
                            on_c += 1
                        elif s == UNKNOWN:
                            unk.append(e)
                    if on_c > cl or on_c + len(unk) < cl:
                        return False, False
                    if unk:
                        if on_c == cl:
                            for e in unk:
                                state[e] = OFF
                            rule_counts["cell_sat"] = rule_counts.get("cell_sat", 0) + 1
                            if record_hints and hints is not None and len(hints) < 8:
                                hints.append(HintStep(
                                    rule="cell_sat",
                                    de=f"Feld ({r+1},{c+1}) hat bereits {cl} Linien: Übrige Kanten ausschließen.",
                                    en=f"Cell ({r+1},{c+1}) already has {cl} line(s): mark remaining edges empty.",
                                    highlight_cells=[(r, c)],
                                    edges_off=list(unk),
                                ))
                            progress = True
                        elif on_c + len(unk) == cl:
                            for e in unk:
                                state[e] = ON
                            rule_counts["cell_sat"] = rule_counts.get("cell_sat", 0) + 1
                            if record_hints and hints is not None and len(hints) < 8:
                                hints.append(HintStep(
                                    rule="cell_sat",
                                    de=f"Feld ({r+1},{c+1}) braucht noch genau {len(unk)} Kante(n): Alle offenen Kanten sind Linien.",
                                    en=f"Cell ({r+1},{c+1}) needs exactly {len(unk)} more line(s): draw all remaining edges.",
                                    highlight_cells=[(r, c)],
                                    edges_on=list(unk),
                                ))
                            progress = True

            # --- TIER 1B: Vertex degree (0 or 2) ---
            for v, vedges in enumerate(vertex_edges):
                on_c = 0
                unk = []
                for e in vedges:
                    s = state[e]
                    if s == ON:
                        on_c += 1
                    elif s == UNKNOWN:
                        unk.append(e)
                if on_c > 2 or (on_c == 1 and not unk):
                    return False, False
                if unk:
                    if on_c == 2:
                        for e in unk:
                            state[e] = OFF
                        rule_counts["vertex_deg"] = rule_counts.get("vertex_deg", 0) + 1
                        progress = True
                    elif on_c == 1 and len(unk) == 1:
                        state[unk[0]] = ON
                        rule_counts["vertex_deg"] = rule_counts.get("vertex_deg", 0) + 1
                        progress = True
                    elif on_c == 0 and len(unk) == 1:
                        state[unk[0]] = OFF
                        rule_counts["vertex_deg"] = rule_counts.get("vertex_deg", 0) + 1
                        progress = True

            if progress:
                continue

            # --- TIER 1C: Premature short-loop prevention ---
            # Build ON path endpoints
            on_adj: dict[int, list[int]] = {}
            on_count_total = 0
            for e, s in enumerate(state):
                if s == ON:
                    on_count_total += 1
                    u, v = self.grid.edge_verts[e]
                    on_adj.setdefault(u, []).append(v)
                    on_adj.setdefault(v, []).append(u)

            # Check if a closed cycle already exists prematurely
            visited_v: set[int] = set()
            comp_id: dict[int, int] = {}
            cid = 0
            for v in on_adj:
                if v in visited_v:
                    continue
                q = deque([v])
                visited_v.add(v)
                comp_nodes = []
                while q:
                    cur = q.popleft()
                    comp_id[cur] = cid
                    comp_nodes.append(cur)
                    for nb in on_adj[cur]:
                        if nb not in visited_v:
                            visited_v.add(nb)
                            q.append(nb)
                # Is this component already a closed cycle?
                if all(len(on_adj[n]) == 2 for n in comp_nodes):
                    # Valid ONLY if it is the entire complete valid solution!
                    if _is_valid_single_loop(self.grid, clues, state):
                        # Mark all remaining UNKNOWN edges OFF
                        for e in range(self.grid.num_edges):
                            if state[e] == UNKNOWN:
                                state[e] = OFF
                        return True, True
                    return False, False
                cid += 1

            # Forbid any UNKNOWN edge that closes a premature loop
            for e, s in enumerate(state):
                if s != UNKNOWN:
                    continue
                u, v = self.grid.edge_verts[e]
                if u in comp_id and v in comp_id and comp_id[u] == comp_id[v]:
                    # Closing e creates a loop! Only legal if it completes the full puzzle.
                    state[e] = ON
                    valid_done = _is_valid_single_loop(self.grid, clues, state)
                    state[e] = UNKNOWN
                    if not valid_done:
                        state[e] = OFF
                        rule_counts["no_short_loop"] = rule_counts.get("no_short_loop", 0) + 1
                        if record_hints and hints is not None and len(hints) < 8:
                            hints.append(HintStep(
                                rule="no_short_loop",
                                de="Kurzschluss-Regel: Diese Kante würde eine zu kleine, getrennte Schleife schließen.",
                                en="No short loops: drawing this edge would prematurely close an illegal mini-loop.",
                                edges_off=[e],
                            ))
                        progress = True

            if progress:
                continue

            # --- TIER 2: Corner & Vertex-Entry Parity Rules (100% sound human rules) ---
            for r in range(R):
                for c in range(C):
                    cl = clues[r][c]
                    if cl not in (1, 2, 3):
                        continue
                    for vid, (e1, e2), (o1, o2) in self.grid.cell_corner_edges(r, c):
                        out_edges = [e for e in vertex_edges[vid] if e != e1 and e != e2]
                        out_on = sum(1 for e in out_edges if state[e] == ON)
                        out_unk = [e for e in out_edges if state[e] == UNKNOWN]

                        # Case B: All outside edges at vid are OFF -> e1 and e2 must match (both ON or both OFF)
                        if out_on == 0 and len(out_unk) == 0:
                            if cl == 3:
                                ch = []
                                for e in (e1, e2):
                                    if state[e] == OFF:
                                        return False, False
                                    if state[e] == UNKNOWN:
                                        state[e] = ON
                                        ch.append(e)
                                if ch:
                                    rule_counts["corner_3"] = rule_counts.get("corner_3", 0) + 1
                                    if record_hints and hints is not None and len(hints) < 8:
                                        hints.append(HintStep(
                                            rule="corner_3",
                                            de=f"Ecken-3 bei Feld ({r+1},{c+1}): Da von außen keine Linie eintritt, sind beide Eckkanten der 3 sicher Linien.",
                                            en=f"Corner 3 at cell ({r+1},{c+1}): with outside edges blocked, both corner edges of the 3 must be lines.",
                                            highlight_cells=[(r, c)],
                                            edges_on=ch,
                                        ))
                                    progress = True
                            elif cl == 1:
                                ch = []
                                for e in (e1, e2):
                                    if state[e] == ON:
                                        return False, False
                                    if state[e] == UNKNOWN:
                                        state[e] = OFF
                                        ch.append(e)
                                if ch:
                                    rule_counts["corner_1"] = rule_counts.get("corner_1", 0) + 1
                                    if record_hints and hints is not None and len(hints) < 8:
                                        hints.append(HintStep(
                                            rule="corner_1",
                                            de=f"Ecken-1 bei Feld ({r+1},{c+1}): Beide Eckkanten müssten gleichzeitig aktiv sein – bei einer 1 unmöglich, also leer.",
                                            en=f"Corner 1 at cell ({r+1},{c+1}): both corner edges would have to turn together, impossible for a 1—mark both empty.",
                                            highlight_cells=[(r, c)],
                                            edges_off=ch,
                                        ))
                                    progress = True
                            elif cl == 2:
                                # e1 == e2 => o1 == o2. Look at opposite corner vertex!
                                opp_v = None
                                for ov, pair, _ in self.grid.cell_corner_edges(r, c):
                                    if set(pair) == {o1, o2}:
                                        opp_v = ov
                                        break
                                if opp_v is not None:
                                    opp_out = [e for e in vertex_edges[opp_v] if e != o1 and e != o2]
                                    opp_on = sum(1 for e in opp_out if state[e] == ON)
                                    opp_unk = [e for e in opp_out if state[e] == UNKNOWN]
                                    if opp_on == 1 and len(opp_unk) == 1:
                                        # o1 + o2 is even (0 or 2), so opp_out must also be even -> opp_unk must be ON!
                                        state[opp_unk[0]] = ON
                                        rule_counts["corner_2_parity"] = rule_counts.get("corner_2_parity", 0) + 1
                                        progress = True

                        # Case A: Exactly 1 line enters vid from outside (out_on==1, out_unk==0) -> e1 + e2 == 1
                        if out_on == 1 and len(out_unk) == 0:
                            if cl == 3:
                                ch = []
                                for e in (o1, o2):
                                    if state[e] == OFF:
                                        return False, False
                                    if state[e] == UNKNOWN:
                                        state[e] = ON
                                        ch.append(e)
                                if ch:
                                    rule_counts["entry_3"] = rule_counts.get("entry_3", 0) + 1
                                    if record_hints and hints is not None and len(hints) < 8:
                                        hints.append(HintStep(
                                            rule="entry_3",
                                            de=f"Linie trifft auf 3 bei ({r+1},{c+1}): Die zwei gegenüberliegenden Kanten der 3 müssen beide Linien sein.",
                                            en=f"Line enters 3 at ({r+1},{c+1}): the two opposite edges of the 3 must both be lines.",
                                            highlight_cells=[(r, c)],
                                            edges_on=ch,
                                        ))
                                    progress = True
                            elif cl == 1:
                                ch = []
                                for e in (o1, o2):
                                    if state[e] == ON:
                                        return False, False
                                    if state[e] == UNKNOWN:
                                        state[e] = OFF
                                        ch.append(e)
                                if ch:
                                    rule_counts["entry_1"] = rule_counts.get("entry_1", 0) + 1
                                    if record_hints and hints is not None and len(hints) < 8:
                                        hints.append(HintStep(
                                            rule="entry_1",
                                            de=f"Linie trifft auf 1 bei ({r+1},{c+1}): Da sie die 1 erfüllt, bleiben die beiden gegenüberliegenden Kanten leer.",
                                            en=f"Line enters 1 at ({r+1},{c+1}): it uses up the 1, so the two opposite edges must be empty.",
                                            highlight_cells=[(r, c)],
                                            edges_off=ch,
                                        ))
                                    progress = True

                        # Case C: For a 3-cell, e1 + e2 >= 1 always.
                        # If out_on == 1 and len(out_unk) == 1, out_unk CANNOT be ON (would make e1=e2=OFF).
                        if cl == 3 and out_on == 1 and len(out_unk) == 1:
                            state[out_unk[0]] = OFF
                            rule_counts["exit_3_block"] = rule_counts.get("exit_3_block", 0) + 1
                            progress = True

                        # Case D: If o1 and o2 are BOTH ON on a 1-cell -> impossible; if one is ON -> handled by Tier 1.
                        # If o1 and o2 are BOTH ON on a 3-cell -> e1 + e2 == 1 -> at vid, out_edges must sum to 1!
                        if cl == 3 and state[o1] == ON and state[o2] == ON:
                            if out_on == 1 and out_unk:
                                for e in out_unk:
                                    state[e] = OFF
                                rule_counts["exit_3_deg"] = rule_counts.get("exit_3_deg", 0) + 1
                                progress = True
                            elif out_on == 0 and len(out_unk) == 1:
                                state[out_unk[0]] = ON
                                rule_counts["exit_3_deg"] = rule_counts.get("exit_3_deg", 0) + 1
                                progress = True

                        # Case E: For a 2-cell, if o1 and o2 are BOTH ON -> Tier 1 handles;
                        # if o1 is ON and o2 is OFF (or vice versa) -> e1 + e2 == 1 -> out_edges must sum to 1!
                        if cl == 2 and (
                            (state[o1] == ON and state[o2] == OFF)
                            or (state[o1] == OFF and state[o2] == ON)
                        ):
                            if out_on == 1 and out_unk:
                                for e in out_unk:
                                    state[e] = OFF
                                rule_counts["parity_2_exit"] = rule_counts.get("parity_2_exit", 0) + 1
                                progress = True
                            elif out_on == 0 and len(out_unk) == 1:
                                state[out_unk[0]] = ON
                                rule_counts["parity_2_exit"] = rule_counts.get("parity_2_exit", 0) + 1
                                progress = True

            if progress:
                continue
            break

        solved = _is_valid_single_loop(self.grid, clues, state)
        if solved:
            for e in range(self.grid.num_edges):
                if state[e] == UNKNOWN:
                    state[e] = OFF
        return True, solved

    def solve(self, allow_tier3: bool = False, record_hints: bool = False) -> tuple[bool, list[int], int, dict[str, int], list[HintStep]]:
        """Solves using Tier 1+2 (and optionally 1-step Tier 3 contradiction for Expert).

        Returns (solved, state, difficulty_score, rule_counts, hints).
        """
        state = [UNKNOWN] * self.grid.num_edges
        rule_counts: dict[str, int] = {}
        hints: list[HintStep] = []

        ok, solved = self._propagate_tier1_tier2(state, rule_counts, record_hints=record_hints, hints=hints)
        if not ok:
            return False, state, 0, rule_counts, hints

        if not solved and allow_tier3:
            # Shallow 1-step contradiction deduction on active frontier edges only (no recursion!)
            for _ in range(10):
                made_step = False
                # Build active vertices (touching an ON edge or clued cell)
                active_edges = []
                for e, s in enumerate(state):
                    if s != UNKNOWN:
                        continue
                    u, v = self.grid.edge_verts[e]
                    if any(state[ne] == ON for ne in self.grid.vertex_edges[u]) or any(
                        state[ne] == ON for ne in self.grid.vertex_edges[v]
                    ):
                        active_edges.append(e)
                if not active_edges:
                    active_edges = [e for e, s in enumerate(state) if s == UNKNOWN][:32]

                for e in active_edges[:40]:
                    # Test ON
                    s_try = state.copy()
                    s_try[e] = ON
                    ok_on, _ = self._propagate_tier1_tier2(s_try, {})
                    if not ok_on:
                        state[e] = OFF
                        rule_counts["tier3_deduction"] = rule_counts.get("tier3_deduction", 0) + 1
                        if record_hints and len(hints) < 8:
                            hints.append(HintStep(
                                rule="tier3_deduction",
                                de="Experten-Deduktion: Wäre diese Kante eine Linie, entsteht sofort ein logischer Widerspruch.",
                                en="Expert deduction: assuming this edge is drawn leads directly to a logical contradiction.",
                                edges_off=[e],
                            ))
                        ok, solved = self._propagate_tier1_tier2(state, rule_counts, record_hints=record_hints, hints=hints)
                        if not ok:
                            return False, state, 0, rule_counts, hints
                        made_step = True
                        break
                    # Test OFF
                    s_try2 = state.copy()
                    s_try2[e] = OFF
                    ok_off, _ = self._propagate_tier1_tier2(s_try2, {})
                    if not ok_off:
                        state[e] = ON
                        rule_counts["tier3_deduction"] = rule_counts.get("tier3_deduction", 0) + 1
                        if record_hints and len(hints) < 8:
                            hints.append(HintStep(
                                rule="tier3_deduction",
                                de="Experten-Deduktion: Ohne diese Kante entsteht ein direkter Widerspruch – sie muss eine Linie sein.",
                                en="Expert deduction: excluding this edge forces a contradiction—it must be drawn.",
                                edges_on=[e],
                            ))
                        ok, solved = self._propagate_tier1_tier2(state, rule_counts, record_hints=record_hints, hints=hints)
                        if not ok:
                            return False, state, 0, rule_counts, hints
                        made_step = True
                        break
                if solved or not made_step:
                    break

        # Compute transparent human difficulty score
        weights = {
            "zero_cell": 1,
            "cell_sat": 1,
            "vertex_deg": 0,
            "no_short_loop": 4,
            "adj_3_3": 2,
            "diag_3_3": 3,
            "corner_3": 3,
            "corner_1": 3,
            "corner_2_parity": 5,
            "entry_3": 4,
            "entry_1": 4,
            "exit_3_block": 5,
            "exit_3_deg": 4,
            "parity_2_exit": 5,
            "tier3_deduction": 14,
        }
        score = sum(cnt * weights.get(k, 2) for k, cnt in rule_counts.items())
        return solved, state, score, rule_counts, hints


def verify_unique_sat(grid: LoopGrid, clues: list[list[Optional[int]]], target_edges: list[int]) -> bool:
    """Independent Glucose3 SAT proof that EXACTLY ONE valid single-loop solution exists."""
    target_set = set(target_edges)
    clauses: list[list[int]] = []

    def v_lit(e: int) -> int:
        return e + 1  # 1-indexed SAT variables

    # 1. Vertex degree constraints: degree must be 0 or 2 (forbid 1, 3, 4)
    for vedges in grid.vertex_edges:
        k = len(vedges)
        lits = [v_lit(e) for e in vedges]
        # Forbid exact sum == 1
        for i in range(k):
            clauses.append([(-lits[j] if j == i else lits[j]) for j in range(k)])
        # Forbid exact sum == 3
        if k >= 3:
            for comb in itertools.combinations(range(k), 3):
                cset = set(comb)
                clauses.append([(-lits[j] if j in cset else lits[j]) for j in range(k)])
        # Forbid exact sum == 4
        if k == 4:
            clauses.append([-l for l in lits])

    # 2. Cell clue constraints (exact count over 4 edges)
    for r in range(grid.R):
        for c in range(grid.C):
            cl = clues[r][c]
            if cl is None:
                continue
            lits = [v_lit(e) for e in grid.cell_edges[r][c]]
            # At most cl: for every subset of size cl+1, not all true
            for comb in itertools.combinations(lits, cl + 1):
                clauses.append([-x for x in comb])
            # At least cl: for every subset of size 4-cl+1, at least one true
            for comb in itertools.combinations(lits, 4 - cl + 1):
                clauses.append(list(comb))

    # 3. Non-empty loop (at least one edge ON)
    clauses.append([v_lit(e) for e in range(grid.num_edges)])

    with Glucose3(bootstrap_with=clauses) as solver:
        # First confirm target solution is valid under SAT clauses
        assumps = [v_lit(e) if e in target_set else -v_lit(e) for e in range(grid.num_edges)]
        if not solver.solve(assumptions=assumps):
            return False

        # Block target solution and search for any second valid single-loop solution
        solver.add_clause([-v_lit(e) if e in target_set else v_lit(e) for e in range(grid.num_edges)])

        for _ in range(40):
            if not solver.solve():
                return True  # UNSAT -> mathematically proven unique!
            model = solver.get_model()
            on_edges = {e for e in range(grid.num_edges) if model[e] > 0}
            comps = _extract_loops(grid, on_edges)
            if len(comps) == 1:
                return False  # Found a genuine second valid single loop!
            # Multiple disconnected loops -> forbid the smallest subtour & continue
            smallest = min(comps, key=len)
            solver.add_clause([-v_lit(e) for e in smallest])

        return False  # Safety bailout -> treat as non-unique


def generate_loop_puzzle(
    rows: int,
    cols: int,
    tier: int,
    seed: int,
    min_score: int = 10,
    max_score: int = 300,
) -> LoopPuzzle:
    """Generates one verified, difficulty-calibrated Loop Logic puzzle."""
    rng = random.Random(seed)
    grid = LoopGrid(rows, cols)
    allow_tier3 = tier >= 3

    for attempt in range(120):
        sub_seed = rng.randrange(1, 10**9)
        sub_rng = random.Random(sub_seed)
        sol_edges, full_clues = generate_random_loop(grid, sub_rng)

        # Require rich loop length (>= 45% of max perimeter aesthetic)
        if len(sol_edges) < (rows + cols) * 2 - 2:
            continue

        # Stage 1: Fast carving with pure Tier 1+2 rules
        clues: list[list[Optional[int]]] = [[full_clues[r][c] for c in range(cols)] for r in range(rows)]
        positions = [(r, c) for r in range(rows) for c in range(cols)]
        sub_rng.shuffle(positions)

        # Target clue density by tier (higher clue count for Tier 1 -> gentler; sparse for Tier 2/3)
        min_clues = int(rows * cols * (0.44 if tier == 1 else 0.32 if tier == 2 else 0.24))
        remaining = rows * cols

        for r, c in positions:
            if remaining <= min_clues:
                break
            saved = clues[r][c]
            clues[r][c] = None
            solver = LoopHumanSolver(grid, clues)
            solved, st, _, _, _ = solver.solve(allow_tier3=False, record_hints=False)
            if solved and sorted(e for e, v in enumerate(st) if v == ON) == sol_edges:
                remaining -= 1
            else:
                clues[r][c] = saved

        # Stage 2 (Expert Tier 3 only): Carve up to 4 additional clues requiring Tier 3 deduction
        if allow_tier3:
            kept = [(r, c) for r in range(rows) for c in range(cols) if clues[r][c] is not None]
            sub_rng.shuffle(kept)
            extra_removed = 0
            for r, c in kept[:12]:
                if extra_removed >= 4 or remaining <= min_clues:
                    break
                saved = clues[r][c]
                clues[r][c] = None
                solver = LoopHumanSolver(grid, clues)
                solved, st, _, _, _ = solver.solve(allow_tier3=True, record_hints=False)
                if solved and sorted(e for e, v in enumerate(st) if v == ON) == sol_edges:
                    remaining -= 1
                    extra_removed += 1
                else:
                    clues[r][c] = saved

        # Final solve with full hint trace
        final_solver = LoopHumanSolver(grid, clues)
        solved, st, score, rule_counts, hints = final_solver.solve(allow_tier3=allow_tier3, record_hints=True)
        if not solved:
            continue
        if sorted(e for e, v in enumerate(st) if v == ON) != sol_edges:
            continue

        # Enforce tier quality: Tier 2+ should use at least some Tier 2 rules; Tier 3 should be truly challenging
        t2_used = sum(
            rule_counts.get(k, 0)
            for k in ("adj_3_3", "diag_3_3", "corner_3", "corner_1", "corner_2_parity", "entry_3", "entry_1", "no_short_loop")
        )
        if tier >= 2 and t2_used < 2:
            continue
        if score < min_score or score > max_score:
            continue

        # Independent Glucose3 SAT proof of exact uniqueness!
        if not verify_unique_sat(grid, clues, sol_edges):
            continue

        hint_dicts = [
            {
                "rule": h.rule,
                "de": h.de,
                "en": h.en,
                "cells": h.highlight_cells,
                "edges_on": h.edges_on,
                "edges_off": h.edges_off,
            }
            for h in hints
        ]
        return LoopPuzzle(
            rows=rows,
            cols=cols,
            clues=clues,
            solution_edges=sol_edges,
            difficulty_score=score,
            tier=tier,
            rule_counts=rule_counts,
            hints=hint_dicts,
            seed=sub_seed,
        )

    raise RuntimeError(f"Failed to generate Loop puzzle ({rows}x{cols}, tier={tier}, seed={seed})")
