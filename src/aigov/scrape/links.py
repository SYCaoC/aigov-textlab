"""Extract document links from an HTML page (standard library only)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin


@dataclass(frozen=True)
class Link:
    url: str
    text: str
    context: str = ""   # nearest preceding heading or bold text, e.g. "7th Meeting, 24-26 October 2023"


class _LinkParser(HTMLParser):
    CONTEXT_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "strong", "b"}

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: list[Link] = []
        self._href: str | None = None
        self._text: list[str] = []
        self._ctx_tag: str | None = None
        self._ctx_buf: list[str] = []
        self.context = ""

    def handle_starttag(self, tag, attrs):
        if tag == "base":
            href = dict(attrs).get("href")
            if href:
                self.base_url = urljoin(self.base_url, href)
        elif tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("javascript:", "mailto:", "#")):
                self._href, self._text = href, []
        elif tag in self.CONTEXT_TAGS and self._href is None:
            self._ctx_tag, self._ctx_buf = tag, []

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            url = urldefrag(urljoin(self.base_url, self._href.strip()))[0]
            text = re.sub(r"\s+", " ", "".join(self._text)).strip()
            self.links.append(Link(url, text, self.context))
            self._href = None
        elif tag == self._ctx_tag:
            ctx = re.sub(r"\s+", " ", "".join(self._ctx_buf)).strip()
            if ctx:
                self.context = ctx[:200]
            self._ctx_tag = None

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)
        elif self._ctx_tag is not None:
            self._ctx_buf.append(data)


def extract_links(html: str, base_url: str, url_pattern: str | None = None,
                  text_pattern: str | None = None, exclude_pattern: str | None = None,
                  same_domain: bool = False) -> list[Link]:
    """All unique links, optionally filtered by regexes on URL and link text.

    Patterns are case-insensitive. ``text_pattern`` is matched against the
    link text *or* its context (nearest heading/bold text before the link).
    """
    parser = _LinkParser(base_url)
    parser.feed(html)
    url_re = re.compile(url_pattern, re.I) if url_pattern else None
    text_re = re.compile(text_pattern, re.I) if text_pattern else None
    excl_re = re.compile(exclude_pattern, re.I) if exclude_pattern else None
    domain = re.sub(r"^www\.", "", re.sub(r"^https?://", "", base_url).split("/")[0])
    out, seen = [], set()
    for link in parser.links:
        if not link.url.startswith(("http://", "https://")) or link.url in seen:
            continue
        if url_re and not url_re.search(link.url):
            continue
        if text_re and not (text_re.search(link.text) or text_re.search(link.context)):
            continue
        if excl_re and (excl_re.search(link.url) or excl_re.search(link.text)):
            continue
        if same_domain and domain not in link.url:
            continue
        seen.add(link.url)
        out.append(link)
    return out
