"""Deontic modality and hedging analysis (method B2).

For every clause this module records:

- ``modal_primary``: strength (0-3) of the strongest deontic marker (codebook
  v0.2, decision D21); ``modal_first`` keeps the first marker.
- ``modal_max``: strongest deontic marker anywhere in the clause.
- ``hedge_count`` / ``hedge_density``: qualifiers that condition or weaken
  the obligation, per clause and per 100 tokens, with per-category counts.

These are automatic proxies. They support, but do not replace, the manual
OPD coding in ``aigov.opd``.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .io import load_yaml
from .lexicon import Entry, Hit, Lexicon
from .text import count_tokens, lang_key


class HedgeAnalyzer:
    def __init__(self, config: dict[str, Any] | None = None, config_path: str | None = None,
                 rules: str | None = None):
        from .rules import RULES_VERSION, V03_TERMS, V04_TERMS
        self.rules = rules or RULES_VERSION
        cfg = config or load_yaml(config_path, "hedges.yaml")
        self.languages = tuple(cfg.keys())
        self.modals: dict[str, Lexicon] = {}
        self.hedges: dict[str, Lexicon] = {}
        hedge_cats: set[str] = set()
        for lang, spec in cfg.items():
            entries = [
                Entry(str(term), str(level), float(level))
                for level, terms in spec["modals"].items()
                for term in terms
                if (self.rules >= "0.3" or str(term) not in V03_TERMS)
                and (self.rules >= "0.4" or str(term) not in V04_TERMS)
            ]
            self.modals[lang] = Lexicon(entries)
            self.hedges[lang] = Lexicon.from_mapping(spec["hedges"])
            hedge_cats.update(spec["hedges"].keys())
        self.hedge_categories = sorted(hedge_cats)

    def analyze(self, text: str, language: str | None = "en") -> dict[str, Any]:
        lang = lang_key(language, self.languages)
        modal_hits = self.modals[lang].find(text)
        hedge_hits = self.hedges[lang].find(text)
        n_tokens = max(count_tokens(text), 1)
        v03 = self.rules >= "0.3"
        v04 = self.rules >= "0.4"
        if v03:
            modal_hits = [h for h in modal_hits if not _discounted(text, h)]
        if v04:
            # "reiterate our (strong) commitment to" outranks the literal "reiterate" (0): rule 14
            modal_hits += [Hit(m.start(), m.end(), m.group(0), "restated commitment", "2", 2.0)
                           for m in RESTATED_COMMITMENT.finditer(text)]
            modal_hits = sorted((h for h in modal_hits if not _discounted_v04(text, h)), key=lambda h: h.start)
        levels = [int(float(h.category)) for h in modal_hits]
        deferential = [h for h in hedge_hits if h.category in DEFERENCE_CATEGORIES]
        if v04:
            # codebook v0.3 rule 2 (D34, D38): a level-3 marker whose sentence carries a
            # domestic-law or discretion qualifier counts as 2
            levels = [2 if lv == 3 and _deferential_sentence(text, h.start) else lv
                      for lv, h in zip(levels, modal_hits)]
        elif v03 and levels and max(levels) == 3 and deferential and all(
                int(float(h.category)) < 3 or _hedged_obligation(text, h, deferential) for h in modal_hits):
            levels = [2 if lv == 3 else lv for lv in levels]   # "shall, as appropriate" (codebook rule 2)
        out: dict[str, Any] = {
            # v0.2 (D21): strength = strongest action requirement in the clause; the first
            # marker is kept as modal_first for comparison with the earlier rule
            "modal_primary": max(levels) if levels else 0,
            "modal_first": levels[0] if levels else 0,
            "modal_max": max(levels) if levels else 0,
            "n_modals": len(levels),
            "modal_terms": "; ".join(h.text.lower() for h in modal_hits),
            "hedge_count": len(hedge_hits),
            "hedge_density": round(100 * len(hedge_hits) / n_tokens, 3),
            "hedge_terms": "; ".join(h.text.lower() for h in hedge_hits),
        }
        for cat in self.hedge_categories:
            out[f"hedge_{cat}"] = sum(1 for h in hedge_hits if h.category == cat)
        return out

    def annotate(self, clauses: pd.DataFrame, text_col: str = "text",
                 lang_col: str = "language", inherit: bool | str = True) -> pd.DataFrame:
        """Return ``clauses`` with modality and hedging columns added.

        ``inherit`` controls how list items without a marker of their own take the strength
        of their lead-in (codebook rule 6):

        - ``True`` (default): :func:`inherit_cap` when the clauses carry the ``cap_id`` written by
          the v0.3 segmenter, otherwise :func:`inherit_chapeau`. Since 2026-12-09 (decision D44)
          this is the default for every rules version: v0.2's own lead-in rule reads paragraph
          numbers and punctuation and, on the v0.3 segmentation, often fails to pass a lead-in's
          level to its list items (codebook rule 6);
        - ``"chapeau"``: :func:`inherit_chapeau` even when ``cap_id`` is present. With rules v0.2
          this reproduces the pipeline evaluated under the pre-registered rule on test set C
          (weighted kappa 0.538; docs/validation.md);
        - ``"cap"``: :func:`inherit_cap` (the default whenever ``cap_id`` is present);
        - ``False``: no inheritance.
        """
        if clauses.empty:
            return clauses.copy()
        langs = clauses[lang_col] if lang_col in clauses else pd.Series("en", index=clauses.index)
        records = [self.analyze(str(t), l if isinstance(l, str) else "en")
                   for t, l in zip(clauses[text_col], langs)]
        extra = pd.DataFrame(records, index=clauses.index)
        base = clauses.drop(columns=[c for c in extra.columns if c in clauses.columns])
        out = pd.concat([base, extra], axis=1)
        if not inherit:
            return out
        if inherit == "cap" and "cap_id" not in out:
            raise ValueError('inherit="cap" needs the cap_id column written by aigov.segmentation')
        if inherit == "chapeau" or "cap_id" not in out:
            return inherit_chapeau(out, bullets=self.rules >= "0.3")
        return inherit_cap(out)      # lead-ins recorded by the v0.3 segmenter (D32, D44)


ITEM_RE = re.compile(r"^(?:[a-z]{1,2}|[ivxl]{1,5})$")


# ---------------------------------------------------------------------------
# v0.3 rules (2026-11-21), developed on training set B and the pilot only (D25)
# ---------------------------------------------------------------------------
DEFERENCE_CATEGORIES = {"conditional", "discretionary", "domestic_deference"}
EPISTEMIC_MAY = re.compile(
    r"\bmay\s+(?:also\s+|thus\s+|well\s+|not\s+)?(?:be|have|help|include|vary|occur|arise|result|lead|affect|"
    r"pose|cause|need|contribute|differ|exist|become|prove|take\s+their\s+own)\b", re.IGNORECASE)
ACK_THAT = re.compile(r"\b(?:recogni[sz]e[sd]?|note[sd]?|acknowledge[sd]?|re-?affirm(?:s|ed)?|affirm(?:s|ed)?|stress(?:es|ed)?|"
                      r"emphasi[sz]e[sd]?|underline[sd]?|welcome[sd]?|reiterate[sd]?|believe[sd]?|consider(?:s|ed)?)\s+that\b",
                      re.IGNORECASE)
RELATIVE_BEFORE = re.compile(r"\b(?:that|which|who)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)
SENT_END = re.compile(r"(?<=[.;!?])\s+")


def _sentence_bounds(text: str, pos: int) -> tuple[int, int]:
    start = 0
    for m in SENT_END.finditer(text):
        if m.end() <= pos:
            start = m.end()
        else:
            return start, m.start()
    return start, len(text)


def _discounted(text: str, hit) -> bool:
    """True if a deontic marker does not address anyone (codebook rules 9 and 1):

    - epistemic "may" ("rights may be affected", "approaches may help");
    - a marker inside the content of an acknowledgement ("We recognize that
      governance must remain global");
    - a marker in a relative clause ("capacity-building that is required to").
    """
    term = hit.text.lower()
    if term == "may" and EPISTEMIC_MAY.match(text, hit.start):
        return True
    if int(float(hit.category)) == 0:
        return False
    s0, _ = _sentence_bounds(text, hit.start)
    before = text[s0:hit.start]
    if ACK_THAT.search(before):
        return True
    if term in ("is required to", "are required to", "must", "will", "should") and RELATIVE_BEFORE.search(before):
        return True
    return False


def _hedged_obligation(text: str, hit, deferential) -> bool:
    """A level-3 marker counts as hedged if a deference qualifier sits in the same sentence."""
    if int(float(hit.category)) < 3:
        return True
    s0, s1 = _sentence_bounds(text, hit.start)
    return any(s0 <= h.start <= s1 for h in deferential)


# ---------------------------------------------------------------------------
# v0.4 rules (2026-12-08): codebook v0.3 final (D34, D38), developed on the
# 500-clause development set only (D29)
# ---------------------------------------------------------------------------
RESTATED_COMMITMENT = re.compile(r"\b(?:reiterate[sd]?|express(?:es|ed)?)\s+(?:our|their|its)\s+(?:\w+\s+){0,2}commitments?\b",
                                 re.IGNORECASE)
V04_DEFERENCE = re.compile(
    r"\b(?:domestic|national)\s+(?:law|laws|legislation|legal\s+(?:system|systems|framework|order))\b"
    r"|\bdomestic\s+and\s+international\s+legal\s+obligations\b"
    r"|\b(?:as|where|when|if)\s+(?:may\s+be\s+)?(?:appropriate|applicable)\b"
    r"|\bas\s+(?:may\s+be\s+)?necessary\b|\bwhere\s+necessary\b"
    r"|\bas\s+(?:it|they)\s+(?:considers?|deems?)\s+(?:necessary|appropriate)\b"
    r"|\bin\s+a\s+manner\s+(?:it\s+considers\s+)?appropriate\b"
    r"|\bto\s+the\s+extent\s+(?:possible|practicable|feasible|appropriate)\b"
    r"|\bwhere\s+(?:feasible|possible|relevant)\b|\bapplicable\s+law\b|\bnational\s+circumstances\b"
    r"|\bown\s+legal\s+system\b",
    re.IGNORECASE)
NEGATED_BEFORE = re.compile(r"\b(?:not|nor\s+do\s+(?:we|they)|nor|never|no\s+longer)\s+(?:\w+\s+){0,1}$", re.IGNORECASE)
NEGATABLE = ("seek to", "seeks to", "aim to", "aims to", "intend to", "intends to", "commit to", "commits to", "strive to")
SUBORDINATE_BEFORE = re.compile(r"\b(?:that|which|who|how|whether)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)
SCOPE_CLAUSE = re.compile(r"^\W*(?:\d+\W*)?(?:this|the)\s+(?:convention|regulation|framework convention|recommendation|"
                          r"provisions?\s+of\s+this\s+\w+)\s+(?:shall|does)\s+(?:not\s+)?apply\b", re.IGNORECASE)
FINAL_CLAUSE = re.compile(r"\b(?:shall\s+(?:be\s+deposited|enter\s+into\s+force|be\s+open\s+for\s+signature|"
                          r"be\s+subject\s+to)|is\s+subject\s+to\s+(?:ratification|acceptance|approval))\b", re.IGNORECASE)
OUGHT_STATE = re.compile(r"^(?:our|the|this|these|such|all|international|global|digital|internet|ai|artificial|"
                         r"governance|cooperation)\b[^.;:]*?\b(?:must|should|shall)\s+(?:be|remain)\b", re.IGNORECASE)
ACTOR_WORD = re.compile(r"\b(?:we|parties|party|states|member\s+states|governments?|organi[sz]ations|adherents|"
                        r"actors|providers|users|deployers|signatories|countries|members|leaders)\b", re.IGNORECASE)


def _deferential_sentence(text: str, pos: int) -> bool:
    s0, s1 = _sentence_bounds(text, pos)
    return bool(V04_DEFERENCE.search(text[s0:s1 + 1]))


def _discounted_v04(text: str, hit) -> bool:
    """Markers that do not require anything of an actor (codebook v0.3 rules 3, 9 and 14)."""
    lvl = int(float(hit.category))
    if lvl == 0:
        return False
    term = hit.text.lower()
    s0, s1 = _sentence_bounds(text, hit.start)
    sent, before = text[s0:s1 + 1], text[s0:hit.start]
    if SCOPE_CLAUSE.search(sent) and lvl == 3:
        return True                                   # rule 3 / 14: scope provision
    if FINAL_CLAUSE.search(text[hit.start:hit.start + 60]):
        return True                                   # rule 14: procedural final clause
    if term in NEGATABLE and NEGATED_BEFORE.search(before):
        return True                                   # rule 14: negated marker
    if term not in ("shall", "shall not", "must", "must not") and SUBORDINATE_BEFORE.search(before):
        return True                                   # rules 9, 14: marker inside a relative or subordinate clause
    if term in ("must", "should", "shall") and OUGHT_STATE.match(sent.strip()) \
            and not ACTOR_WORD.search(sent[:max(0, hit.start - s0)]):
        return True                                   # rule 9: ought-state of an abstract subject
    return False


NUMBERED_IMPERATIVE = re.compile(r"^\(?\d{1,2}[.)]?\s+[A-Z][a-z]+\b(?!\s+(?:is|are|was|were|has|have)\b)")
EXPLAINS_ITEM = re.compile(r"^(?:this|these|such)\s+(?:\w+\s+){0,2}(?:includes?|may\s+include|could\s+include|involves?)\b",
                           re.IGNORECASE)


def inherit_cap(df: pd.DataFrame) -> pd.DataFrame:
    """Items with no marker of their own take the strength of their lead-in (codebook rule 6).

    Uses the ``cap_id`` recorded by the v0.3 segmenter (D32). Lead-ins are resolved first,
    so nested items inherit through their own lead-in. An inherited 3 drops to 2 when the
    item itself carries a domestic-law or discretion qualifier (rule 2, D34).
    """
    out = df.copy()
    level = dict(zip(out["clause_id"], out["modal_primary"].astype(int)))
    src = {cid: ("own" if lv > 0 else "none") for cid, lv in level.items()}
    caps = dict(zip(out["clause_id"], out["cap_id"]))
    texts = dict(zip(out["clause_id"], out["text"].astype(str)))

    def resolve(cid, depth=0):
        if level.get(cid, 0) > 0 or depth > 6:
            return level.get(cid, 0)
        cap = caps.get(cid)
        if cap is None or (isinstance(cap, float) and pd.isna(cap)) or cap not in level:
            return level.get(cid, 0)
        lv = resolve(cap, depth + 1)
        if lv == 3 and V04_DEFERENCE.search(texts[cid]):
            lv = 2
        if lv > 0:
            level[cid] = lv
            src[cid] = "cap"
        return lv

    for cid in out["clause_id"]:
        resolve(cid)
    # Numbered imperative lists that the segmenter does not link ("... the following actions:"
    # then "1 Take ...", "2 Develop ..."), and sentences that explain an item ("This includes ...")
    # inherit from the open lead-in or the current item (rules 6 and 14).
    open_lv, item_lv, last_doc, last_head = 0, 0, None, None
    for cid, doc, head, text in zip(out["clause_id"], out["doc_id"], out.get("heading", pd.Series(None, index=out.index)),
                                    out["text"].astype(str)):
        t = text.strip()
        head = None if head is None or (isinstance(head, float) and pd.isna(head)) else head
        if doc != last_doc or head != last_head:
            open_lv, item_lv = 0, 0
        last_doc, last_head = doc, head
        own = level[cid]
        if NUMBERED_IMPERATIVE.match(t) and open_lv > 0:
            if own == 0:
                level[cid], src[cid] = open_lv, "cap"
            item_lv = level[cid]
            continue
        if EXPLAINS_ITEM.match(t) and item_lv > 0:
            if own == 0:
                level[cid], src[cid] = item_lv, "cap"
            continue
        if t.endswith((":", "：")) and own > 0 and (caps.get(cid) is None or pd.isna(caps.get(cid))):
            open_lv, item_lv = own, 0
    out["modal_primary"] = out["clause_id"].map(level)
    out["modal_max"] = [max(int(a), int(b)) for a, b in zip(out["modal_max"], out["modal_primary"])]
    out["modal_source"] = out["clause_id"].map(src)
    return out


NON_TERMINAL_END = (",", ";", "; and", ", and", " and", "; or", ", or", " or")


def inherit_chapeau(df: pd.DataFrame, bullets: bool = False) -> pd.DataFrame:
    """List items with no deontic marker take the strength of their chapeau (codebook rule 6).

    A chapeau is a clause that ends with a colon ("11. We commit, by 2030, to:").
    While a chapeau is open, a following clause counts as one of its items if
    any of these holds (v0.2, from the 2026-11-08 validation):

    - it carries a list marker: ``(a)``, ``a.``, ``(iv)``, ``-``;
    - it starts in lower case ("support Ukraine ...", "a. apply ...");
    - it ends without terminal punctuation (",", ";", "and", "or");
    - it is numbered below the chapeau's own number, or 1, 2, 3 ... in sequence
      when the chapeau is unnumbered ("7. ... the following objectives:" then (1), (2)).

    Items keep their own marker when they have one (rule: own marker first).
    Any other clause, a new heading or a new document closes the chapeau.
    ``modal_source`` records 'own', 'chapeau' or 'none'.
    """
    if df.empty or "para" not in df or "doc_id" not in df:
        return df.assign(modal_source=None) if df.empty else df
    out = df.copy()
    src = ["own" if m > 0 else "none" for m in out["modal_primary"]]
    level, number, expect, last_doc, last_heading = 0, None, 1, None, None
    for pos, (i, r) in enumerate(out.iterrows()):
        para = str(r["para"]) if pd.notna(r["para"]) and r["para"] is not None else ""
        text = str(r["text"]).strip()
        heading = r.get("heading")
        if r["doc_id"] != last_doc or heading != last_heading:
            level, number, expect = 0, None, 1
        last_doc, last_heading = r["doc_id"], heading
        is_item = False
        if level > 0:
            if ITEM_RE.match(para) or para == "-" or (bullets and bool(r.get("bullet", False))):
                is_item = True
            elif para.isdigit():
                n = int(para)
                is_item = (n < number) if number is not None else (n == expect)
                if is_item:
                    expect = n + 1
            elif text[:1].islower() or text.endswith(NON_TERMINAL_END):
                is_item = True
        if is_item:
            if r["modal_primary"] == 0:
                out.at[i, "modal_primary"] = level
                out.at[i, "modal_max"] = max(int(r["modal_max"]), level)
                src[pos] = "chapeau"
            continue
        if text.endswith((":", "：")):
            level = int(r["modal_primary"])
            number = int(para) if para.isdigit() else None
            expect = 1
        else:
            level, number, expect = 0, None, 1
    out["modal_source"] = src
    return out


def hedge_summary(annotated: pd.DataFrame, by: tuple[str, ...] = ("mechanism_id", "doc_id"),
                  operative_only: bool = True) -> pd.DataFrame:
    """Document-level summary of modality and hedging."""
    df = annotated
    if operative_only and "clause_type" in df:
        df = df[df["clause_type"] == "operative"]
    keys = [k for k in by if k in df.columns]
    grouped = df.groupby(keys, dropna=False)
    out = grouped.agg(
        n_clauses=("clause_id", "count"),
        mean_modal_primary=("modal_primary", "mean"),
        share_binding=("modal_primary", lambda s: (s == 3).mean()),
        share_no_modal=("modal_primary", lambda s: (s == 0).mean()),
        total_hedges=("hedge_count", "sum"),
        share_hedged=("hedge_count", lambda s: (s > 0).mean()),
        mean_hedge_density=("hedge_density", "mean"),
    ).reset_index()
    return out.round(3)
