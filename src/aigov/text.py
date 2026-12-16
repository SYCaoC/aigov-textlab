"""Language-agnostic text utilities (Latin-script and Chinese)."""

from __future__ import annotations

import re

CJK = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
CJK_RE = re.compile(f"[{CJK}]")
LATIN_WORD_RE = re.compile(rf"[^\W{CJK}_]+(?:['’\-][^\W{CJK}_]+)*")
TOKEN_RE = re.compile(rf"[{CJK}]|[^\W{CJK}_]+")

_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_EMPH = re.compile(r"\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)|`")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[\"'“(\[A-Z0-9])|(?<=[。！？；])|\n+")


def has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text))


def count_tokens(text: str) -> int:
    """Count Latin-script words plus individual CJK characters."""
    return len(CJK_RE.findall(text)) + len(LATIN_WORD_RE.findall(text))


def tokenize(text: str) -> list[str]:
    """Lower-cased tokens: Latin words and single CJK characters."""
    return TOKEN_RE.findall(text.lower())


def strip_markdown(text: str) -> str:
    """Remove inline Markdown (links, emphasis, code ticks) and squash whitespace."""
    text = _MD_LINK.sub(r"\1", text)
    text = _MD_EMPH.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def split_sentences(text: str) -> list[str]:
    """Rough sentence splitter that works for English, French and Chinese."""
    return [s.strip() for s in _SENT_SPLIT.split(text) if s and s.strip()]


def lang_key(language: str | None, available: list[str] | tuple[str, ...]) -> str:
    """Map a language tag (e.g. 'zh-CN', 'en') onto an available lexicon key."""
    lang = (language or "en").lower()
    if lang in available:
        return lang
    short = lang.split("-")[0].split("_")[0]
    if short in available:
        return short
    if "en" in available:
        return "en"
    return available[0]
