"""Manual OPD coding workflow (rule legalization index).

Workflow
--------
1. ``make_coding_sheet``  export operative clauses with automatic hints
2. coders fill ``obligation``, ``precision``, ``delegation`` (1-3) in a copy
3. ``load_coded_sheets`` + ``reliability``  Krippendorff's alpha per dimension
4. ``disagreements``  list clauses to adjudicate
5. ``consensus``      merge agreed values with adjudicated decisions
6. ``legalization_index``  aggregate to document / mechanism level

See ``docs/codebook_opd.md`` for the coding rules.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

DIMENSIONS = ("obligation", "precision", "delegation")
VALID_SCORES = {1, 2, 3}
SHEET_META = ["clause_id", "doc_id", "mechanism_id", "stage", "version_order",
              "article", "para", "clause_type"]
AUTO_HINTS = ["modal_primary", "modal_terms", "hedge_count", "hedge_terms"]


# --------------------------------------------------------------------------
# Sheet IO
# --------------------------------------------------------------------------
def make_coding_sheet(clauses: pd.DataFrame, include_preamble: bool = False) -> pd.DataFrame:
    df = clauses if include_preamble or "clause_type" not in clauses else clauses[clauses["clause_type"] == "operative"]
    cols = [c for c in SHEET_META if c in df] + ["text"] + [c for c in AUTO_HINTS if c in df]
    sheet = df[cols].copy()
    sheet = sheet.rename(columns={c: f"auto_{c}" for c in AUTO_HINTS})
    for dim in DIMENSIONS:
        sheet[dim] = pd.NA
    sheet["coder"] = ""
    sheet["notes"] = ""
    return sheet.reset_index(drop=True)


def save_sheet(df: pd.DataFrame, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".xlsx":
        df.to_excel(path, index=False)
    else:
        df.to_csv(path, index=False, encoding="utf-8-sig")  # BOM so Excel shows Chinese correctly
    return path


def read_sheet(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return pd.read_excel(path)
    return pd.read_csv(path, encoding="utf-8-sig")


def load_coded_sheets(paths: Iterable[str | Path]) -> pd.DataFrame:
    """Stack coded sheets into long format (one row per clause x coder)."""
    frames = []
    for p in paths:
        df = read_sheet(p)
        if "coder" not in df or df["coder"].isna().all() or (df["coder"].astype(str).str.strip() == "").all():
            df["coder"] = Path(p).stem
        df["coder"] = df["coder"].fillna(Path(p).stem).astype(str)
        frames.append(df)
    long = pd.concat(frames, ignore_index=True)
    validate_scores(long)
    for dim in DIMENSIONS:
        long[dim] = pd.to_numeric(long[dim], errors="coerce")
    return long


def validate_scores(df: pd.DataFrame) -> None:
    for dim in DIMENSIONS:
        if dim not in df:
            raise ValueError(f"Missing column '{dim}' in coded sheet")
        vals = pd.to_numeric(df[dim], errors="coerce").dropna()
        bad = sorted(set(vals.unique()) - VALID_SCORES)
        if bad:
            raise ValueError(f"Invalid {dim} scores {bad}; allowed values are 1, 2, 3")
    dup = df.duplicated(["clause_id", "coder"])
    if dup.any():
        raise ValueError(f"Duplicate clause_id x coder rows: {df.loc[dup, 'clause_id'].tolist()[:5]}")


# --------------------------------------------------------------------------
# Krippendorff's alpha
# --------------------------------------------------------------------------
def krippendorff_alpha(data: pd.DataFrame | Sequence[Sequence[float]], level: str = "ordinal") -> float:
    """Krippendorff's alpha for a units x coders matrix (NaN = missing).

    ``level`` is one of 'nominal', 'ordinal', 'interval'.
    """
    matrix = pd.DataFrame(data).to_numpy(dtype=float)
    units = [row[~np.isnan(row)] for row in matrix]
    units = [u for u in units if len(u) >= 2]
    if not units:
        return float("nan")
    values = np.unique(np.concatenate(units))
    if len(values) < 2:
        return 1.0
    index = {v: i for i, v in enumerate(values)}
    k = len(values)

    o = np.zeros((k, k))
    for u in units:
        m = len(u)
        for a in range(m):
            for b in range(m):
                if a != b:
                    o[index[u[a]], index[u[b]]] += 1.0 / (m - 1)
    n_c = o.sum(axis=1)
    n = n_c.sum()

    delta = np.zeros((k, k))
    for i in range(k):
        for j in range(k):
            if level == "nominal":
                delta[i, j] = 0.0 if i == j else 1.0
            elif level == "interval":
                delta[i, j] = (values[i] - values[j]) ** 2
            elif level == "ordinal":
                lo, hi = min(i, j), max(i, j)
                delta[i, j] = (n_c[lo:hi + 1].sum() - (n_c[i] + n_c[j]) / 2.0) ** 2
            else:
                raise ValueError("level must be 'nominal', 'ordinal' or 'interval'")

    d_o = (o * delta).sum() / n
    d_e = (np.outer(n_c, n_c) * delta).sum() / (n * (n - 1))
    return float("nan") if d_e == 0 else float(1.0 - d_o / d_e)


def reliability(long: pd.DataFrame, level: str = "ordinal") -> pd.DataFrame:
    rows = []
    for dim in DIMENSIONS:
        wide = long.pivot(index="clause_id", columns="coder", values=dim)
        pairable = wide.notna().sum(axis=1) >= 2
        agree = wide[pairable].nunique(axis=1).eq(1).mean() if pairable.any() else np.nan
        rows.append({
            "dimension": dim,
            "alpha": krippendorff_alpha(wide, level=level),
            "level": level,
            "n_units_pairable": int(pairable.sum()),
            "n_coders": wide.shape[1],
            "pct_exact_agreement": agree,
        })
    out = pd.DataFrame(rows)
    out["alpha"] = out["alpha"].round(3)
    out["pct_exact_agreement"] = out["pct_exact_agreement"].round(3)
    return out


# --------------------------------------------------------------------------
# Adjudication and aggregation
# --------------------------------------------------------------------------
def disagreements(long: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cid, g in long.groupby("clause_id"):
        diff = [d for d in DIMENSIONS if g[d].dropna().nunique() > 1]
        if diff:
            rec = {"clause_id": cid, "dimensions": ";".join(diff),
                   "text": g["text"].iloc[0] if "text" in g else ""}
            for d in DIMENSIONS:
                rec[d] = " | ".join(f"{c}={v:g}" for c, v in zip(g["coder"], g[d]) if pd.notna(v))
            rows.append(rec)
    return pd.DataFrame(rows, columns=["clause_id", "dimensions", *DIMENSIONS, "text"])


def consensus(long: pd.DataFrame, adjudicated: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per clause: agreed values, overridden by adjudicated decisions.

    ``adjudicated`` needs ``clause_id`` and any of the dimension columns;
    non-empty cells replace the coder values.
    """
    meta_cols = [c for c in long.columns if c not in (*DIMENSIONS, "coder", "notes")]
    base = long.groupby("clause_id")[meta_cols].first().drop(columns="clause_id", errors="ignore")
    for d in DIMENSIONS:
        agreed = long.groupby("clause_id")[d].agg(lambda s: s.dropna().iloc[0] if s.dropna().nunique() == 1 else np.nan)
        base[d] = agreed
    if adjudicated is not None and not adjudicated.empty:
        adj = adjudicated.set_index("clause_id")
        for d in DIMENSIONS:
            if d in adj:
                vals = pd.to_numeric(adj[d], errors="coerce").dropna()
                base.loc[base.index.intersection(vals.index), d] = vals
    base["needs_adjudication"] = base[list(DIMENSIONS)].isna().any(axis=1)
    return base.reset_index()


