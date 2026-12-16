"""Split converted texts (Markdown) into clauses, the unit that is scored for obligation strength.

A clause is a numbered paragraph, an unnumbered paragraph, or a list item. Each clause keeps
its place in the text (part, chapter, article, paragraph, item) so that a reader can find it
in the original document, and each list item records the sentence that introduces it (its
lead-in, ``cap_id``), because a list item without its own marker inherits the strength of
that sentence (codebook v0.3, rule 6).

Decisions taken after the segmentation check of 7 December 2026 (``report/tables/segmentation_check/``, D32):

* list items stay separate clauses and point to their lead-in;
* text before the first article of a treaty or regulation is preamble (EU recitals included);
* annexes and appendices are kept and labelled ``annex``;
* page furniture, titles, participant lists, signature formulas and footnotes are noise.

Only ``operative`` clauses enter the measurement of obligation strength.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

import pandas as pd
import yaml

# ---------------------------------------------------------------- text helpers

_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_EMPH = re.compile(r"\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)|`")
_SUP = re.compile(r"<sup>[^<]{0,8}</sup>")
_WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")


def clean_inline(text: str) -> str:
    """Remove Markdown emphasis, links, superscripts and converter comments; squash whitespace."""
    text = re.sub(r"<!--.*?-->", " ", text)          # "<!-- Start of picture text -->" from the PDF converter
    text = re.sub(r"<br\s*/?>", " ", text)
    text = re.sub(r"\\([.\-*_#()\[\]!+])", r"\1", text)   # Markdown escapes: "5\." -> "5."
    text = _SUP.sub("", text)
    text = _LINK.sub(r"\1", text)
    text = _EMPH.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def count_words(text: str) -> int:
    return len(_WORD.findall(text))


def read_markdown(path: str | Path) -> tuple[dict, str]:
    """Return (front matter, body) of a converted text."""
    raw = Path(path).read_text(encoding="utf-8")
    if raw.startswith("---"):
        _, fm, body = raw.split("---", 2)
        return yaml.safe_load(fm) or {}, body
    return {}, raw


# ---------------------------------------------------------------- patterns

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
ARTICLE_RE = re.compile(r"^(?:article|art\.)\s+(\d+[a-z]?)\b\s*(?:[–—-]\s*(.*))?$", re.I)
CHAPTER_RE = re.compile(r"^(?:chapter|section|part|title)\s+([0-9]+|[ivxlc]+)\b\s*(?:[–—-]\s*(.*))?$", re.I)
ANNEX_RE = re.compile(r"^(?:annex|appendix)\s*([0-9]+|[ivxlc]+)?\b\s*(?:[–—-]\s*(.*))?$", re.I)
PREAMBLE_HEADING_RE = re.compile(r"^preamble$", re.I)
ENACTING_RE = re.compile(r"^(?:have adopted this (?:regulation|directive|decision)|have agreed as follows)", re.I)

# list markers: "1." "1)" "- (a)" "- (iv)" "- 2 Each Party" "- a measures" "- bullet"
NUM_PARA_RE = re.compile(r"^(\d{1,3})[.)]\s+")
LIST_RE = re.compile(r"^[-*+]\s+(?:\((?P<paren>[a-z]{1,4}|\d{1,3})\)\s+|(?P<digit>\d{1,3})[.)]?\s+(?=[A-Z])"
                     r"|(?P<letter>[a-z])[.)]?\s+(?=[A-Za-z])|)")
ROMAN = {"i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"}

NOISE_LINE_RES = [re.compile(p, re.I) for p in (
    r"^ELI:\s*https?://", r"^EN$", r"^OJ L,? ", r"^\d{1,3}\s*/\s*\d{1,3}$",          # EU Official Journal
    r"^A/(?:RES/|C\.\d/|HRC/)?\d+/(?:L\.)?[\w.]+$", r"^\d{2}-\d{5}\b", r"^\*?\d{7}\*?$",  # UN document furniture
    r"^Distr\.:", r"^Original:\s", r"^Please recycle", r"^\[?\s*without reference to a Main Committee",
    r"^(?:Fifty|Sixty|Seventy|Eighty)-\w+ session\b",
    r"^>\s*\d{1,3}\s",                                                                 # footnotes (pymupdf)
    r"^\|",                                                                             # table rows (tables of contents)
    r"^>?\s*[¹²³⁴⁵⁶⁷⁸⁹⁰]+\s",                                                          # footnotes with superscript numbers
    r"^follow us\b",
)]
NOISE_BLOCK_RES = [re.compile(p, re.I) for p in (
    r"^updated \d{1,2} \w+ \d{4}$",
    r"^council of europe treaty series\b",
    r"^[A-Z][a-z]+,\s*\d{1,2}\.[IVX]+\.\d{4}$",                                       # "Vilnius, 5.IX.2024"
    r"^in witness whereof\b", r"^done (?:at|in) [A-Z]",                                 # signature formula
    r"^\(\s*\d*\s*\)\s+(?:regulation|directive|decision|council|commission|OJ)\b",      # EU footnote
    r"\bjoined the (?:commitment|declaration)\b",
    r"^references to .{0,60} include\b",
    r"^the countries represented were:?$",
    r"does not (?:reflect|preclude|prejudge) the (?:final )?outcome",
    r"^table of contents$",
    r"^(?:published in \d{4}|©|all rights reserved|printed (?:in|by)\b|this publication is available in open access"
    r"|cover photo|inside photo|graphic design)",                                       # publication front matter
    r"shutterstock|gettyimages",                                                       # photo credits
    r"^[A-Z]{2,5}/[A-Z]{2,5}/[A-Z]{2,5}/\d{4}/\d+$",                                   # UNESCO document code
)]
TOC_RE = re.compile(r"^[A-Z][^.;:]{2,90}\s\d{1,3}$")          # "POLICY AREA 1: ETHICAL IMPACT ASSESSMENT 26"


# participles that open preambular paragraphs in resolutions and declarations
PREAMBLE_STARTERS = (
    "acknowledging", "affirming", "alarmed", "also", "aware", "bearing in mind", "believing",
    "cognizant", "concerned", "conscious", "considering", "convinced", "deeply concerned",
    "desiring", "determined", "emphasizing", "emphasising", "encouraged by", "expressing",
    "fully aware", "further", "guided by", "having", "highlighting", "mindful", "noting",
    "observing", "reaffirming", "realizing", "recalling", "recognizing", "recognising",
    "reiterating", "seeking", "stressing", "taking into account", "taking fully into account",
    "taking note", "underlining", "underscoring", "welcoming", "whereas",
)
ADDRESSEE_RE = re.compile(
    r"^the\s+(?:general (?:assembly|conference)|security council|human rights council|council|conference|parties|"
    r"states parties|member states|heads of state|leaders|ministers)\b[^.;:]*,$", re.I)


def starts_preambular(text: str) -> bool:
    """'Recalling …', 'Also recognizing …', 'The General Assembly,' (an addressee line)."""
    low = text.lower()
    first = re.sub(r"^(?:also|further|further more|furthermore)\s+", "", low)
    for st in PREAMBLE_STARTERS:
        if st in ("also", "further"):
            continue
        if first.startswith(st) and (len(first) == len(st) or not first[len(st)].isalpha()):
            return True
    return bool(ADDRESSEE_RE.match(text))


def is_noise_line(line: str) -> bool:
    return any(r.search(line) for r in NOISE_LINE_RES)


def is_noise_block(text: str) -> bool:
    if TOC_RE.match(text) and count_words(text) <= 12:
        return True
    letters = [c for c in text if c.isalpha()]
    if (letters and count_words(text) <= 20 and not ENACTING_RE.match(text)
            and sum(c.isupper() for c in letters) / len(letters) > 0.7):
        return True                                                    # running header in capitals
    return any(r.search(text) for r in NOISE_BLOCK_RES)


def looks_like_name_list_item(text: str) -> bool:
    """A short line with no verb-like ending, e.g. a country name in a participant list."""
    return count_words(text) <= 8 and not text.rstrip().endswith((".", ";", ":", ","))


# ---------------------------------------------------------------- blocks

@dataclass
class Block:
    text: str
    kind: str                 # "para" (numbered), "item" (list item), "text" (unnumbered paragraph)
    marker: str | None
    level: int
    part: str
    chapter: str | None
    article: str | None
    article_title: str | None
    annex: str | None
    para: str | None
    extra: dict = field(default_factory=dict)


def iter_blocks(body: str, has_articles: bool) -> Iterator[Block]:
    """Walk the Markdown and yield text blocks with their structural position."""
    has_preamble_heading = bool(re.search(r"(?im)^#{1,6}\s*[*_]*preamble[*_]*\s*$", body))
    # text before the first article (treaties, regulations) is preamble; in other texts with a
    # "Preamble" heading, what precedes that heading is publication front matter
    part = "preamble" if has_articles else ("front" if has_preamble_heading else "body")
    chapter = article = article_title = annex = para = None
    after_participants = False
    buf: list[str] = []
    cur: dict = {}

    def flush() -> Iterator[Block]:
        nonlocal buf, cur
        if buf:
            text = clean_inline(" ".join(buf))
            if text:
                yield Block(text=text, **cur)
        buf, cur = [], {}

    def start(kind: str, marker: str | None, level: int) -> None:
        cur.update(kind=kind, marker=marker, level=level, part=part, chapter=chapter, article=article,
                   article_title=article_title, annex=annex, para=para,
                   extra={"after_participants": after_participants})

    pending_title_for: str | None = None   # "Article 5" heading is often followed by its title heading
    last_letter: str | None = None         # last (a), (b) ... marker, to tell letter (i) from roman (i)
    in_picture = False
    for raw in body.splitlines():
        line = raw.rstrip()
        s = line.strip()
        # text that the PDF converter read off pictures (OCR of photos and graphics) is not part of the document
        if "Start of picture text" in s:
            in_picture = "End of picture text" not in s
            continue
        if in_picture:
            in_picture = "End of picture text" not in s
            continue
        if not s:
            yield from flush()
            continue
        plain = clean_inline(s)
        if is_noise_line(plain):
            continue
        hm = HEADING_RE.match(s)
        title = clean_inline(hm.group(2)) if hm else plain
        if not hm and s[:1] in "-*+":                     # "- **Article 23 – Conference of the Parties**"
            inner = clean_inline(s[1:])
            if ARTICLE_RE.match(inner) or CHAPTER_RE.match(inner):
                title = inner
        am, cm, xm = ARTICLE_RE.match(title), CHAPTER_RE.match(title), ANNEX_RE.match(title)
        structural = bool(hm) or ((am or cm or xm) and len(title) < 120 and not title.endswith((".", ";", ":")))
        if structural and (am or cm or xm or PREAMBLE_HEADING_RE.match(title) or hm):
            yield from flush()
            if am:
                article, article_title, para = am.group(1), am.group(2), None
                part, annex = "body", None
                pending_title_for = None if article_title else "article"
            elif xm and (hm or len(title) < 60):
                annex, article, article_title, para = (xm.group(1) or "").upper() or "1", None, xm.group(2), None
                part = "annex"
                pending_title_for = None if article_title else "annex"
            elif cm:
                if part != "annex":
                    chapter = title
                    if has_articles:
                        part = "body"
                pending_title_for = None
            elif PREAMBLE_HEADING_RE.match(title):
                part = "preamble"
            elif pending_title_for == "article" and article and not article_title:
                article_title = title
                pending_title_for = None
            elif pending_title_for == "annex" and not article_title:
                article_title = title
                pending_title_for = None
            elif re.match(r"^\d{1,3}\.\s", title):           # numbered paragraph rendered as heading
                para = title.split(".", 1)[0]
                start("para", para, 0)
                buf.append(title.split(".", 1)[1].strip())
            elif not has_articles and part == "preamble":
                part = "body"                               # any later heading ends the preamble section
            # other headings (document title, section titles) carry no clause text
            continue
        pending_title_for = None
        if ENACTING_RE.match(plain):
            yield from flush()
            start("text", None, 0)
            buf.append(plain)
            yield from flush()
            continue
        indent = len(line) - len(line.lstrip(" "))
        is_bullet = bool(re.match(r"^[-*+]\s", s))
        s = s[:2] + clean_inline(s[2:]) if is_bullet else plain   # "**1.** Adopts" -> "1. Adopts"
        nm = NUM_PARA_RE.match(s)
        lm = LIST_RE.match(s) if is_bullet else None
        if nm:
            yield from flush()
            para = nm.group(1)
            last_letter = None
            start("para", para, 0)
            buf.append(s[nm.end():])
        elif lm:
            yield from flush()
            g = lm.groupdict()
            if g["digit"]:                                  # "- 2 Each Party shall" = numbered paragraph
                para = g["digit"]
                last_letter = None
                start("para", para, 0)
            else:
                marker = g["paren"] or g["letter"] or "-"
                if g["letter"] and indent < 2 and s[lm.end():][:1].islower():
                    # "- a strong commitment": the article "a", not an item letter
                    marker, lm = "-", re.match(r"^[-*+]\s+", s)
                if marker == "-":
                    level = 1 + (indent >= 2)
                elif marker.isdigit():
                    level = 3                                  # "(1)" inside a lettered item
                elif marker in ROMAN and not (marker in ("i", "v", "x") and indent < 2 and last_letter in (
                        {"i": "h", "v": "u", "x": "w"}[marker],)):
                    level = 2                                  # (i), (ii) ... unless an unindented "(i)" follows "(h)"
                else:
                    level = 1
                    last_letter = marker
                start("item", marker, level)
            buf.append(s[lm.end():])
        else:
            if not buf:
                start("text", None, 0)
            buf.append(s)
        if re.match(r"^the countries represented were", plain, re.I):
            after_participants = True
    yield from flush()


def segment_text(body: str, doc_id: str, meta: dict | None = None, min_words: int = 3) -> list[dict]:
    """Return one record per clause of one document."""
    meta = meta or {}
    has_articles = len(re.findall(r"(?im)^#*\s*\**_?(?:article|art\.)\s+\d+", body)) >= 3
    blocks = list(iter_blocks(body, has_articles))

    # running headers: short blocks repeated on several pages
    counts: dict[str, int] = {}
    for b in blocks:
        counts[b.text] = counts.get(b.text, 0) + 1
    blocks = [b for b in blocks if not (counts[b.text] > 1 and count_words(b.text) <= 12
                                        and b.kind == "text" and not b.text.endswith(":"))]

    # paragraphs cut by a page break: the continuation starts in lower case
    merged: list[Block] = []
    for b in blocks:
        if b.kind == "text" and re.match(r"^\d{1,3}\s+[a-z]", b.text):
            b.text = b.text.split(" ", 1)[1]               # page number glued to a continuation line
        if (merged and b.kind == "text" and b.text[:1].islower()
                and not merged[-1].text.rstrip().endswith((".", ";", ":", "!", "?"))):
            merged[-1].text = merged[-1].text.rstrip() + " " + b.text
        else:
            merged.append(b)

    rows: list[dict] = []
    levels: list[int] = []
    kinds: list[str] = []
    since = 0                                  # first row of the current article or annex
    last_article = object()
    for b in merged:
        if count_words(b.text) < min_words and not (b.extra.get("after_participants")):
            continue
        if (b.article, b.annex) != last_article:
            since, last_article = len(rows), (b.article, b.annex)
        idx = len(rows) + 1
        # lead-in of a list item: the nearest earlier block of a lower level that ends with ":"
        # (an unnumbered sentence between items does not interrupt the list); if none does, the
        # nearest lower-level block. The search stops at the start of the numbered paragraph.
        cap = None
        if b.kind == "item":
            fallback = None
            for j in range(len(rows) - 1, since - 1, -1):
                if levels[j] < b.level:
                    if fallback is None:
                        fallback = j
                    if rows[j]["text"].rstrip().endswith((":", "：")):
                        cap = rows[j]["clause_id"]
                        break
                if kinds[j] == "para" and levels[j] == 0:
                    break
            if cap is None and fallback is not None:
                cap = rows[fallback]["clause_id"]
        levels.append(b.level)
        kinds.append(b.kind)

        if b.part == "annex":
            ctype = "annex"
        elif b.part == "front":
            ctype = "noise"
        elif is_noise_block(b.text) or (b.extra.get("after_participants") and looks_like_name_list_item(b.text)):
            ctype = "noise"
        elif ENACTING_RE.match(b.text) or (b.part == "preamble" and (has_articles or b.kind == "text")):
            ctype = "preamble"
        elif not has_articles and b.kind == "text" and starts_preambular(b.text):
            ctype = "preamble"
        else:
            ctype = "operative"
        heading = None
        if b.article:
            heading = f"Article {b.article}" + (f" – {b.article_title}" if b.article_title else "")
        elif b.annex:
            heading = f"Annex {b.annex}" + (f" – {b.article_title}" if b.article_title else "")
        rows.append({
            "clause_id": f"{doc_id}::{idx:04d}", "doc_id": doc_id, "clause_index": idx,
            "part": b.part, "chapter": b.chapter, "article": b.article, "annex": b.annex,
            "heading": heading, "para": b.para if b.kind != "text" or b.part == "body" else None,
            "item": b.marker if b.kind == "item" else None, "level": b.level, "cap_id": cap,
            "clause_type": ctype, "n_words": count_words(b.text), "text": b.text,
            **{k: meta.get(k) for k in ("mechanism_id", "doc_type", "stage", "date", "language")},
        })
    # a lead-in that ends with ":" is the reference point for its items; items without one keep None
    return rows


def segment_file(path: str | Path, min_words: int = 3) -> list[dict]:
    meta, body = read_markdown(path)
    doc_id = meta.get("doc_id") or Path(path).stem
    return segment_text(body, doc_id, meta, min_words=min_words)


def segment_corpus(paths: Iterable[str | Path], min_words: int = 3) -> pd.DataFrame:
    rows: list[dict] = []
    for p in paths:
        rows.extend(segment_file(p, min_words=min_words))
    return pd.DataFrame(rows)
