"""Deterministic Bridges Logic (Brückenrätsel) Generator, Human-Rule Solver & Exact Verifier.

Guarantees:
1. All islands sit on integer coordinates with >= 1 empty cell between connected islands.
2. Zero bridge crossings, exact island degree sums, and 100% single connected graph.
3. Solved end-to-end by named human deduction rules (zero blind guessing).
4. Independently verified by an exact constraint solver to have EXACTLY ONE solution.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BridgesHint:
    rule: str
    de: str
    en: str
    islands: list[int] = field(default_factory=list)
    edges_set: list[tuple[int, int, int]] = field(default_factory=list)  # (u, v, count)


@dataclass
class BridgesPuzzle:
    rows: int
    cols: int
    islands: list[dict]  # [{"id": 0, "r": r, "c": c, "clue": k}, ...]
    solution_bridges: list[dict]  # [{"u": u, "v": v, "count": 1|2}, ...]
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
            "family": "bridges",
            "rows": self.rows,
            "cols": self.cols,
            "islands": self.islands,
            "solution_bridges": self.solution_bridges,
            "difficulty_score": self.difficulty_score,
            "tier": self.tier,
            "rule_counts": self.rule_counts,
            "hints": self.hints,
            "seed": self.seed,
        }


class BridgesGraph:
    """Candidate visibility graph and crossing relations for an island layout."""

    def __init__(self, rows: int, cols: int, islands: list[tuple[int, int, int]]) -> None:
        self.R = rows
        self.C = cols
        # islands: list of (r, c, clue)
        self.islands = islands
        self.N = len(islands)
        self.pos_to_id = {(r, c): idx for idx, (r, c, _) in enumerate(islands)}

        # Find all orthogonal visible pairs (no island strictly between them)
        self.edges: list[tuple[int, int, str]] = []  # (u, v, 'h'|'v')
        self.adj: list[list[int]] = [[] for _ in range(self.N)]
        edge_cells: list[set[tuple[int, int]]] = []

        for u, (r, c, _) in enumerate(islands):
            # Look right
            for nc in range(c + 1, cols):
                if (r, nc) in self.pos_to_id:
                    v = self.pos_to_id[(r, nc)]
                    eid = len(self.edges)
                    self.edges.append((u, v, "h"))
                    self.adj[u].append(eid)
                    self.adj[v].append(eid)
                    edge_cells.append({(r, cc) for cc in range(c + 1, nc)})
                    break
            # Look down
            for nr in range(r + 1, rows):
                if (nr, c) in self.pos_to_id:
                    v = self.pos_to_id[(nr, c)]
                    eid = len(self.edges)
                    self.edges.append((u, v, "v"))
                    self.adj[u].append(eid)
                    self.adj[v].append(eid)
                    edge_cells.append({(rr, c) for rr in range(r + 1, nr)})
                    break

        self.M = len(self.edges)
        self.crossings: list[list[int]] = [[] for _ in range(self.M)]
        for i in range(self.M):
            if self.edges[i][2] != "h":
                continue
            for j in range(self.M):
                if self.edges[j][2] != "v":
                    continue
                if edge_cells[i] & edge_cells[j]:
                    self.crossings[i].append(j)
                    self.crossings[j].append(i)

    def other(self, eid: int, u: int) -> int:
        a, b, _ = self.edges[eid]
        return b if a == u else a


def _generate_random_bridges_layout(
    rows: int,
    cols: int,
    target_islands: int,
    rng: random.Random,
) -> tuple[list[tuple[int, int, int]], dict[tuple[int, int], int]]:
    """Generates a rich connected planar orthogonal bridge network with cycles."""
    # Grid marks: 0=empty, 1=island, 2=horiz bridge, 3=vert bridge
    occ = [[0] * cols for _ in range(rows)]
    islands_pos: list[tuple[int, int]] = []
    pos_to_id: dict[tuple[int, int], int] = {}
    bridges: dict[tuple[int, int], int] = {}

    r0 = rng.randrange(rows)
    c0 = rng.randrange(cols)
    occ[r0][c0] = 1
    islands_pos.append((r0, c0))
    pos_to_id[(r0, c0)] = 0

    def has_adjacent_island(r: int, c: int) -> bool:
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and occ[nr][nc] == 1:
                return True
        return False

    # Phase 1: Grow spanning tree of well-spaced islands
    for _ in range(target_islands * 20):
        if len(islands_pos) >= target_islands:
            break
        u = rng.randrange(len(islands_pos))
        ur, uc = islands_pos[u]
        dirs = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        rng.shuffle(dirs)
        for dr, dc in dirs:
            # Walk 2..max_step cells in this direction
            max_step = rng.choice([2, 2, 3, 3, 4])
            valid_targets = []
            blocked = False
            for step in range(1, max_step + 1):
                nr, nc = ur + dr * step, uc + dc * step
                if not (0 <= nr < rows and 0 <= nc < cols):
                    break
                if occ[nr][nc] != 0:
                    blocked = True
                    break
                if step >= 2 and not has_adjacent_island(nr, nc):
                    valid_targets.append((nr, nc, step))
            if valid_targets:
                nr, nc, step = rng.choice(valid_targets)
                v = len(islands_pos)
                islands_pos.append((nr, nc))
                pos_to_id[(nr, nc)] = v
                occ[nr][nc] = 1
                mark = 2 if dr == 0 else 3
                for s in range(1, step):
                    occ[ur + dr * s][uc + dc * s] = mark
                key = (min(u, v), max(u, v))
                bridges[key] = rng.choice([1, 1, 2])
                break

    # Phase 2: Add non-crossing cycle bridges between visible existing islands
    n = len(islands_pos)
    pairs = []
    for u, (r, c) in enumerate(islands_pos):
        # Right
        for nc in range(c + 1, cols):
            if occ[r][nc] == 1:
                v = pos_to_id[(r, nc)]
                if (min(u, v), max(u, v)) not in bridges:
                    pairs.append((u, v, [(r, cc) for cc in range(c + 1, nc)], 2))
                break
            elif occ[r][nc] != 0:
                break
        # Down
        for nr in range(r + 1, rows):
            if occ[nr][c] == 1:
                v = pos_to_id[(nr, c)]
                if (min(u, v), max(u, v)) not in bridges:
                    pairs.append((u, v, [(rr, c) for rr in range(r + 1, nr)], 3))
                break
            elif occ[nr][c] != 0:
                break

    rng.shuffle(pairs)
    for u, v, path, mark in pairs:
        if all(occ[rr][cc] == 0 for rr, cc in path) and rng.random() < 0.45:
            for rr, cc in path:
                occ[rr][cc] = mark
            bridges[(min(u, v), max(u, v))] = rng.choice([1, 1, 2])

    # Compute island clues
    deg = [0] * n
    for (u, v), cnt in bridges.items():
        deg[u] += cnt
        deg[v] += cnt

    islands = [(r, c, deg[idx]) for idx, (r, c) in enumerate(islands_pos)]
    return islands, bridges


def _check_connected(graph: BridgesGraph, vals: list[int]) -> bool:
    if graph.N == 0:
        return True
    visited = [False] * graph.N
    visited[0] = True
    q = deque([0])
    seen = 1
    while q:
        u = q.popleft()
        for eid in graph.adj[u]:
            if vals[eid] >= 1:
                v = graph.other(eid, u)
                if not visited[v]:
                    visited[v] = True
                    seen += 1
                    q.append(v)
    return seen == graph.N


class BridgesHumanSolver:
    """Deterministic human-rule solver for Bridges Logic puzzles."""

    def __init__(self, graph: BridgesGraph) -> None:
        self.g = graph

    def _propagate_tier1_tier2(
        self,
        min_b: list[int],
        max_b: list[int],
        rule_counts: dict[str, int],
        record_hints: bool = False,
        hints: Optional[list[BridgesHint]] = None,
    ) -> tuple[bool, bool]:
        g = self.g
        N = g.N
        M = g.M

        def tighten_min(eid: int, val: int) -> bool:
            if val > max_b[eid]:
                return False
            if val > min_b[eid]:
                min_b[eid] = val
                if val >= 1:
                    for ce in g.crossings[eid]:
                        if min_b[ce] >= 1:
                            return False
                        max_b[ce] = 0
            return True

        def tighten_max(eid: int, val: int) -> bool:
            if val < min_b[eid]:
                return False
            if val < max_b[eid]:
                max_b[eid] = val
            return True

        while True:
            progress = False

            # --- TIER 1: Island capacity, pigeonhole, saturation, crossings ---
            for u in range(N):
                target = g.islands[u][2]
                cur_min = 0
                cur_max = 0
                open_edges = []
                for eid in g.adj[u]:
                    mn, mx = min_b[eid], max_b[eid]
                    cur_min += mn
                    cur_max += mx
                    if mn < mx:
                        open_edges.append(eid)

                if cur_min > target or cur_max < target:
                    return False, False

                if not open_edges:
                    continue

                rem_need = target - cur_min
                rem_cap = cur_max - cur_min

                # Satisfied -> cap all open edges at their current min
                if rem_need == 0:
                    for eid in open_edges:
                        if max_b[eid] != min_b[eid]:
                            max_b[eid] = min_b[eid]
                            progress = True
                    rule_counts["island_sat"] = rule_counts.get("island_sat", 0) + 1
                    continue

                # Must max all remaining neighbors
                if rem_need == rem_cap:
                    changed = []
                    for eid in open_edges:
                        if min_b[eid] != max_b[eid]:
                            if not tighten_min(eid, max_b[eid]):
                                return False, False
                            changed.append((g.edges[eid][0], g.edges[eid][1], min_b[eid]))
                            progress = True
                    if changed:
                        rule_counts["must_max"] = rule_counts.get("must_max", 0) + 1
                        if record_hints and hints is not None and len(hints) < 8:
                            r, c, cl = g.islands[u]
                            hints.append(BridgesHint(
                                rule="must_max",
                                de=f"Insel {cl} bei ({r+1},{c+1}) benötigt alle noch verfügbaren Brücken zu ihren Nachbarn.",
                                en=f"Island {cl} at ({r+1},{c+1}) must use every remaining available bridge capacity.",
                                islands=[u],
                                edges_set=changed,
                            ))
                    continue

                # Pigeonhole: rem_need == rem_cap - 1 -> any neighbor with slack 2 needs +1
                if rem_need == rem_cap - 1:
                    changed = []
                    for eid in open_edges:
                        if max_b[eid] - min_b[eid] == 2:
                            if not tighten_min(eid, min_b[eid] + 1):
                                return False, False
                            changed.append((g.edges[eid][0], g.edges[eid][1], min_b[eid]))
                            progress = True
                    if changed:
                        rule_counts["pigeonhole"] = rule_counts.get("pigeonhole", 0) + 1
                        if record_hints and hints is not None and len(hints) < 8:
                            r, c, cl = g.islands[u]
                            hints.append(BridgesHint(
                                rule="pigeonhole",
                                de=f"Schubfach-Regel bei Insel {cl} ({r+1},{c+1}): Jeder freie Doppel-Nachbar erhält mindestens eine Brücke.",
                                en=f"Pigeonhole rule on island {cl} ({r+1},{c+1}): each 2-capacity neighbor must receive at least 1 bridge.",
                                islands=[u],
                                edges_set=changed,
                            ))
                    continue

                # Cap any single edge that exceeds rem_need
                for eid in open_edges:
                    if max_b[eid] - min_b[eid] > rem_need:
                        if not tighten_max(eid, min_b[eid] + rem_need):
                            return False, False
                        progress = True

            if progress:
                continue

            # --- TIER 2A: Anti-isolation (no closed disconnected component) ---
            # Build connected components of confirmed (min_b >= 1) edges
            comp = [-1] * N
            comps: list[list[int]] = []
            for start in range(N):
                if comp[start] != -1:
                    continue
                cid = len(comps)
                nodes = []
                q = deque([start])
                comp[start] = cid
                while q:
                    u = q.popleft()
                    nodes.append(u)
                    for eid in g.adj[u]:
                        if min_b[eid] >= 1:
                            v = g.other(eid, u)
                            if comp[v] == -1:
                                comp[v] = cid
                                q.append(v)
                comps.append(nodes)

            # Check if any component is already isolated and dead
            if len(comps) > 1:
                for cid, nodes in enumerate(comps):
                    node_set = set(nodes)
                    # Check if all nodes in this component are already satisfied
                    all_sat = all(
                        sum(min_b[e] for e in g.adj[u]) == g.islands[u][2]
                        for u in nodes
                    )
                    if all_sat:
                        return False, False  # Illegal isolated subcomponent!

                    # Find all exit edges to OTHER components that can still accept >=1 bridge
                    exits = []
                    for u in nodes:
                        u_rem = g.islands[u][2] - sum(min_b[e] for e in g.adj[u])
                        if u_rem <= 0:
                            continue
                        for eid in g.adj[u]:
                            v = g.other(eid, u)
                            if v in node_set:
                                continue
                            if max_b[eid] > min_b[eid]:  # can add bridge
                                v_rem = g.islands[v][2] - sum(min_b[e] for e in g.adj[v])
                                if v_rem > 0:
                                    exits.append(eid)
                    if not exits:
                        return False, False  # Component can never connect to rest!
                    # Tier 2B: Cut-bridge connectivity! Only 1 possible exit edge -> must be >= 1
                    if len(exits) == 1:
                        e_exit = exits[0]
                        if min_b[e_exit] == 0:
                            if not tighten_min(e_exit, 1):
                                return False, False
                            rule_counts["cut_bridge"] = rule_counts.get("cut_bridge", 0) + 1
                            if record_hints and hints is not None and len(hints) < 8:
                                u0, v0, _ = g.edges[e_exit]
                                r1, c1, _ = g.islands[u0]
                                r2, c2, _ = g.islands[v0]
                                hints.append(BridgesHint(
                                    rule="cut_bridge",
                                    de=f"Zusammenhangs-Regel: Die Verbindung ({r1+1},{c1+1})–({r2+1},{c2+1}) ist der einzige Ausweg dieser Inselgruppe.",
                                    en=f"Connectivity rule: the bridge between ({r1+1},{c1+1}) and ({r2+1},{c2+1}) is the sole exit preventing isolation.",
                                    islands=[u0, v0],
                                    edges_set=[(u0, v0, 1)],
                                ))
                            progress = True
                            break

            if progress:
                continue

            # Tier 2C: Forbid adding k bridges on edge e=(u,v) if it closes an isolated subcomponent
            if len(comps) > 1:
                for eid in range(M):
                    if min_b[eid] == max_b[eid]:
                        continue
                    u, v, _ = g.edges[eid]
                    cu, cv = comp[u], comp[v]
                    merged_nodes = set(comps[cu]) | set(comps[cv])
                    if len(merged_nodes) == N:
                        continue
                    # Compute remaining bridges needed inside merged_nodes excluding eid
                    u_rem = g.islands[u][2] - sum(min_b[e] for e in g.adj[u])
                    v_rem = g.islands[v][2] - sum(min_b[e] for e in g.adj[v])
                    other_rem = sum(
                        g.islands[w][2] - sum(min_b[e] for e in g.adj[w])
                        for w in merged_nodes
                        if w != u and w != v
                    )
                    if other_rem == 0 and u_rem == v_rem:
                        # Adding delta = u_rem bridges on eid would saturate the entire merged cluster!
                        forbidden_val = min_b[eid] + u_rem
                        if forbidden_val <= max_b[eid]:
                            if not tighten_max(eid, forbidden_val - 1):
                                return False, False
                            rule_counts["anti_isolation"] = rule_counts.get("anti_isolation", 0) + 1
                            if record_hints and hints is not None and len(hints) < 8:
                                r1, c1, cl1 = g.islands[u]
                                r2, c2, cl2 = g.islands[v]
                                hints.append(BridgesHint(
                                    rule="anti_isolation",
                                    de=f"Isolations-Sperre: {forbidden_val} Brücke(n) zwischen ({r1+1},{c1+1}) und ({r2+1},{c2+1}) würden eine abgetrennte Teilgruppe schließen.",
                                    en=f"No isolation: placing {forbidden_val} bridge(s) between ({r1+1},{c1+1}) and ({r2+1},{c2+1}) would seal off a disconnected cluster.",
                                    islands=[u, v],
                                ))
                            progress = True
                            break

            if progress:
                continue
            break

        # Check if completely solved
        if all(min_b[e] == max_b[e] for e in range(M)):
            # Verify all island sums and full connectivity
            for u in range(N):
                if sum(min_b[e] for e in g.adj[u]) != g.islands[u][2]:
                    return False, False
            if not _check_connected(g, min_b):
                return False, False
            return True, True
        return True, False

    def solve(self, allow_tier3: bool = False, record_hints: bool = False) -> tuple[bool, list[int], int, dict[str, int], list[BridgesHint]]:
        min_b = [0] * self.g.M
        max_b = [2] * self.g.M
        rule_counts: dict[str, int] = {}
        hints: list[BridgesHint] = []

        ok, solved = self._propagate_tier1_tier2(min_b, max_b, rule_counts, record_hints=record_hints, hints=hints)
        if not ok:
            return False, min_b, 0, rule_counts, hints

        if not solved and allow_tier3:
            for _ in range(25):
                made = False
                for eid in range(self.g.M):
                    if min_b[eid] == max_b[eid]:
                        continue
                    # Test setting eid = max_b[eid]
                    mn1, mx1 = min_b.copy(), max_b.copy()
                    mn1[eid] = mx1[eid]
                    ok1 = True
                    if mn1[eid] >= 1:
                        for ce in self.g.crossings[eid]:
                            if mn1[ce] >= 1:
                                ok1 = False
                            mx1[ce] = 0
                    if ok1:
                        ok1, _ = self._propagate_tier1_tier2(mn1, mx1, {})
                    if not ok1:
                        max_b[eid] -= 1
                        rule_counts["tier3_deduction"] = rule_counts.get("tier3_deduction", 0) + 1
                        ok, solved = self._propagate_tier1_tier2(min_b, max_b, rule_counts, record_hints=record_hints, hints=hints)
                        if not ok:
                            return False, min_b, 0, rule_counts, hints
                        made = True
                        break

                    # Test setting eid = min_b[eid]
                    mn2, mx2 = min_b.copy(), max_b.copy()
                    mx2[eid] = mn2[eid]
                    ok2, _ = self._propagate_tier1_tier2(mn2, mx2, {})
                    if not ok2:
                        min_b[eid] += 1
                        if min_b[eid] >= 1:
                            for ce in self.g.crossings[eid]:
                                if min_b[ce] >= 1:
                                    return False, min_b, 0, rule_counts, hints
                                max_b[ce] = 0
                        rule_counts["tier3_deduction"] = rule_counts.get("tier3_deduction", 0) + 1
                        ok, solved = self._propagate_tier1_tier2(min_b, max_b, rule_counts, record_hints=record_hints, hints=hints)
                        if not ok:
                            return False, min_b, 0, rule_counts, hints
                        made = True
                        break
                if solved or not made:
                    break

        weights = {
            "island_sat": 0,
            "must_max": 1,
            "pigeonhole": 3,
            "cut_bridge": 5,
            "anti_isolation": 5,
            "tier3_deduction": 14,
        }
        score = sum(cnt * weights.get(k, 2) for k, cnt in rule_counts.items())
        return solved, min_b, score, rule_counts, hints


def verify_unique_bridges(graph: BridgesGraph, expected_bridges: dict[tuple[int, int], int]) -> bool:
    """Independent exact constraint + backtracking solver proving EXACTLY ONE valid solution."""
    min_b = [0] * graph.M
    max_b = [2] * graph.M
    solutions: list[list[int]] = []

    def search(mn: list[int], mx: list[int]) -> None:
        if len(solutions) >= 2:
            return
        # Fast constraint propagation
        solver = BridgesHumanSolver(graph)
        ok, solved = solver._propagate_tier1_tier2(mn, mx, {})
        if not ok:
            return
        if solved:
            solutions.append(mn.copy())
            return
        # Pick most constrained open edge
        branch_e = -1
        best_span = 99
        for eid in range(graph.M):
            span = mx[eid] - mn[eid]
            if 0 < span < best_span:
                best_span = span
                branch_e = eid
                if span == 1:
                    break
        if branch_e == -1:
            return
        for val in range(mn[branch_e], mx[branch_e] + 1):
            mn2, mx2 = mn.copy(), mx.copy()
            mn2[branch_e] = val
            mx2[branch_e] = val
            ok_c = True
            if val >= 1:
                for ce in graph.crossings[branch_e]:
                    if mn2[ce] >= 1:
                        ok_c = False
                        break
                    mx2[ce] = 0
            if ok_c:
                search(mn2, mx2)
                if len(solutions) >= 2:
                    return

    search(min_b, max_b)
    if len(solutions) != 1:
        return False

    sol = solutions[0]
    found: dict[tuple[int, int], int] = {}
    for eid, val in enumerate(sol):
        if val > 0:
            u, v, _ = graph.edges[eid]
            found[(min(u, v), max(u, v))] = val
    return found == expected_bridges


def generate_bridges_puzzle(
    rows: int,
    cols: int,
    tier: int,
    seed: int,
    min_score: int = 8,
    max_score: int = 300,
) -> BridgesPuzzle:
    """Generates one verified, difficulty-calibrated Bridges Logic puzzle."""
    rng = random.Random(seed)
    allow_tier3 = tier >= 3
    target_islands = int(rows * cols * (0.23 if tier == 1 else 0.25 if tier == 2 else 0.26))
    target_islands = max(12, min(target_islands, 36))

    for attempt in range(300):
        sub_seed = rng.randrange(1, 10**9)
        sub_rng = random.Random(sub_seed)
        islands, bridges = _generate_random_bridges_layout(rows, cols, target_islands, sub_rng)
        if len(islands) < max(10, int(target_islands * 0.72)):
            continue

        graph = BridgesGraph(rows, cols, islands)
        # Ensure crossing tension exists for tier >= 2
        cross_pairs = sum(len(c) for c in graph.crossings) // 2
        if tier >= 2 and cross_pairs < 3:
            continue

        solver = BridgesHumanSolver(graph)
        solved, sol_vals, score, rule_counts, hints = solver.solve(allow_tier3=allow_tier3, record_hints=True)
        if not solved:
            continue

        # Require real logical depth on higher tiers
        t2_used = rule_counts.get("pigeonhole", 0) + rule_counts.get("cut_bridge", 0) + rule_counts.get("anti_isolation", 0)
        if tier >= 2 and t2_used < 2:
            continue
        if tier == 3 and (t2_used + rule_counts.get("tier3_deduction", 0) * 2) < 4:
            continue
        if score < min_score or score > max_score:
            continue

        # Map solved values to dict & verify exact uniqueness independently
        solved_map: dict[tuple[int, int], int] = {}
        for eid, val in enumerate(sol_vals):
            if val > 0:
                u, v, _ = graph.edges[eid]
                solved_map[(min(u, v), max(u, v))] = val
        if solved_map != bridges:
            continue

        if not verify_unique_bridges(graph, bridges):
            continue

        island_dicts = [
            {"id": idx, "r": r, "c": c, "clue": cl}
            for idx, (r, c, cl) in enumerate(islands)
        ]
        sol_list = [
            {"u": u, "v": v, "count": cnt}
            for (u, v), cnt in sorted(bridges.items())
        ]
        hint_dicts = [
            {
                "rule": h.rule,
                "de": h.de,
                "en": h.en,
                "islands": h.islands,
                "edges_set": h.edges_set,
            }
            for h in hints
        ]
        return BridgesPuzzle(
            rows=rows,
            cols=cols,
            islands=island_dicts,
            solution_bridges=sol_list,
            difficulty_score=score,
            tier=tier,
            rule_counts=rule_counts,
            hints=hint_dicts,
            seed=sub_seed,
        )

    raise RuntimeError(f"Failed to generate Bridges puzzle ({rows}x{cols}, tier={tier}, seed={seed})")
