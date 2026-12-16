"""Shared setup for the Jupyter Book chapters.

Every chapter starts with::

    from aigov.book import setup
    P, store = setup()

``P`` holds the project paths; ``store`` is a small accessor for the DuckDB
tables. The store is rebuilt when it is missing or older than any file in
``corpus/``, so chapters always run on the current corpus.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from . import __version__


@dataclass(frozen=True)
class Paths:
    root: Path
    raw: Path
    corpus: Path
    data: Path
    report: Path
    figures: Path
    manifest: Path

    @property
    def db(self) -> Path:
        return self.data / "aigov.duckdb"


def project_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for p in (here, *here.parents):
        if (p / "pyproject.toml").exists() and (p / "src" / "aigov").exists():
            return p
    raise FileNotFoundError(f"aigov-textlab project root not found above {here}")


def paths(start: Path | None = None) -> Paths:
    root = project_root(start)
    figures = root / "book" / "_figures"
    figures.mkdir(parents=True, exist_ok=True)
    return Paths(root, root / "raw", root / "corpus", root / "data", root / "report", figures,
                 root / "raw" / "manifest.csv")


class Store:
    def __init__(self, db: Path):
        self.db = db

    def sql(self, query: str) -> pd.DataFrame:
        from .warehouse import query as q
        return q(self.db, query)

    def table(self, name: str) -> pd.DataFrame:
        return self.sql(f"SELECT * FROM {name}")


def _stale(db: Path, corpus: Path) -> bool:
    if not db.exists():
        return True
    newest = max((p.stat().st_mtime for p in corpus.rglob("*.md")), default=0)
    return newest > db.stat().st_mtime


def setup(rebuild: bool = False, quiet: bool = False) -> tuple[Paths, Store]:
    """Locate the project, (re)build the store if needed, set display options."""
    import matplotlib

    pd.set_option("display.max_columns", 30)
    pd.set_option("display.width", 160)
    pd.set_option("display.max_colwidth", 120)
    matplotlib.rcParams["figure.dpi"] = 110

    P = paths()
    if not P.corpus.exists():
        raise FileNotFoundError(f"{P.corpus} not found: run the collection pipeline first")
    if rebuild or _stale(P.db, P.corpus):
        from .warehouse import build_store
        build_store(P.corpus, P.data, P.manifest)
    if not quiet:
        print(f"aigov-textlab {__version__} | project: {P.root.name} | store: {P.db.relative_to(P.root)}")
    return P, Store(P.db)


def show(path: Path | None):
    """Display a saved figure inline (no-op when a chart had nothing to draw)."""
    from IPython.display import Image, display
    if path is not None:
        display(Image(filename=str(path)))


# ---------------------------------------------------------------------------
# Key results: chapters record numbers, the report template reads them
# ---------------------------------------------------------------------------
RESULTS_FILE = "results.json"


def _results_path(start: Path | None = None) -> Path:
    return project_root(start) / "book" / "_results" / RESULTS_FILE


def record(key: str, value: Any, fmt: str | None = None, note: str = "") -> Any:
    """Store a headline number under ``key`` (e.g. ``"softening.or_commitment"``).

    The report template refers to it as ``{{softening.or_commitment}}`` and
    :func:`fill_template` substitutes the formatted value, so the report always
    quotes the numbers of the latest book build. Returns ``value`` unchanged.
    """
    path = _results_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except json.JSONDecodeError:
        data = {}
    if hasattr(value, "item"):
        value = value.item()                     # numpy scalar -> Python
    shown = format(value, fmt) if fmt else str(value)
    data[key] = {"value": value, "text": shown, "note": note}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return value


def results(start: Path | None = None) -> dict[str, dict]:
    path = _results_path(start)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


PLACEHOLDER = re.compile(r"\{\{\s*([\w.\-]+)\s*\}\}")


def fill_template(template: str | Path, out: str | Path, start: Path | None = None) -> list[str]:
    """Replace ``{{key}}`` in a Markdown template with recorded results.

    Unknown keys are left visible as ``[[MISSING key]]``; their names are returned.
    """
    res = results(start)
    missing: list[str] = []

    def sub(m: re.Match) -> str:
        k = m.group(1)
        if k in res:
            return res[k]["text"]
        missing.append(k)
        return f"[[MISSING {k}]]"

    text = PLACEHOLDER.sub(sub, Path(template).read_text(encoding="utf-8"))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(text, encoding="utf-8")
    return missing
