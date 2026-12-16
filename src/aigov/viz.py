"""Static figures (PNG) for reports, slides and the thesis proposal.

Colour roles follow a validated categorical palette and a single-hue blue
ordinal ramp for deontic strength (none -> binding). Text stays in neutral
ink; identity is carried by legends or direct labels, never colour alone.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .describe import MODAL_LABELS, SHARE_COLS  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
GRID = "#e4e3df"
CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
ORDINAL_BLUE = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]       # steps 250, 400, 550, 700
SEQUENTIAL_BLUE = ["#fcfcfb", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]


def _style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
        "axes.titlesize": 12, "axes.titleweight": "normal", "axes.titlelocation": "left",
        "axes.labelsize": 9, "xtick.color": INK_2, "ytick.color": INK_2,
        "xtick.labelsize": 8.5, "ytick.labelsize": 8.5, "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
        "legend.frameon": False, "axes.axisbelow": True, "legend.fontsize": 8.5, "font.size": 9,
    })


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return path


def _by_mechanism(df: pd.DataFrame) -> pd.DataFrame:
    """Group rows by mechanism, then version order / date, so drafts sit together."""
    d = df.copy()
    d["_v"] = pd.to_numeric(d.get("version_order"), errors="coerce") if "version_order" in d else 0
    d["_d"] = pd.to_datetime(d.get("date"), errors="coerce") if "date" in d else pd.NaT
    first = d.groupby("mechanism_id", dropna=False)["_d"].transform("min")
    return d.assign(_m=first).sort_values(["_m", "mechanism_id", "_v", "_d"]).drop(columns=["_v", "_d", "_m"])


def _label(row: pd.Series) -> str:
    stage = row.get("stage")
    lab = str(row["doc_id"])
    if isinstance(stage, str) and stage and stage.lower() not in lab.lower():
        lab = f"{lab} ({stage})"
    return lab if len(lab) <= 40 else lab[:39] + "…"


def color_map(keys) -> dict:
    """Fixed hue per entity in order of first appearance; ninth and later fold to gray."""
    keys = list(dict.fromkeys(keys))
    return {k: (CATEGORICAL[i] if i < len(CATEGORICAL) else "#9a9893") for i, k in enumerate(keys)}


# ---------------------------------------------------------------------------
def corpus_timeline(overview: pd.DataFrame, path: Path) -> Path | None:
    df = overview.dropna(subset=["date"]).copy()
    if df.empty:
        return None
    _style()
    df["date"] = pd.to_datetime(df["date"])
    mechs = sorted(df["mechanism_id"].fillna("unassigned").unique(),
                   key=lambda m: df.loc[df["mechanism_id"].fillna("unassigned") == m, "date"].min())
    y = {m: i for i, m in enumerate(mechs)}
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(mechs) + 1.4))
    sizes = 18 + 70 * (df["n_tokens"] / df["n_tokens"].max())
    ax.scatter(df["date"], df["mechanism_id"].fillna("unassigned").map(y), s=sizes,
               color=CATEGORICAL[0], edgecolor=SURFACE, linewidth=1.5, zorder=3)
    ax.set_yticks(range(len(mechs)), mechs)
    ax.set_ylim(len(mechs) - 0.4, -0.6)
    ax.grid(axis="y", visible=False)
    pad = pd.Timedelta(days=60)
    ax.set_xlim(df["date"].min() - pad, df["date"].max() + pad)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_title("Documents in the corpus by mechanism and date")
    ax.set_xlabel("Marker size = document length (tokens)", fontsize=8, labelpad=8)
    return _save(fig, path)


def obligation_profile_chart(profile: pd.DataFrame, path: Path, title: str | None = None) -> Path | None:
    if profile.empty:
        return None
    _style()
    df = _by_mechanism(profile).reset_index(drop=True)
    df["label"] = df.apply(_label, axis=1)
    fig, ax = plt.subplots(figsize=(8, 0.36 * len(df) + 1.6))
    left = np.zeros(len(df))
    for level, col in SHARE_COLS.items():
        vals = df[col].to_numpy()
        ax.barh(df["label"], vals, left=left, color=ORDINAL_BLUE[level], edgecolor=SURFACE,
                linewidth=1.5, height=0.7, label=MODAL_LABELS[level])
        left += vals
    for i, (b, n) in enumerate(zip(df["share_binding"], df["n_operative"])):
        ax.text(1.01, i, f"{b:.0%} binding  ·  n={n}", va="center", fontsize=8, color=INK_2,
                transform=ax.get_yaxis_transform())
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_title(title or "Deontic strength of operative clauses, by document")
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.08 if len(df) > 6 else -0.16),
              handlelength=1, columnspacing=1.2)
    return _save(fig, path)


def hedging_chart(profile: pd.DataFrame, path: Path) -> Path | None:
    if profile.empty:
        return None
    _style()
    df = profile.sort_values("hedges_per_100_tokens").copy()
    df["label"] = df.apply(_label, axis=1)
    fig, ax = plt.subplots(figsize=(8, 0.34 * len(df) + 1.3))
    ax.barh(df["label"], df["hedges_per_100_tokens"], color=CATEGORICAL[1], height=0.62,
            edgecolor=SURFACE, linewidth=1.5)
    for i, v in enumerate(df["hedges_per_100_tokens"]):
        ax.text(v, i, f"  {v:.2f}", va="center", fontsize=8, color=INK_2)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Hedges per 100 tokens (operative clauses)")
    ax.set_title("Hedging density, by document")
    return _save(fig, path)


def draft_trajectory_chart(summary: pd.DataFrame, versions: pd.DataFrame, mechanism: str,
                           path: Path) -> Path | None:
    """Two panels over successive versions: share of binding clauses; hedges per clause."""
    if versions.empty:
        return None
    _style()
    v = versions.copy()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.3), sharex=True)
    x = range(len(v))
    labels = [str(s) for s in v["stage"].fillna(v["doc_id"])]
    a1.plot(x, v["share_binding"], color=CATEGORICAL[0], linewidth=2, marker="o", markersize=7,
            markeredgecolor=SURFACE, markeredgewidth=1.5)
    for i, val in enumerate(v["share_binding"]):
        a1.annotate(f"{val:.0%}", (i, val), textcoords="offset points", xytext=(0, 8),
                    ha="center", fontsize=8, color=INK_2)
    a1.set_ylim(0, max(1.0, v["share_binding"].max() * 1.15))
    a1.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    a1.set_title("Share of binding operative clauses", fontsize=10)
    hpc = v["hedges_total"] / v["n_operative"].clip(lower=1)
    a2.plot(x, hpc, color=CATEGORICAL[1], linewidth=2, marker="o", markersize=7,
            markeredgecolor=SURFACE, markeredgewidth=1.5)
    for i, val in enumerate(hpc):
        a2.annotate(f"{val:.2f}", (i, val), textcoords="offset points", xytext=(0, 8),
                    ha="center", fontsize=8, color=INK_2)
    a2.set_ylim(0, max(0.5, hpc.max() * 1.3))
    a2.set_title("Hedges per operative clause", fontsize=10)
    for ax in (a1, a2):
        ax.set_xticks(list(x), labels, rotation=20, ha="right")
        ax.grid(axis="x", visible=False)
    fig.suptitle(f"{mechanism}: drafting trajectory", x=0.06, ha="left", fontsize=12, color=INK)
    fig.tight_layout()
    return _save(fig, path)


def clause_changes_chart(summary: pd.DataFrame, mechanism: str, path: Path) -> Path | None:
    """Counts of softened / hardened / deleted / added operative clauses per version transition."""
    if summary.empty:
        return None
    _style()
    cats = ["softened", "hardened", "deleted", "added"]
    trans = [f"{a} → {b}" for a, b in zip(summary["from_stage"].fillna(summary["from_doc"]),
                                          summary["to_stage"].fillna(summary["to_doc"]))]
    colors = color_map(trans)
    n = len(trans)
    width = 0.8 / n
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    x = np.arange(len(cats))
    for k, (t, (_, row)) in enumerate(zip(trans, summary.iterrows())):
        vals = [int(row[c]) for c in cats]
        pos = x - 0.4 + width * (k + 0.5)
        ax.bar(pos, vals, width=width * 0.9, color=colors[t], label=t, edgecolor=SURFACE, linewidth=1)
        for xp, v in zip(pos, vals):
            ax.text(xp, v, f"{v}", ha="center", va="bottom", fontsize=8, color=INK_2)
    ax.set_xticks(x, cats)
    ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
    ax.set_ylim(0, max(1, summary[cats].to_numpy().max()) * 1.18)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Operative clauses")
    ax.set_title(f"{mechanism}: clause changes between versions")
    if n > 1:
        ax.legend(loc="upper right", fontsize=8)
    else:
        ax.text(1, 1.02, trans[0], transform=ax.transAxes, ha="right", fontsize=8.5, color=INK_2)
    return _save(fig, path)


def key_terms_heatmap(freq: pd.DataFrame, groups: list[str], path: Path) -> Path | None:
    if freq.empty:
        return None
    _style()
    df = _by_mechanism(freq).reset_index(drop=True)
    df["label"] = df.apply(_label, axis=1)
    mat = df[groups].to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(1.05 * len(groups) + 3.5, 0.34 * len(df) + 1.8))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("seqblue", SEQUENTIAL_BLUE)
    im = ax.imshow(mat, aspect="auto", cmap=cmap, vmin=0)
    ax.set_xticks(range(len(groups)), [g.replace("_", " ") for g in groups], rotation=30, ha="right")
    ax.set_yticks(range(len(df)), df["label"])
    ax.grid(False)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    vmax = mat.max() if mat.size else 1
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat[i, j]:.1f}", ha="center", va="center", fontsize=7,
                    color="#ffffff" if mat[i, j] > 0.55 * vmax else INK)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.outline.set_visible(False)
    cb.set_label("per 1,000 tokens", color=INK_2)
    ax.set_title("Thematic vocabulary, by document")
    return _save(fig, path)


# ---------------------------------------------------------------------------
# Analytical figures
# ---------------------------------------------------------------------------
def rates_chart(rates: pd.DataFrame, path: Path, label_col: str = "modal_level",
                title: str = "Share of clauses weakened in the next draft") -> Path:
    """Proportions with 95% Wilson intervals, one bar per category."""
    _style()
    df = rates.reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7, 3.2))
    x = np.arange(len(df))
    ax.bar(x, df["rate"], color=ORDINAL_BLUE[: len(df)] if len(df) <= 4 else CATEGORICAL[0],
           width=0.6, edgecolor=SURFACE, linewidth=1.5)
    ax.errorbar(x, df["rate"], yerr=[df["rate"] - df["ci_low"], df["ci_high"] - df["rate"]],
                fmt="none", ecolor=INK_2, elinewidth=1, capsize=4)
    for xi, (r, n) in enumerate(zip(df["rate"], df["n"])):
        ax.text(xi, df["ci_high"].iloc[xi] + 0.015, f"{r:.0%}\nn={n}", ha="center", va="bottom",
                fontsize=8, color=INK_2)
    ax.set_xticks(x, df[label_col].astype(str))
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_ylim(0, min(1, df["ci_high"].max() + 0.15))
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("Deontic strength in the earlier draft")
    ax.set_title(title)
    return _save(fig, path)


def forest_chart(table: pd.DataFrame, path: Path, terms_like: str = "strength|hedged|log_tokens",
                 title: str = "Odds of being weakened (logit, clustered 95% CI)") -> Path:
    """Odds ratios with confidence intervals on a log axis; reference line at 1."""
    _style()
    df = table[table["term"].str.contains(terms_like)].iloc[::-1].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7, 0.45 * len(df) + 1.2))
    y = np.arange(len(df))
    ax.axvline(1, color=INK_2, linewidth=1, linestyle="--")
    ax.hlines(y, df["or_low"], df["or_high"], color=CATEGORICAL[0], linewidth=2)
    ax.scatter(df["odds_ratio"], y, s=48, color=CATEGORICAL[0], edgecolor=SURFACE, linewidth=1.5, zorder=3)
    for yi, (o, p) in enumerate(zip(df["odds_ratio"], df["p_value"])):
        ax.text(df["or_high"].iloc[yi] * 1.08, yi, f"OR {o:.2f}  p={p:.3f}", va="center", fontsize=8, color=INK_2)
    ax.set_xscale("log")
    ticks = [t for t in (0.1, 0.25, 0.5, 1, 2, 4, 8, 16) if df["or_low"].min() * 0.8 <= t <= df["or_high"].max() * 1.25]
    ax.xaxis.set_major_locator(matplotlib.ticker.FixedLocator(ticks))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_yticks(y, df["term"])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Odds ratio (log scale)")
    ax.set_title(title)
    return _save(fig, path)


def log_odds_chart(lo: pd.DataFrame, path: Path, label_a: str, label_b: str, top: int = 12,
                   title: str = "Distinctive vocabulary (weighted log-odds, z-scores)") -> Path:
    """Diverging bars: the most distinctive terms of each group."""
    _style()
    a = lo.head(top)
    b = lo.tail(top).iloc[::-1]
    df = pd.concat([b.iloc[::-1], a.iloc[::-1]]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7.5, 0.28 * len(df) + 1.4))
    colors = [CATEGORICAL[0] if z > 0 else CATEGORICAL[1] for z in df["z"]]
    ax.barh(df["term"], df["z"], color=colors, height=0.7, edgecolor=SURFACE, linewidth=1)
    ax.axvline(0, color=INK_2, linewidth=0.8)
    for lim in (1.96, -1.96):
        ax.axvline(lim, color=GRID, linewidth=1, linestyle=":")
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(f"z-score   ← more typical of {label_b}   |   more typical of {label_a} →")
    ax.set_title(title)
    return _save(fig, path)


def reuse_heatmap(matrix: pd.DataFrame, order: list[str], path: Path,
                  title: str = "Text reuse: share of the target's 6-grams found in the source") -> Path:
    _style()
    m = matrix.pivot_table(index="source", columns="target", values="containment").reindex(index=order, columns=order)
    vals = m.to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(0.42 * len(order) + 3, 0.38 * len(order) + 2))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("seqblue", SEQUENTIAL_BLUE)
    im = ax.imshow(np.nan_to_num(vals, nan=0.0), cmap=cmap, vmin=0, vmax=max(0.05, np.nanmax(vals)))
    short = [o if len(o) <= 22 else o[:21] + "…" for o in order]
    ax.set_xticks(range(len(order)), short, rotation=60, ha="right", fontsize=7)
    ax.set_yticks(range(len(order)), short, fontsize=7)
    ax.set_xlabel("Target (borrowing document)")
    ax.set_ylabel("Source")
    ax.grid(False)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.outline.set_visible(False)
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title(title)
    return _save(fig, path)


def reuse_network_chart(graph, mechanisms: dict[str, str], path: Path,
                        title: str = "Cross-mechanism text reuse (edge = source earlier, ≥3% of target)") -> Path:
    import networkx as nx

    _style()
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.axis("off")
    g = graph.subgraph([n for n in graph.nodes if graph.degree(n) > 0]).copy()
    if g.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "No cross-mechanism reuse above threshold", ha="center", color=INK_2)
        return _save(fig, path)
    pos = nx.spring_layout(g, seed=7, k=1.6)
    mechs = list(dict.fromkeys(mechanisms.get(n, "other") for n in g.nodes))
    cmap = color_map(mechs)
    weights = [g[u][v]["weight"] for u, v in g.edges]
    nx.draw_networkx_edges(g, pos, ax=ax, width=[1 + 30 * w for w in weights], edge_color="#9a9893",
                           arrows=True, arrowsize=14, connectionstyle="arc3,rad=0.08", alpha=0.8)
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=420, edgecolors=SURFACE, linewidths=1.5,
                           node_color=[cmap[mechanisms.get(n, "other")] for n in g.nodes])
    for n, (x, y) in pos.items():
        ax.text(x, y - 0.11, n, ha="center", va="top", fontsize=7.5, color=INK)
    handles = [matplotlib.lines.Line2D([], [], marker="o", linestyle="", color=cmap[m], markersize=8, label=m)
               for m in mechs]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1, 1), fontsize=8)
    ax.set_title(title)
    return _save(fig, path)


def distinctive_terms_chart(dt: pd.DataFrame, path: Path, top: int = 8, ncols: int = 3,
                            title: str = "Most distinctive terms of each group (one vs rest, z-scores)") -> Path | None:
    """Small multiples: one panel per group, bars = z of its most distinctive terms."""
    if dt.empty:
        return None
    _style()
    groups = list(dict.fromkeys(dt["group"]))
    cmap = color_map(groups)
    ncols = min(ncols, len(groups))
    nrows = int(np.ceil(len(groups) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.6 * ncols, 0.26 * top * nrows + 1.2 * nrows),
                             squeeze=False)
    for ax, g in zip(axes.flat, groups):
        d = dt[dt["group"] == g].head(top).iloc[::-1]
        ax.barh(d["term"], d["z"], color=cmap[g], height=0.7, edgecolor=SURFACE, linewidth=1)
        ax.axvline(1.96, color=GRID, linewidth=1, linestyle=":")
        ax.grid(axis="y", visible=False)
        ax.set_title(str(g), fontsize=10)
        ax.tick_params(axis="y", labelsize=8)
    for ax in list(axes.flat)[len(groups):]:
        ax.set_visible(False)
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout()
    return _save(fig, path)
