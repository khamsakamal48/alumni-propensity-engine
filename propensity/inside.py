"""Inside the model: what the signals explorer needs to draw the model and walk one alum through it.

The v2 score is, on the log-odds scale,

    z = wH * (0.5 * z_checklist + 0.5 * z_trees) + (1 - wH) * (z_today + offset)

where z_checklist is the logistic regression, z_trees the sum of the shallow trees' leaf values,
and z_today Model C. Every part adds up exactly, so the page can start a typical alum at the
population average and add the checklist, then each tree, then today's model, and land on the
alum's chance.

The fitted models are saved to analytics.model_objects (pickled, base64 text) by the v2 notebook.
They are derived from alumni data and stay in the analytics database like every other output.
"""
from __future__ import annotations

import base64
import pickle

import numpy as np
import pandas as pd

from . import modeling


def parts(f) -> tuple:
    """(checklist part, trees part) of a fitted history model; either may be None."""
    if getattr(f, "kind", None) == "blend":
        lg = next((p for p in f.parts if p.kind == "logit"), None)
        tr = next((p for p in f.parts if p.kind == "trees"), None)
        return lg, tr
    return (f, None) if f.kind == "logit" else (None, f)


def pack(obj) -> str:
    return base64.b64encode(pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)).decode("ascii")


def unpack(s: str):
    # Only ever called on blobs the v2 notebook wrote to our own analytics schema.
    return pickle.loads(base64.b64decode(s))


def leaf_stats(trees: modeling.Fitted, X: pd.DataFrame, y) -> list[list[list[int]]]:
    """Per tree, per leaf: [training rows that reached it, how many made a first gift]."""
    leaves = trees.model.booster_.predict(trees.matrix(X), pred_leaf=True)
    y = np.asarray(y).astype(int)
    out = []
    for t in range(leaves.shape[1]):
        L = int(leaves[:, t].max()) + 1
        n = np.bincount(leaves[:, t], minlength=L)
        g = np.bincount(leaves[:, t], weights=y, minlength=L)
        out.append([[int(a), int(b)] for a, b in zip(n, g)])
    return out


def tree_curve(trees: modeling.Fitted, X: pd.DataFrame, y, step: int = 25) -> list[list[float]]:
    """Top-10% capture on a held-out year as trees are added: [[n_trees, capture], ...]."""
    M = trees.matrix(X)
    b = trees.model.booster_
    T = b.num_trees()
    ks = sorted(set([1, 5, 10] + list(range(step, T + 1, step)) + [T]))
    return [[k, float(modeling.top_share_capture(y, b.predict(M, num_iteration=k, raw_score=True)))] for k in ks]


def model_objects_frame(by_window: dict, prod_c, p_c_now, weight_h: float, take, XS, YS,
                        curve: list | None = None, curve_window: str | None = None,
                        curve_test: str | None = None) -> pd.DataFrame:
    """One row per window (history model) plus one for today's model, ready for analytics."""
    rows = []
    for w, d in by_window.items():
        f = d["fit"]
        _, tr = parts(f)
        meta = {"offset": float(modeling.horizon_offset(d["pH"], p_c_now)), "weight_h": weight_h,
                "years": [int(y) for y in d["years"]]}
        if tr is not None:
            Xw, yw = take(XS, YS, d["years"])
            meta["leaf_stats"] = leaf_stats(tr, Xw, yw["gave"])
            meta["train_rows"] = int(len(Xw))
            meta["train_firsts"] = int(yw["gave"].sum())
        if curve is not None and w == curve_window:
            meta["tree_curve"] = curve
            meta["tree_curve_test"] = curve_test
        rows.append({"train_window": w, "part": "history", "kind": f.kind, "blob": pack(f), "meta": _json(meta)})
    rows.append({"train_window": "all windows", "part": "today", "kind": prod_c.kind, "blob": pack(prod_c),
                 "meta": _json({"weight_h": weight_h})})
    return pd.DataFrame(rows)


def _json(d: dict) -> str:
    import json
    return json.dumps(d, separators=(",", ":"))
