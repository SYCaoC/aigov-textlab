"""Convert raw files (PDF, HTML, DOCX, TXT) into cleaned Markdown with front matter.

Optional dependencies (``pip install "aigov-textlab[convert]"``):
- PDF  -> ``pymupdf4llm`` (for scanned PDFs use docling/marker OCR instead)
- HTML -> ``trafilatura``
- DOCX -> ``pandoc`` executable on PATH

Metadata
--------
A ``metadata.csv`` with a ``file`` column (file name relative to the input
directory) supplies front-matter fields such as doc_id, mechanism_id, actor,
doc_type, variable_pool, stage, version_order, date, language, source_url.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from .io import write_markdown
from .segment import ARTICLE_RE, HEADING_RE

# manifest bookkeeping columns that should not be copied into front matter
NON_FRONT_MATTER = {"file", "bytes", "status", "error", "http_status", "source_id"}
SUPPORTED = {".pdf", ".html", ".htm", ".docx", ".txt", ".md"}
PAGE_NUMBER_RE = re.compile(r"^\s*(?:page\s*)?\d{1,4}(?:\s*(?:/|of)\s*\d{1,4})?\s*$", re.IGNORECASE)
ARABIC_ARTICLE_RE = re.compile(r"^#{1,6}\s+(?:article|art\.)\s+(\d+)", re.IGNORECASE)
# "Article 5 Each Party shall ..." (heading glued to body by PDF reflow) -> heading + body
GLUED_ARTICLE_RE = re.compile(
    r"^((?:Article|Art\.)\s+\d+[a-z]?)\s+(?=(?:Each|The|A|An|States|Parties|Member|No|Nothing|All|Any|"
    r"This|These|In|For|Where|Without|Subject)\b)"
)
GLUED_ARTICLE_ZH_RE = re.compile(r"^(第\s*[0-9一二三四五六七八九十百零〇]+\s*条)\s*(?=\S)")


def raw_to_markdown(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            import pymupdf4llm
        except ImportError as e:
            raise ImportError("PDF conversion needs: pip install pymupdf4llm") from e
        return pymupdf4llm.to_markdown(str(path))
    if suffix in (".html", ".htm"):
        from .html_md import has_document_title, read_html, structured_html_to_markdown
        html = read_html(path)
        if has_document_title(html):        # document page with a title block: keep headings and lists
            return structured_html_to_markdown(html)
        try:
            import trafilatura
        except ImportError as e:
            raise ImportError("HTML conversion needs: pip install trafilatura") from e
        md = trafilatura.extract(html, output_format="markdown", include_tables=True,
                                 include_formatting=True)
        if not md:
            raise ValueError(f"trafilatura extracted no main text from {path.name}")
        return md
    if suffix == ".docx":
        if not shutil.which("pandoc"):
            raise RuntimeError("DOCX conversion needs the pandoc executable on PATH")
        return subprocess.run(["pandoc", str(path), "-t", "gfm", "--wrap=none"],
                              check=True, capture_output=True, text=True).stdout
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="ignore")
    raise ValueError(f"Unsupported file type: {path.suffix}")


# Some UN PDFs embed the "ff" ligature as the glyph "8": "e8orts", "o8er", "a8ordable".
# A digit 8 between two lowercase letters does not occur in English prose.
FF_LIGATURE_RE = re.compile(r"(?<=[a-z])8(?=[a-z])")


PARA_TERMINAL = (".", ";", ":", "!", "?", "。", "；", "：", "！", "？", "”", '"')
NO_MERGE_RE = re.compile(r"^(?:#|\||```|>)")
BLOCK_START_RE = re.compile(r"^(?:#|\||```|>|[-*+]\s|\(?[0-9ivxlc]{1,4}[.)]\s|\(?[a-z]{1,2}\)\s|[a-z]\.\s)", re.IGNORECASE)
EMPH_END_RE = re.compile(r"[*_\s]+$")


def _is_furniture(block: str) -> bool:
    """Page header or footer left between two halves of a paragraph (A/78/L.49, CAI(2023)01)."""
    from .segment import is_noise
    from .text import strip_markdown
    t = strip_markdown(block).strip()
    words = t.split()
    return (is_noise(t) or (len(words) <= 12 and not any(w[:1].islower() for w in words if w.isalpha()))
            or bool(re.search(r"\d{1,2}\.[IVX]{1,4}\.\d{4}$", t)))


def merge_broken_paragraphs(md: str) -> str:
    """Re-join a sentence that the source split into two blocks.

    Some web pages and PDFs break one sentence over two list items or paragraphs
    ("... towards the ultimate goal of a world" / "without nuclear weapons ...").
    A block is appended to the previous one when the previous block does not end
    with terminal punctuation and the next one starts with a lower-case letter and
    no list marker. Headings, tables, quotes and code are never merged.
    """
    out: list[str] = []
    for b in md.split("\n\n"):
        s = b.strip()
        if out and s and s[0].islower() and not BLOCK_START_RE.match(s):
            prev = out[-1].rstrip()
            if (prev and not NO_MERGE_RE.match(prev.lstrip()) and not _is_furniture(prev)
                    and not EMPH_END_RE.sub("", prev).endswith(PARA_TERMINAL)
                    and not re.search(r"[;,]\s+(?:and|or)$", EMPH_END_RE.sub("", prev))):   # list items "...; and"
                out[-1] = prev + " " + s
                continue
        out.append(b)
    return "\n\n".join(out)


def clean_markdown(md: str) -> str:
    """Remove page numbers, repair hyphenation, promote bare article lines to headings,
    re-join sentences split across blocks."""
    md = re.sub(r"(\w)-\n(\w)", r"\1\2", md)
    md = FF_LIGATURE_RE.sub("ff", md)
    lines = []
    for line in md.splitlines():
        s = line.strip()
        if PAGE_NUMBER_RE.match(s):
            continue
        glued = GLUED_ARTICLE_RE.match(s) or GLUED_ARTICLE_ZH_RE.match(s)
        if glued and not HEADING_RE.match(s):
            lines.extend(["", f"## {glued.group(1)}", "", s[glued.end():].strip()])
            continue
        if (s and not HEADING_RE.match(s) and len(s) < 80 and ARTICLE_RE.match(s)
                and not s.endswith((".", ";", ":", "。", "；"))):
            line = f"## {s}"
        lines.append(line.rstrip())
    md = "\n".join(lines)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return merge_broken_paragraphs(md).strip() + "\n"


SKIP_NAMES = {"download_checklist.md", "readme.md"}


def _skip(rel: Path) -> bool:
    """Ignore working folders (``_inbox``), hidden files and checklists inside the raw folder."""
    return (any(part.startswith(("_", ".")) for part in rel.parts)
            or rel.name.lower() in SKIP_NAMES)


def article_gaps(md: str) -> list[int]:
    nums = [int(m.group(1)) for m in (ARABIC_ARTICLE_RE.match(l.strip()) for l in md.splitlines()) if m]
    if not nums:
        return []
    return sorted(set(range(min(nums), max(nums) + 1)) - set(nums))


def convert_corpus(input_dir: str | Path, output_dir: str | Path,
                   metadata_csv: str | Path | None = None, min_chars: int = 200) -> pd.DataFrame:
    """Convert every supported file and return a quality report."""
    input_dir, output_dir = Path(input_dir), Path(output_dir)
    meta = pd.read_csv(metadata_csv) if metadata_csv else pd.DataFrame(columns=["file"])
    meta_by_file = {str(r["file"]): r.dropna().to_dict() for _, r in meta.iterrows()}

    report = []
    for path in sorted(p for p in input_dir.rglob("*") if p.suffix.lower() in SUPPORTED
                       and not _skip(p.relative_to(input_dir))):
        rel = str(path.relative_to(input_dir))
        rec = {"file": rel, "status": "ok", "chars": 0, "article_gaps": "", "flag": ""}
        try:
            md = clean_markdown(raw_to_markdown(path))
            fm = {k: v for k, v in meta_by_file.get(rel, meta_by_file.get(path.name, {})).items()
                  if k not in NON_FRONT_MATTER}
            fm.setdefault("doc_id", path.stem)
            fm["source_file"] = rel
            out = output_dir / Path(rel).with_suffix(".md")
            write_markdown(out, fm, md)
            gaps = article_gaps(md)
            rec.update(chars=len(md), article_gaps=",".join(map(str, gaps)), output=str(out))
            flags = []
            if len(md) < min_chars:
                flags.append("very_short_output (scanned PDF?)")
            if gaps:
                flags.append("article_numbering_gaps")
            if rel not in meta_by_file and path.name not in meta_by_file:
                flags.append("no_metadata_row")
            rec["flag"] = "; ".join(flags)
        except Exception as exc:  # report and continue with the rest of the corpus
            rec.update(status="error", flag=str(exc))
        report.append(rec)
    return pd.DataFrame(report)
