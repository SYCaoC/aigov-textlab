"""Split Markdown documents into clause-level records.

A clause is the unit of OPD coding and draft alignment. Boundaries are:
Markdown headings, blank lines, and list items (numbered paragraphs such as
``1.``, ``(a)``, or bullets). Each clause is tagged as ``preamble`` or
``operative``.
"""

from __future__ import annotations

import re
from typing import Iterable, Iterator

import pandas as pd

from .io import Document
from .text import count_tokens, split_sentences, strip_markdown

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
ARTICLE_RE = re.compile(
    r"^(?:article|art\.|section|chapter|part|principle)\s+([0-9]+[a-z]?|[ivxlc]+)\b"
    r"|^第\s*([0-9一二三四五六七八九十百零〇]+)\s*(?:条|章|节|部分)",
    re.IGNORECASE,
)
LIST_RE = re.compile(r"^\s*(?:[-*+]\s+|(\d{1,3})[.)]\s+|\(([a-z]{1,3}|\d{1,3})\)\s+)")
LIST_RE_V03 = re.compile(r"^\s*(?:[-*+]\s+|(\d{1,3})[.)]\s+|\(([a-z]{1,3}|\d{1,3})\)\s+|(\d{1,2})\s+(?=[A-Z][a-z]))")
# v0.3: "2 The Parties shall ..." (CoE final text, HAIP code) is a numbered paragraph without a dot

NOISE_BLOCK_RES = [re.compile(p, re.IGNORECASE) for p in (
    r"^updated \d{1,2} \w+ \d{4}$", r"^\w+ \d{1,2}, \d{4},? [\w ,]+$", r"^\|",
    r"does not (?:reflect|preclude|prejudge) the (?:final )?outcome", r"^this document is available in",
    r"^(?:cluster|objective|annex|appendix)\s+[\dIVX]+\.?\s", r"^\d{1,3}\s+[A-Z]+/[A-Z]+/\d+$",
)]


def is_noise_block(text: str, has_marker: bool = False) -> bool:
    """A block that is not a provision: title, date line, table of contents, disclaimer (v0.3).

    Title-like: at most 15 words, no terminal punctuation, and most words capitalised.
    """
    t = text.strip()
    if any(r.search(t) for r in NOISE_BLOCK_RES):
        return True
    if has_marker:
        return False
    words = re.findall(r"[A-Za-z][\w'’-]*", t)
    if not words or len(words) > 15 or t.endswith((".", ";", ":", "!", "?", ",")):   # "The General Assembly," is an addressee
        return False
    small = {"of", "the", "and", "for", "on", "in", "to", "a", "an", "at", "by", "with", "de", "et"}
    caps = [w for w in words if w.lower() not in small]
    return bool(caps) and sum(w[0].isupper() for w in caps) / len(caps) >= 0.8
PREAMBLE_HEADING_RE = re.compile(r"preamble|序言|前言", re.IGNORECASE)

PREAMBLE_STARTERS_EN = (
    "acknowledging", "affirming", "alarmed", "aware", "bearing in mind", "believing",
    "cognizant", "concerned", "conscious", "considering", "convinced", "deeply concerned",
    "desiring", "determined", "emphasizing", "emphasising", "encouraged by", "expressing",
    "fully aware", "guided by", "having", "highlighting", "mindful", "noting", "observing",
    "reaffirming", "realizing", "recalling", "recognizing", "recognising", "reiterating",
    "seeking", "stressing", "taking into account", "taking note", "underlining",
    "underscoring", "welcoming", "whereas",
)
PREAMBLE_STARTERS_ZH = (
    "认识到", "注意到", "回顾", "忆及", "重申", "欢迎", "强调", "考虑到", "意识到",
    "承认", "铭记", "深信", "关切", "确认", "鉴于",
)

META_COLUMNS = (
    "mechanism_id", "actor", "doc_type", "variable_pool", "stage",
    "version_order", "date", "language",
)


def _starts_with(text: str, starters: Iterable[str]) -> bool:
    low = text.lower()
    for s in starters:
        if low.startswith(s) and (len(low) == len(s) or not low[len(s)].isalpha()):
            return True
    return False


ADDRESSEE_RE = re.compile(
    r"^the\s+(?:general assembly|security council|human rights council|economic and social council|"
    r"council|conference|parties|states parties|member states|heads of state|leaders|ministers)\b[^.;:]*,$",
    re.IGNORECASE,
)
AGREED_RE = re.compile(r"^have agreed as follows|^兹协议如下|^达成协议如下", re.IGNORECASE)

