"""Automated IP, Trademark & German/English Terminology Linter.

Fails CI immediately if any restricted/trademarked puzzle brand name or
misleading German keyword (e.g. 'Gitterrätsel' = crosswords) appears in
book text, titles, blurbs, or metadata.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

# Forbidden terms mapped to the exact reason they are banned
FORBIDDEN_PATTERNS: dict[str, str] = {
    r"\bslitherlink\b": "Nikoli trademarked puzzle name — use 'Rundweg' / 'Loop Logic'",
    r"\bhashi(?:wokakero)?\b": "Nikoli trademarked puzzle name — use 'Brückenrätsel' / 'Bridges'",
    r"\bnurikabe\b": "Nikoli trademarked puzzle name — avoid",
    r"\bmasyu\b": "Nikoli trademarked puzzle name — avoid",
    r"\bpicross\b": "Nintendo trademark — use 'Nonogramm' / 'Nonogram'",
    r"\bbinairo\b": "Registered EU/Benelux trademark — use 'Binär-Gitter' / 'Binary Logic'",
    r"\bkenken\b": "Registered trademark — use 'Rechen-Gitter' / 'Calcudoku'",
    r"\bwoodpecker\b": "Commercial chess book brand (Quality Chess) — use 'Intervall-Taktik'",
    r"\bkrazydad\b": "Third-party publisher brand",
    r"\bgitterr[äa]tsel\b": "In Germany 'Gitterrätsel' means crosswords/Schwedenrätsel — confuses logic buyers!",
    r"\bverlag\b": "Avoid faux-publisher 'Verlag' pretense on solo s.p. KDP imprint",
}


@dataclass(frozen=True)
class LintViolation:
    source: str
    term: str
    reason: str
    snippet: str


def lint_text(text: str, source: str = "<string>") -> list[LintViolation]:
    violations: list[LintViolation] = []
    for pattern, reason in FORBIDDEN_PATTERNS.items():
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            start = max(0, m.start() - 25)
            end = min(len(text), m.end() + 25)
            snippet = text[start:end].replace("\n", " ")
            violations.append(
                LintViolation(
                    source=source,
                    term=m.group(0),
                    reason=reason,
                    snippet=snippet,
                )
            )
    return violations


def lint_mapping(obj: object, path: str = "root") -> list[LintViolation]:
    violations: list[LintViolation] = []
    if isinstance(obj, str):
        violations.extend(lint_text(obj, source=path))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            violations.extend(lint_mapping(v, path=f"{path}.{k}"))
    elif isinstance(obj, Iterable):
        for idx, item in enumerate(obj):
            violations.extend(lint_mapping(item, path=f"{path}[{idx}]"))
    return violations