def legalization_index(final: pd.DataFrame, by: Sequence[str] = ("mechanism_id", "doc_id", "stage", "version_order")) -> pd.DataFrame:
    """Mean O, P, D per group; index = mean of the three (1-3) and a 0-1 rescale."""
    keys = [k for k in by if k in final.columns]
    g = final.groupby(keys, dropna=False)
    out = g[list(DIMENSIONS)].mean()
    out["n_clauses"] = g.size()
    out["n_incomplete"] = g["needs_adjudication"].sum() if "needs_adjudication" in final else 0
    out["legalization_index"] = out[list(DIMENSIONS)].mean(axis=1)
    out["legalization_index_01"] = (out["legalization_index"] - 1) / 2
    return out.reset_index().round(3)


def latest_version(index_by_doc: pd.DataFrame) -> pd.DataFrame:
    """Keep the latest version of each mechanism (for mechanism-level analysis)."""
    df = index_by_doc.copy()
    if "version_order" in df:
        df["_v"] = pd.to_numeric(df["version_order"], errors="coerce").fillna(0)
        df = df.sort_values("_v").groupby("mechanism_id", dropna=False).tail(1).drop(columns="_v")
    return df.reset_index(drop=True)


def auto_validity(final: pd.DataFrame) -> pd.DataFrame:
    """Spearman correlations between manual OPD scores and automatic proxies."""
    proxies = [c for c in ("auto_modal_primary", "auto_hedge_count") if c in final]
    rows = []
    for dim in DIMENSIONS:
        for p in proxies:
            sub = final[[dim, p]].apply(pd.to_numeric, errors="coerce").dropna()
            usable = len(sub) > 2 and sub[dim].nunique() > 1 and sub[p].nunique() > 1
            rho = sub[dim].corr(sub[p], method="spearman") if usable else np.nan
            rows.append({"dimension": dim, "proxy": p, "spearman_rho": round(float(rho), 3)
                         if pd.notna(rho) else np.nan, "n": len(sub)})
    return pd.DataFrame(rows)