# PDF page furniture in UN / Council of Europe documents (checked on the stripped line)
NOISE_RES = [re.compile(p, re.IGNORECASE) for p in (
    r"^A/(?:RES/|C\.\d/|HRC/)?\d+/(?:L\.)?[\w.]+$",      # document symbol: A/RES/78/265, A/79/L.2
    r"^\d{1,3}\s*/\s*\d{1,3}$",                            # page counter: 2/16
    r"^\d{2}-\d{5}\b",                                      # job number: 24-05969 (E) 050424
    r"^\*?\d{7}\*?$",                                       # barcode digits
    r"^Distr\.:",
    r"^Original:\s",
    r"^\[?\s*without reference to a Main Committee",
    r"^(?:Fifty|Sixty|Seventy|Eighty)-\w+ session\b",
    r"^Please recycle",
)]
FOOTNOTE_RE = re.compile(r"^>\s*\d{1,3}\s")                 # pymupdf footnotes: "> 1 Resolution 217 A (III)."
SUP_RE = re.compile(r"<sup>[^<]{0,6}</sup>")
NUMBERED_HEADING_RE = re.compile(r"^(\d{1,3})\.\s+(.+)$")   # "# 11. We commit, by 2030, to:" is a paragraph
TERMINAL = (".", ";", ":", "!", "?", "。", "；", "：", ")", "”", '"')


# page furniture that PDF conversion leaves inside a paragraph: "24-15616 15/16 A/79/L.2"
INLINE_FURNITURE_RE = re.compile(
    r"(?:\s*(?:\b\d{2}-\d{5}\b(?:\s*\(E\))?(?:\s+\d{6}\b)?|\b\d{1,3}/\d{1,3}\b"
    r"|\bA/(?:RES/)?\d{2}/(?:L\.)?\d+(?:/Rev\.\d)?\b)){2,}\s*")


def strip_inline_furniture(text: str) -> str:
    """Remove runs of two or more furniture tokens (job number, page counter, symbol)."""
    if not re.search(r"\d{2}-\d{5}", text):
        return text
    return INLINE_FURNITURE_RE.sub(" ", text).strip()


def is_noise(line: str) -> bool:
    return any(r.search(line) for r in NOISE_RES)


def is_preamble(text: str, numbered: bool = False, in_preamble_section: bool = False,
                bullet: bool = False) -> bool:
    """Heuristic preamble detector for treaties and UN-style resolutions.

    Numbered paragraphs and bullet items are never preambular: a bullet such as
    "- Reaffirming our commitment to ..." continues a chapeau ("We are:").
    """
    if numbered or bullet:
        return False
    if _starts_with(text, PREAMBLE_STARTERS_EN) or text.startswith(PREAMBLE_STARTERS_ZH):
        return True
    if ADDRESSEE_RE.match(text) or AGREED_RE.match(text):
        return True
    # a section titled "Preamble" in a leaders' communiqué holds first-person commitments
    # ("We are ...", "Our work ..."), which are operative, not preambular
    if in_preamble_section and re.search(r"\b(?:we|our)\b", text, re.IGNORECASE):
        return False
    return in_preamble_section


def iter_blocks(body: str, rules: str = "0.2") -> Iterator[dict]:
    """Yield raw text blocks with their structural context."""
    article: str | None = None
    heading: str | None = None
    in_preamble = False
    buf: list[str] = []
    marker: str | None = None

    def flush():
        nonlocal buf, marker
        if buf:
            yield {
                "article": article,
                "heading": heading,
                "marker": marker,
                "text": strip_inline_furniture(strip_markdown(SUP_RE.sub("", " ".join(buf)))),
                "in_preamble_section": in_preamble,
            }
        buf, marker = [], None

    for line in body.splitlines():
        s = line.strip()
        if not s:
            yield from flush()
            continue
        if FOOTNOTE_RE.match(s) or is_noise(strip_markdown(SUP_RE.sub("", s))):
            continue

        hm = HEADING_RE.match(s)
        if hm:
            nm = NUMBERED_HEADING_RE.match(strip_markdown(hm.group(2)))
            if nm:                      # numbered paragraph mis-rendered as a heading
                yield from flush()
                marker, buf = nm.group(1), [nm.group(2)]
                continue
        bare_article = (
            not hm and not LIST_RE.match(s) and len(s) < 80
            and not s.endswith((".", ";", ":", "。", "；")) and ARTICLE_RE.match(s)
        )
        if hm or bare_article:
            yield from flush()
            title = strip_markdown(hm.group(2) if hm else s)
            heading = title
            am = ARTICLE_RE.match(title)
            if am:
                article = am.group(1) or am.group(2)
                in_preamble = False
            elif PREAMBLE_HEADING_RE.search(title):
                in_preamble = True
            else:
                in_preamble = False         # any later section heading ends the preamble
            continue

        lm = (LIST_RE_V03 if rules >= "0.3" else LIST_RE).match(s)
        if lm:
            yield from flush()
            marker = lm.group(1) or lm.group(2) or (lm.group(3) if lm.lastindex and lm.lastindex >= 3 else None) or "-"
            buf = [s[lm.end():]]
            continue
        buf.append(s)
    yield from flush()


