"""Sovereignty Model Congruence Index (SMCI).

Pipeline
--------
1. ``count_documents``      dictionary counts per position document
2. ``assign_to_mechanisms`` keep only participants' texts from the window before t0
                         (or before negotiation start, as a robustness check)
3. ``actor_profiles``       sum counts per (mechanism, actor) -> shares
4. ``mechanism_scores``     SMCI, dominance index, coverage, scenarios

Measures
--------
SMCI (congruence, primary)
    1 - mean pairwise total-variation distance between participants'
    share vectors. TV(i, j) = 0.5 * sum_k |s_ik - s_jk|. Range 0..1.
    Measures how similar participants are to each other.

Dominance (HHI, secondary)
    Herfindahl index of the mechanism-mean shares, rescaled to 0..1:
    (sum_k S_k^2 - 1/3) / (2/3). Measures whether one sovereignty model
    dominates the mechanism's pooled discourse. NOT a congruence measure:
    two fully opposed participants and two identical mixed participants can
    receive the same HHI.

Missing participants (no eligible text, or fewer than ``min_hits`` hits)
are reported through the coverage rate and three imputation scenarios:
``optimistic`` (missing = observed mean profile), ``uniform`` (1/3 each)
and ``pessimistic`` (missing = the pure single-model profile that yields the
lowest SMCI). These are sensitivity scenarios, not strict mathematical bounds.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

from .io import Document, load_yaml
from .lexicon import Lexicon
from .text import count_tokens, lang_key, split_sentences

CATEGORIES = ("individual", "corporate", "state")


# --------------------------------------------------------------------------
# Dictionary
# --------------------------------------------------------------------------
class SovereigntyDictionary:
    def __init__(self, config: dict[str, Any] | None = None, config_path: str | None = None):
        cfg = config or load_yaml(config_path, "sovereignty_dictionary.yaml")
        self.version = str(cfg.get("meta", {}).get("version", "unknown"))
        self.lexicons = {lang: Lexicon.from_mapping(spec) for lang, spec in cfg["lexicon"].items()}
        for lang, lex in self.lexicons.items():
            missing = set(CATEGORIES) - set(lex.categories)
            if missing:
                raise ValueError(f"Dictionary for '{lang}' lacks categories: {missing}")
        self.ai_keywords = {
            lang: Lexicon.from_mapping({"ai": terms}) for lang, terms in cfg.get("ai_keywords", {}).items()
        }
        self.languages = tuple(self.lexicons.keys())

    def ai_passages(self, text: str, language: str | None = "en", window: int = 1) -> str:
        """Sentences mentioning AI plus ``window`` neighbouring sentences."""
        lang = lang_key(language, tuple(self.ai_keywords) or self.languages)
        lex = self.ai_keywords.get(lang)
        if lex is None:
            return text
        sents = split_sentences(text)
        keep: set[int] = set()
        for i, s in enumerate(sents):
            if lex.find(s):
                keep.update(range(max(0, i - window), min(len(sents), i + window + 1)))
        return " ".join(sents[i] for i in sorted(keep))

    def count(self, text: str, language: str | None = "en") -> dict[str, Any]:
        lex = self.lexicons[lang_key(language, self.languages)]
        hits = lex.find(text)
        weighted = {c: 0.0 for c in CATEGORIES}
        raw = {c: 0 for c in CATEGORIES}
        for h in hits:
            weighted[h.category] += h.weight
            raw[h.category] += 1
        terms = Counter(f"{h.category}:{h.text.lower()}" for h in hits)
        return {"weighted": weighted, "raw": raw, "terms": terms, "n_hits": len(hits)}


# --------------------------------------------------------------------------
# Index formulas
# --------------------------------------------------------------------------
def shares_from_counts(counts: Sequence[float]) -> np.ndarray | None:
    arr = np.asarray(counts, dtype=float)
    total = arr.sum()
    return None if total <= 0 else arr / total


def tv_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(0.5 * np.abs(np.asarray(a) - np.asarray(b)).sum())


def smci_pairwise(profiles: Iterable[np.ndarray | None]) -> float:
    """1 - mean pairwise total-variation distance (NaN if < 2 profiles)."""
    valid = [np.asarray(p, dtype=float) for p in profiles if p is not None]
    if len(valid) < 2:
        return float("nan")
    return 1.0 - float(np.mean([tv_distance(a, b) for a, b in combinations(valid, 2)]))


def dominance_hhi(profiles: Iterable[np.ndarray | None], normalize: bool = True) -> float:
    valid = [np.asarray(p, dtype=float) for p in profiles if p is not None]
    if not valid:
        return float("nan")
    mean = np.mean(valid, axis=0)
    h = float((mean ** 2).sum())
    k = len(mean)
    return (h - 1 / k) / (1 - 1 / k) if normalize else h


def impute_scenarios(observed: list[np.ndarray], n_missing: int) -> dict[str, float]:
    """SMCI under three imputation scenarios for missing participants."""
    if not observed:
        return {"smci_optimistic": np.nan, "smci_uniform": np.nan, "smci_pessimistic": np.nan}
    mean = np.mean(observed, axis=0)
    k = len(mean)
    vertices = [np.eye(k)[i] for i in range(k)]
    return {
        "smci_optimistic": smci_pairwise(observed + [mean] * n_missing),
        "smci_uniform": smci_pairwise(observed + [np.full(k, 1 / k)] * n_missing),
        # worst case among "all missing participants hold one pure model"
        "smci_pessimistic": min(smci_pairwise(observed + [v] * n_missing) for v in vertices),
    }


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------
def _as_list(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return [v.strip() for v in str(value).split(";") if v.strip()]


def count_documents(docs: Iterable[Document], dictionary: SovereigntyDictionary,
                    ai_filter: bool = True, window: int = 1) -> pd.DataFrame:
    rows = []
    for doc in docs:
        text = doc.text
        passage = dictionary.ai_passages(text, doc.language, window) if ai_filter else text
        res = dictionary.count(passage, doc.language)
        row = {
            "doc_id": doc.doc_id,
            "actor": doc.get("actor"),
            "mechanism_id": ";".join(_as_list(doc.get("mechanism_id"))) or None,
            "date": pd.to_datetime(doc.get("date"), errors="coerce"),
            "language": doc.language,
            "n_tokens_full": count_tokens(text),
            "n_tokens_analysed": count_tokens(passage),
            "n_hits": res["n_hits"],
            "top_terms": "; ".join(f"{t} ({n})" for t, n in res["terms"].most_common(8)),
        }
        for c in CATEGORIES:
            row[c] = res["weighted"][c]
            row[f"raw_{c}"] = res["raw"][c]
        rows.append(row)
    return pd.DataFrame(rows)


ANCHORS = {"t0": "t0_date", "negotiation_start": "negotiation_start_date"}


def assign_to_mechanisms(doc_counts: pd.DataFrame, participants: pd.DataFrame,
                         mechanisms: pd.DataFrame, window_months: int | None = 36,
                         anchor: str = "t0") -> pd.DataFrame:
    """Decide, for every (document, candidate mechanism), whether it is eligible.

    A document tagged with ``mechanism_id`` is a candidate only for those
    mechanisms; an untagged document (e.g. a national AI strategy) is a
    candidate for every mechanism its actor participates in. Eligibility
    requires: actor is a participant, document date < anchor date, and
    (optionally) date within ``window_months`` before the anchor.

    ``anchor`` sets the reference date:
    - ``"t0"`` (main specification): founding date, column ``t0_date``;
    - ``"negotiation_start"`` (robustness): column ``negotiation_start_date``,
      which keeps only texts written before the negotiation could shape them.
    If the requested column is absent but the other one exists, the other is
    used and a warning is issued.
    """
    import warnings

    if anchor not in ANCHORS:
        raise ValueError(f"anchor must be one of {sorted(ANCHORS)}")
    col = ANCHORS[anchor]
    if col not in mechanisms:
        other = next(k for k in ANCHORS if k != anchor)
        if ANCHORS[other] not in mechanisms:
            raise KeyError(f"mechanisms table needs a {col} column")
        warnings.warn(f"{col} missing; using {ANCHORS[other]} as anchor", stacklevel=2)
        anchor, col = other, ANCHORS[other]
    starts = dict(zip(mechanisms["mechanism_id"], pd.to_datetime(mechanisms[col], errors="coerce")))
    members = participants.groupby("mechanism_id")["actor"].apply(set).to_dict()
    rows = []
    for _, d in doc_counts.iterrows():
        tagged = _as_list(d["mechanism_id"])
        candidates = tagged or [m for m, actors in members.items() if d["actor"] in actors]
        for mech in candidates:
            start = starts.get(mech)
            reason = "eligible"
            if mech not in members or d["actor"] not in members[mech]:
                reason = "actor_not_participant"
            elif start is None or pd.isna(start):
                reason = f"no_{anchor}"
            elif pd.isna(d["date"]):
                reason = "no_document_date"
            elif d["date"] >= start:
                reason = f"after_{anchor}"
            elif window_months is not None and d["date"] < start - pd.DateOffset(months=window_months):
                reason = "outside_window"
            rows.append({**d.to_dict(), "mechanism_id": mech, "anchor": anchor,
                         "anchor_date": start, "eligible": reason == "eligible", "reason": reason})
    return pd.DataFrame(rows)


def actor_profiles(assignments: pd.DataFrame, min_hits: int = 10) -> pd.DataFrame:
    """Sum eligible documents per (mechanism, actor) and compute shares."""
    elig = assignments[assignments["eligible"]] if not assignments.empty else assignments
    if elig.empty:
        return pd.DataFrame(columns=["mechanism_id", "actor", "n_docs", "n_hits", "valid",
                                     *[f"share_{c}" for c in CATEGORIES]])
    agg = elig.groupby(["mechanism_id", "actor"]).agg(
        n_docs=("doc_id", "nunique"),
        doc_ids=("doc_id", lambda s: ";".join(sorted(s))),
        n_hits=("n_hits", "sum"),
        **{c: (c, "sum") for c in CATEGORIES},
    ).reset_index()
    agg["valid"] = agg["n_hits"] >= min_hits
    totals = agg[list(CATEGORIES)].sum(axis=1).replace(0, np.nan)
    for c in CATEGORIES:
        agg[f"share_{c}"] = (agg[c] / totals).round(4)
    return agg


def mechanism_scores(profiles: pd.DataFrame, participants: pd.DataFrame,
                     coverage_threshold: float = 0.5) -> pd.DataFrame:
    rows = []
    for mech, group in participants.groupby("mechanism_id"):
        actors = set(group["actor"])
        prof = profiles[(profiles["mechanism_id"] == mech) & profiles["valid"]] if not profiles.empty else profiles
        prof = prof[prof["actor"].isin(actors)] if not prof.empty else prof
        observed = [row[[f"share_{c}" for c in CATEGORIES]].to_numpy(dtype=float) for _, row in prof.iterrows()]
        n_part, n_valid = len(actors), len(observed)
        mean = np.mean(observed, axis=0) if observed else np.full(len(CATEGORIES), np.nan)
        row = {
            "mechanism_id": mech,
            "n_participants": n_part,
            "n_valid": n_valid,
            "coverage": round(n_valid / n_part, 3) if n_part else np.nan,
            "missing_actors": ";".join(sorted(actors - set(prof["actor"]))) if n_part else "",
            "smci": smci_pairwise(observed),
            "dominance_hhi": dominance_hhi(observed),
            **{f"mean_share_{c}": m for c, m in zip(CATEGORIES, mean)},
            **impute_scenarios(observed, n_part - n_valid),
        }
        row["meets_coverage"] = bool(row["coverage"] >= coverage_threshold) if n_part else False
        rows.append(row)
    return pd.DataFrame(rows).round(4)


def run_smci(docs: Iterable[Document], participants: pd.DataFrame, mechanisms: pd.DataFrame, *,
             dictionary: SovereigntyDictionary | None = None, ai_filter: bool = True,
             window: int = 1, window_months: int | None = 36, anchor: str = "t0", min_hits: int = 10,
             coverage_threshold: float = 0.5, roles: list[str] | None = None) -> dict[str, pd.DataFrame]:
    """Full SMCI pipeline. Returns all intermediate tables for auditing."""
    dictionary = dictionary or SovereigntyDictionary()
    if roles and "role" in participants:
        participants = participants[participants["role"].isin(roles)]
    doc_counts = count_documents(docs, dictionary, ai_filter=ai_filter, window=window)
    assignments = assign_to_mechanisms(doc_counts, participants, mechanisms, window_months, anchor)
    profiles = actor_profiles(assignments, min_hits=min_hits)
    scores = mechanism_scores(profiles, participants, coverage_threshold)
    scores.insert(1, "dictionary_version", dictionary.version)
    return {"doc_counts": doc_counts, "assignments": assignments,
            "actor_profiles": profiles, "mechanism_scores": scores}
