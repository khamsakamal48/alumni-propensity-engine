"""Meeting-ready charts. One idea per chart, plain titles, no jargon on the axes."""
from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .modeling import gains

INK, MUTED, ACCENT, UP, DOWN = "#1f2933", "#9aa5b1", "#2f6fdb", "#2f9e66", "#d64545"
SERIES = ["#2f6fdb", "#e07b00", "#2f9e66", "#8e44ad"]


def _style(ax, title, xlabel="", ylabel=""):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10)
    ax.set_xlabel(xlabel, color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED)


def gains_chart(curves: dict[str, tuple], title="Share of real first-time donors found down the list"):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot([0, 1], [0, 1], ls="--", color=MUTED, label="random picking")
    for (name, (y, p)), col in zip(curves.items(), SERIES):
        g = gains(y, p)
        ax.plot([0, *g.share_called], [0, *g.share_of_donors_found], color=col, lw=2, label=name)
    ax.axvline(0.10, color=MUTED, lw=0.8)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.legend(frameon=False)
    _style(ax, title, "share of alumni called (ranked by score)", "share of donors found")
    return fig


def bar(series: pd.Series, title: str, pct: bool = False, xlabel: str = "", horizontal: bool = True):
    fig, ax = plt.subplots(figsize=(7, max(2.5, 0.32 * len(series) + 1)) if horizontal else (8, 4))
    if horizontal:
        ax.barh(series.index.astype(str), series.values, color=ACCENT)
        ax.invert_yaxis()
        if pct:
            ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    else:
        ax.bar(series.index.astype(str), series.values, color=ACCENT)
        ax.tick_params(axis="x", rotation=90)
        if pct:
            ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    _style(ax, title, xlabel)
    return fig


def rate_by(feats: pd.DataFrame, gave: pd.Series, col: str, title: str | None = None, min_n: int = 100):
    t = pd.DataFrame({"k": feats[col], "y": gave}).groupby("k")["y"].agg(["mean", "size"])
    t = t[t["size"] >= min_n].sort_values("mean", ascending=False)["mean"]
    return bar(t, title or f"Giving rate by {col}", pct=True)


def importance_chart(imp: pd.DataFrame, n: int = 15):
    t = imp.head(n)
    fig, ax = plt.subplots(figsize=(7, 0.35 * len(t) + 1))
    ax.barh(t["plain_words"], t["mean_abs_impact"], color=ACCENT)
    ax.invert_yaxis()
    _style(ax, "What drives the score (average size of each fact's push)", "average push on the score (log-odds)")
    return fig


def waterfall(rows: pd.DataFrame, base: float, title: str):
    """'Why this alum': start at the average, each fact pushes up (green) or down (red)."""
    fig, ax = plt.subplots(figsize=(8, 0.45 * len(rows) + 1.5))
    x = base
    for i, r in enumerate(rows.itertuples()):
        ax.barh(i, r.push, left=x, color=UP if r.push > 0 else DOWN)
        x += r.push
    ax.set_yticks(range(len(rows)), rows["fact"])
    ax.invert_yaxis()
    ax.axvline(base, color=MUTED, ls="--", lw=0.8)
    p0, p1 = 1 / (1 + np.exp(-base)), 1 / (1 + np.exp(-x))
    _style(ax, f"{title}\naverage alum {p0:.1%}  ->  this alum {p1:.1%}", "score (log-odds)")
    return fig


def quadrant(scores: pd.DataFrame, title="Who goes to whom", col: str = "p_give"):
    tiers = ["A", "B", "C", "U"]
    t = scores.groupby(["capacity_tier", pd.qcut(scores[col].rank(method="first"), 10,
                                                 labels=range(10, 0, -1))], observed=False).size().unstack(0)
    t = t.reindex(columns=tiers).fillna(0).astype(int)
    t = t.loc[sorted(t.index)]
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.imshow(t.values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(tiers)), [f"tier {c}" for c in tiers])
    ax.set_yticks(range(len(t.index)), [f"decile {d}" for d in t.index])
    for i in range(t.shape[0]):
        for j in range(t.shape[1]):
            ax.text(j, i, f"{t.values[i, j]:,}", ha="center", va="center", fontsize=8, color=INK)
    _style(ax, title + "\n(rows: will they give, decile 1 = most likely; columns: capacity)")
    return fig, t