def _units(block: dict, unit: str) -> list[dict]:
    if unit == "paragraph":
        return [block]
    if unit != "sentence":
        raise ValueError("unit must be 'paragraph' or 'sentence'")
    return [{**block, "text": s, "sentence": i}
            for i, s in enumerate(split_sentences(block["text"]), start=1)]


def segment_document(doc: Document, min_tokens: int = 3, unit: str = "paragraph",
                     rules: str | None = None) -> list[dict]:
    """Return clause records for one document.

    ``unit='paragraph'`` (default) suits treaties and resolutions, where each
    numbered paragraph is one provision. ``unit='sentence'`` suits political
    declarations whose paragraphs bundle several commitments.
    """
    rows = []
    idx = 0
    from .rules import RULES_VERSION
    rules = rules or RULES_VERSION
    raw_blocks = list(iter_blocks(doc.text, rules))
    # running headers repeat on every page (e.g. the resolution title): drop short repeated blocks
    seen: dict[str, int] = {}
    for b in raw_blocks:
        seen[b["text"]] = seen.get(b["text"], 0) + 1
    # a repeated block is kept if it is a numbered paragraph or a chapeau ("We commit to:"),
    # which legitimately recurs in declarations (v0.2 fix)
    raw_blocks = [b for b in raw_blocks if not (seen[b["text"]] > 1 and count_tokens(b["text"]) <= 30
                                                and not b["marker"] and not b["text"].rstrip().endswith((":", "："))) ]
    # re-join paragraphs split by a page break: continuation starts in lower case
    merged: list[dict] = []
    for b in raw_blocks:
        t = b["text"]
        if (merged and t[:1].islower() and not b["marker"]
                and not merged[-1]["text"].rstrip().endswith(TERMINAL)):
            merged[-1] = {**merged[-1], "text": merged[-1]["text"].rstrip() + " " + t}
        else:
            merged.append(b)
    blocks = (u for b in merged for u in _units(b, unit))
    for block in blocks:
        text = block["text"]
        n_tokens = count_tokens(text)
        if n_tokens < min_tokens:
            continue
        idx += 1
        numbered = bool(block["marker"] and block["marker"].isdigit())
        row = {
            "clause_id": f"{doc.doc_id}::{idx:04d}",
            "doc_id": doc.doc_id,
            "clause_index": idx,
            "article": block["article"],
            "para": block["marker"] if block["marker"] not in (None, "-") else None,
            "sentence": block.get("sentence"),
            "heading": block["heading"],
            "bullet": block["marker"] == "-",
            "clause_type": "noise" if rules >= "0.3" and is_noise_block(text, bool(block["marker"])) else "preamble" if is_preamble(text, numbered, block["in_preamble_section"] and not block["marker"],
                                                    bullet=block["marker"] == "-") else "operative",
            "text": text,
            "n_tokens": n_tokens,
        }
        for col in META_COLUMNS:
            val = doc.get(col)
            row[col] = str(val) if col == "date" and val is not None else val
        rows.append(row)
    return rows


def segment_corpus(docs: Iterable[Document], min_tokens: int = 3, unit: str = "paragraph",
                   rules: str | None = None) -> pd.DataFrame:
    rows: list[dict] = []
    for doc in docs:
        rows.extend(segment_document(doc, min_tokens=min_tokens, unit=unit, rules=rules))
    cols = ["clause_id", "doc_id", *META_COLUMNS, "clause_index", "article", "para",
            "sentence", "heading", "bullet", "clause_type", "n_tokens", "text"]
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=cols)
    if unit == "paragraph":
        cols.remove("sentence")
    return df[[c for c in cols if c in df.columns]]
