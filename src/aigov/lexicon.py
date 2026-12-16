"""Phrase lexicon matcher shared by the dictionary and hedging modules.

Entry syntax (YAML)
-------------------
- ``"human rights"``          literal phrase, whitespace-flexible
- ``"innovat*"``              ``*`` matches any word characters
- ``"re:(?-i:AI)"``           raw regular expression (no capturing groups)
- ``{term: "privacy", weight: 2}``   weighted entry

Matching rules
--------------
- Case-insensitive by default (use ``(?-i:...)`` inside ``re:`` to override).
- Latin-script entries respect word boundaries; Chinese entries do not.
- Longest literal entries are tried first and matches never overlap, so
  "state sovereignty" is counted once, not also as "sovereignty".
- ``re:`` entries are tried after all literal entries.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .text import has_cjk


@dataclass(frozen=True)
class Entry:
    term: str
    category: str
    weight: float = 1.0


@dataclass(frozen=True)
class Hit:
    start: int
    end: int
    text: str
    term: str
    category: str
    weight: float


def _compile_entry(term: str) -> tuple[str, int]:
    """Return (regex pattern, priority) for one entry."""
    if term.startswith("re:"):
        pattern = term[3:]
        if re.compile(pattern).groups:
            raise ValueError(f"Regex entry must not contain capturing groups: {term!r}")
        priority = 0
    else:
        words = term.split()
        pattern = r"\s+".join(
            "".join(r"\w*" if ch == "*" else re.escape(ch) for ch in word) for word in words
        )
        priority = len(term.replace("*", ""))
    if not has_cjk(term):
        pattern = rf"(?<!\w)(?:{pattern})(?!\w)"
    return pattern, priority


class Lexicon:
    """Compiled set of categorised phrases."""

    def __init__(self, entries: Iterable[Entry], flags: int = re.IGNORECASE):
        compiled = []
        for e in entries:
            pattern, priority = _compile_entry(e.term)
            compiled.append((priority, pattern, e))
        compiled.sort(key=lambda x: -x[0])
        self.entries: list[Entry] = [c[2] for c in compiled]
        self.categories: list[str] = sorted({e.category for e in self.entries})
        self._regex = (
            re.compile("|".join(f"({c[1]})" for c in compiled), flags) if compiled else None
        )

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Iterable[Any]], default_weight: float = 1.0) -> "Lexicon":
        """Build from ``{category: [term | {term, weight}, ...]}``."""
        entries = []
        for category, items in mapping.items():
            for item in items or []:
                if isinstance(item, Mapping):
                    entries.append(Entry(str(item["term"]), str(category), float(item.get("weight", default_weight))))
                else:
                    entries.append(Entry(str(item), str(category), default_weight))
        return cls(entries)

    def __len__(self) -> int:
        return len(self.entries)

    def find(self, text: str) -> list[Hit]:
        if self._regex is None or not text:
            return []
        hits = []
        for m in self._regex.finditer(text):
            e = self.entries[m.lastindex - 1]
            hits.append(Hit(m.start(), m.end(), m.group(0), e.term, e.category, e.weight))
        return hits

    def count(self, text: str, weighted: bool = True) -> dict[str, float]:
        """Total (weighted) hits per category, including zero categories."""
        out = {c: 0.0 for c in self.categories}
        for h in self.find(text):
            out[h.category] += h.weight if weighted else 1.0
        return out

    def term_counts(self, text: str) -> Counter:
        return Counter(h.text.lower() for h in self.find(text))
