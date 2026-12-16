"""Hybrid deontic-strength classifier: clause text + lexicon features (D25, D26).

Model: multinomial logistic regression on
- TF-IDF of word 1-2-grams of the clause text, and
- lexicon features computed by :class:`aigov.hedging.HedgeAnalyzer` (rule score, first
  marker, number of markers, hedge counts, whether the score was inherited from a chapeau).

The lexicon score is an input, so the model can learn where the rules are systematically
wrong (for example, deference-hedged "shall") while staying close to them elsewhere.
Training data: human-coded operative clauses from the pilot and training set B only.
Test set A is never used for fitting or tuning.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LEVELS = [0, 1, 2, 3]
RULE_FEATURES = ["modal_primary", "modal_first", "modal_max", "n_modals", "hedge_count", "from_chapeau",
                 "n_tokens_log"]


def rule_features(clauses: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=clauses.index)
    for col in ("modal_primary", "modal_first", "modal_max", "n_modals", "hedge_count"):
        f[col] = pd.to_numeric(clauses.get(col, 0), errors="coerce").fillna(0)
    f["from_chapeau"] = (clauses.get("modal_source", "") == "chapeau").astype(float)
    f["n_tokens_log"] = np.log1p(pd.to_numeric(clauses.get("n_tokens", 1), errors="coerce").fillna(1))
    for lv in LEVELS:                                  # one-hot of the rule score
        f[f"rule_is_{lv}"] = (f["modal_primary"] == lv).astype(float)
    return f


def make_model(C: float = 1.0, use_text: bool = True, use_rules: bool = True):
    from sklearn.compose import ColumnTransformer
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    parts = []
    if use_text:
        parts.append(("text", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                              lowercase=True), "text"))
    if use_rules:
        cols = RULE_FEATURES + [f"rule_is_{lv}" for lv in LEVELS]
        parts.append(("rules", StandardScaler(), cols))
    return Pipeline([("features", ColumnTransformer(parts)),
                     ("clf", LogisticRegression(C=C, max_iter=5000, class_weight="balanced"))])


def design(clauses: pd.DataFrame) -> pd.DataFrame:
    X = rule_features(clauses)
    X["text"] = clauses["text"].astype(str).values
    return X


def cross_validate(X: pd.DataFrame, y: np.ndarray, groups: np.ndarray, Cs=(0.1, 0.3, 1, 3, 10),
                   folds: int = 5, seed: int = 20261121, **kw) -> pd.DataFrame:
    """Grouped K-fold (groups = document) weighted kappa for each C."""
    from sklearn.model_selection import GroupKFold
    from .validation import weighted_kappa

    rows = []
    gkf = GroupKFold(n_splits=folds)
    for C in Cs:
        pred = np.zeros_like(y)
        for tr, te in gkf.split(X, y, groups):
            m = make_model(C, **kw).fit(X.iloc[tr], y[tr])
            pred[te] = m.predict(X.iloc[te])
        rows.append({"C": C, "accuracy": float((pred == y).mean()), "kappa_w": weighted_kappa(pred, y)})
    return pd.DataFrame(rows)


def top_terms(model, k: int = 12) -> pd.DataFrame:
    """Largest positive coefficients per class among the text features."""
    feats = model.named_steps["features"]
    names = feats.get_feature_names_out()
    coef = model.named_steps["clf"].coef_
    classes = model.named_steps["clf"].classes_
    rows = []
    for ci, cls in enumerate(classes):
        order = np.argsort(coef[ci])[::-1]
        terms = [names[j].replace("text__", "").replace("rules__", "[rule] ") for j in order[:k]]
        rows.append({"class": int(cls), "top_features": ", ".join(terms)})
    return pd.DataFrame(rows)


def paired_bootstrap(y, pred_a, pred_b, n: int = 2000, seed: int = 1) -> dict:
    """Kappa difference (b - a) on the same clauses, with a 95% percentile interval."""
    from .validation import weighted_kappa
    y, pa, pb = map(np.asarray, (y, pred_a, pred_b))
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        d.append(weighted_kappa(pb[i], y[i]) - weighted_kappa(pa[i], y[i]))
    lo, hi = np.nanpercentile(d, [2.5, 97.5])
    return {"diff": weighted_kappa(pb, y) - weighted_kappa(pa, y), "ci_low": float(lo), "ci_high": float(hi)}
