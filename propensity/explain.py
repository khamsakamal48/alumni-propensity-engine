"""Section 8: turn every score into its top reasons, in plain words.

Contributions are SHAP values on the log-odds scale: each alum starts at the average and each
fact pushes the score up or down; the pushes add up exactly to the alum's score.
- Trees: exact TreeSHAP from LightGBM (`pred_contrib=True`).
- Logistic regression: coefficient x (value - average value), which is the exact SHAP value for
  a linear model with independent features. One-hot columns are summed back to their feature.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import BY_NAME
from .modeling import Fitted, split_kinds


def contributions(f: Fitted, X: pd.DataFrame, background: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per-alum, per-feature contribution to the log-odds score. Columns = f.cols + ['_base']."""
    M = f.matrix(X)
    if f.kind == "trees":
        c = f.model.booster_.predict(M, pred_contrib=True)
        return pd.DataFrame(c, index=X.index, columns=f.cols + ["_base"])
    pre, lr = f.model.named_steps["pre"], f.model.named_steps["lr"]
    Z = pre.transform(M)
    Zb = pre.transform(f.matrix(background if background is not None else X))
    mu = Zb.mean(axis=0)
    coef = lr.coef_[0]
    contrib = (Z - mu) * coef
    names = pre.get_feature_names_out()
    num, cat = split_kinds(f.cols)
    out = pd.DataFrame(index=X.index)
    for col in f.cols:
        if col in cat:
            mask = np.array([n.startswith(f"cat__{col}_") for n in names])
        else:
            mask = np.array([n in (f"num__{col}", f"num__missingindicator_{col}") for n in names])
        out[col] = contrib[:, mask].sum(axis=1)
    out["_base"] = lr.intercept_[0] + (mu * coef).sum()
    return out


def blend(weighted: list[tuple[float, pd.DataFrame]]) -> pd.DataFrame:
    """Combine contribution tables of several models: [(weight, contributions), ...].

    Contributions are additive in log-odds, so the weighted sum explains the blended score
    exactly. A feature used by only one model contributes only through that model.
    """
    cols = sorted(set().union(*[c.columns for _, c in weighted]) - {"_base"})
    out = None
    for w, c in weighted:
        part = c.reindex(columns=cols + ["_base"], fill_value=0.0) * w
        out = part if out is None else out + part
    return out


def importance(contrib: pd.DataFrame) -> pd.DataFrame:
    c = contrib.drop(columns="_base")
    t = pd.DataFrame({"mean_abs_impact": c.abs().mean(), "mean_impact": c.mean()})
    t["group"] = [BY_NAME[n].group for n in t.index]
    t["plain_words"] = [BY_NAME[n].words for n in t.index]
    return t.sort_values("mean_abs_impact", ascending=False)


def describe(name: str, v) -> str:
    """One fact about an alum in plain words."""
    f = BY_NAME[name]
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return f"{f.words}: not known"
    if name.endswith("_give_rate"):
        return f"{v:.0%} {f.words.replace('share of ', 'of ')}"
    if name == "yrs_since_grad":
        return f"{int(v)} years since graduation"
    if name == "la_log_salary":
        return f"estimated salary about USD {10 ** v:,.0f}"
    if name == "nc_click_rate":
        return f"clicked {v:.0%} of emails received"
    if name == "la_company_size":
        return f"employer has {int(v):,}+ staff"
    if f.kind == "bool":
        return f.words if bool(v) else f"not: {f.words}"
    if f.kind == "cat":
        return f"{f.words}: {v}"
    return f"{f.words}: {v:,.0f}" if float(v).is_integer() else f"{f.words}: {v:,.2f}"


def reasons(contrib: pd.DataFrame, X: pd.DataFrame, n: int = 5) -> pd.Series:
    """Top-n facts by size of their push, e.g. '▲ 26 years since graduation; ▼ not on the email list'."""
    c = contrib.drop(columns="_base")
    cols = c.columns.to_numpy()
    vals = c.to_numpy()
    order = np.argsort(-np.abs(vals), axis=1)[:, :n]
    out = []
    for i, idx in enumerate(order):
        row = X.iloc[i]
        parts = [("▲ " if vals[i, j] > 0 else "▼ ") + describe(cols[j], row[cols[j]]) for j in idx
                 if abs(vals[i, j]) > 1e-6]
        out.append("; ".join(parts))
    return pd.Series(out, index=X.index, name="reasons")


def waterfall_data(contrib: pd.DataFrame, X: pd.DataFrame, alum, n: int = 8) -> pd.DataFrame:
    """Rows for the 'Why this alum' chart: base, the n biggest pushes, then 'all other facts'."""
    c = contrib.loc[alum].drop("_base")
    top = c.reindex(c.abs().sort_values(ascending=False).index)[:n]
    rest = c.drop(top.index).sum()
    rows = [{"fact": describe(k, X.loc[alum, k]), "push": v} for k, v in top.items()]
    rows.append({"fact": "all other facts", "push": rest})
    return pd.DataFrame(rows), float(contrib.loc[alum, "_base"])
