"""Reading and writing Markdown documents with YAML front matter."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

FRONT_MATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)


@dataclass
class Document:
    """A corpus document: Markdown body plus front-matter metadata."""

    doc_id: str
    text: str
    meta: dict[str, Any] = field(default_factory=dict)
    path: Path | None = None

    def get(self, key: str, default: Any = None) -> Any:
        return self.meta.get(key, default)

    @property
    def language(self) -> str:
        return str(self.meta.get("language") or "en")


def parse_markdown(raw: str) -> tuple[dict[str, Any], str]:
    """Split a Markdown string into (front-matter dict, body)."""
    match = FRONT_MATTER_RE.match(raw)
    if not match:
        return {}, raw
    meta = yaml.safe_load(match.group(1)) or {}
    if not isinstance(meta, dict):
        raise ValueError("Front matter must be a YAML mapping")
    return meta, raw[match.end():]


def load_document(path: str | Path) -> Document:
    path = Path(path)
    meta, body = parse_markdown(path.read_text(encoding="utf-8"))
    doc_id = str(meta.get("doc_id") or path.stem)
    meta["doc_id"] = doc_id
    return Document(doc_id=doc_id, text=body, meta=meta, path=path)


def load_corpus(directory: str | Path, pattern: str = "**/*.md") -> list[Document]:
    """Load every Markdown file under ``directory`` (recursive by default)."""
    directory = Path(directory)
    if not directory.exists():
        raise FileNotFoundError(directory)
    docs = [load_document(p) for p in sorted(directory.glob(pattern)) if p.is_file()]
    ids = [d.doc_id for d in docs]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"Duplicate doc_id values in corpus: {sorted(dupes)}")
    return docs


def write_markdown(path: str | Path, meta: dict[str, Any], body: str) -> Path:
    """Write a Markdown file with YAML front matter."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean_meta = {k: v for k, v in meta.items() if v is not None and v == v}
    header = yaml.safe_dump(clean_meta, allow_unicode=True, sort_keys=False).strip()
    path.write_text(f"---\n{header}\n---\n\n{body.strip()}\n", encoding="utf-8")
    return path


def resource_path(*parts: str) -> Path:
    """Path to a file bundled in ``aigov/resources``."""
    base = resources.files("aigov") / "resources"
    for part in parts:
        base = base / part
    return Path(str(base))


def load_yaml(path: str | Path | None, default_resource: str) -> dict[str, Any]:
    """Load a YAML config, falling back to the bundled default."""
    target = Path(path) if path else resource_path(default_resource)
    with open(target, encoding="utf-8") as fh:
        return yaml.safe_load(fh)
