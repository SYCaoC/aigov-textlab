"""Structure-preserving HTML to Markdown for document pages.

trafilatura extracts the main text well but can drop headings and list structure.
For official documents those carry meaning (section titles, enumerated commitments),
so this converter keeps them:

- the page title (``<p class="title">`` or ``<h1 class="title">``) becomes ``#``;
- ``<h1>`` section headings become ``##``, ``<h2>`` become ``###`` (and so on);
- ``<li>`` items become ``- `` bullets (nested lists indented), ``<ol>`` items ``1.``;
- ``<b>``/``<strong>`` become ``**bold**``, ``<i>``/``<em>`` become ``*italic*``;
- navigation, scripts, layout tables and "back to top" links are dropped.

Content starts at the first title element and ends at the last ``Source:`` line
(kept as provenance) or the page footer.
"""

from __future__ import annotations

import html as htmlmod
import re
from html.parser import HTMLParser

SKIP = {"script", "style", "form", "head", "title", "noscript", "table"}   # void tags (img, input) never close
BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "div", "blockquote", "tr"}


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str]] = []   # (kind, text)
        self.buf: list[str] = []
        self.kind = "p"
        self.skip = 0
        self.lists: list[str] = []
        self.started = False

    def _flush(self):
        text = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.buf)).strip()
        text = re.sub(r"\s*\n\s*", " ", text)
        text = re.sub(r"\*\*\s*\*\*", "", text).strip()
        if text and self.started:
            self.blocks.append((self.kind, text))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        cls = (a.get("class") or "").lower()
        if tag in BLOCK or tag in ("ul", "ol"):
            self._flush()
        if tag in ("ul", "ol"):
            self.lists.append(tag)
            return
        if not self.started and (cls == "title" and tag in ("p", "h1")):
            self.started = True
        if tag == "li":
            depth = max(len(self.lists) - 1, 0)
            marker = "1." if self.lists and self.lists[-1] == "ol" else "-"
            self.kind = "li:" + "  " * depth + marker
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.kind = "title" if cls == "title" else f"h{tag[1]}"
        elif tag == "p":
            if self.kind.startswith("li:") and self.buf == []:
                pass                    # <li><p>..</p></li>: keep the bullet
            else:
                self.kind = {"title": "title", "subtitle": "subtitle", "nav": "skip"}.get(cls, "p")
        elif tag in ("b", "strong"):
            self.buf.append("**")
        elif tag in ("i", "em"):
            self.buf.append("*")
        elif tag == "br":
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(self.skip - 1, 0)
            return
        if self.skip:
            return
        if tag in ("b", "strong"):
            self.buf.append("**")
        elif tag in ("i", "em"):
            self.buf.append("*")
        elif tag in ("ul", "ol"):
            self._flush()
            if self.lists:
                self.lists.pop()
            self.kind = "p"
        elif tag in BLOCK:
            keep_li = tag == "p" and self.kind.startswith("li:")
            self._flush()
            if not keep_li:
                self.kind = "p"

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def read_html(path) -> str:
    """Decode an HTML file: UTF-8 if valid, else the declared charset, else Windows-1252.

    Reading a Latin-1 page as UTF-8 with errors ignored silently drops accented
    letters ("Côte d'Ivoire" becomes "Cte d'Ivoire").
    """
    from pathlib import Path
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        m = re.search(rb'charset=["\']?([\w-]+)', raw[:4096], re.I)
        for enc in ([m.group(1).decode()] if m else []) + ["cp1252", "latin-1"]:
            try:
                # Windows-1252 is a superset of ISO-8859-1 for printable characters
                return raw.decode("cp1252" if enc.lower() in ("iso-8859-1", "latin-1", "latin1") else enc)
            except (UnicodeDecodeError, LookupError):
                continue
    return raw.decode("utf-8", errors="replace")


def has_document_title(html: str) -> bool:
    return bool(re.search(r'<(?:p|h1)[^>]*class="title"', html, re.I))


def structured_html_to_markdown(html: str) -> str:
    p = _Parser()
    p.feed(html)
    p._flush()
    blocks = [(k, t) for k, t in p.blocks if k != "skip"]
    # end of content: last "Source:" line, otherwise drop trailing site furniture
    end = max((i for i, (_, t) in enumerate(blocks) if t.lower().startswith("source:")), default=len(blocks) - 1)
    blocks = blocks[:end + 1]
    lines: list[str] = []
    for kind, text in blocks:
        if text.strip("[] ").lower() in ("back to top", "pdf") or not re.search(r"\w", text):
            continue
        text = re.sub(r"\s*\[pdf\]\s*$", "", text, flags=re.I).strip()
        if kind == "title":
            lines.append(f"# {text}")
        elif kind == "subtitle":
            lines.append(f"*{text}*")
        elif kind.startswith("h"):
            level = min(int(kind[1]) + 1, 6)
            lines.append(f"{'#' * level} {text}")
        elif kind.startswith("li:"):
            lines.append(f"{kind[3:]} {text}")
        else:
            lines.append(text)
    # bullets of one list stay together (single newline), other blocks are paragraphs
    out: list[str] = []
    for i, line in enumerate(lines):
        if i and line.lstrip().startswith(("- ", "1. ")) and lines[i - 1].lstrip().startswith(("- ", "1. ")):
            out.append("\n" + line)
        else:
            out.append(("\n\n" if i else "") + line)
    return htmlmod.unescape("".join(out)).strip() + "\n"
