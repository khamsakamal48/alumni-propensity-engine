"""The "Inside the model" views: the model in general (checklist, trees, today's model) and one
alum's score built step by step. Reads the fitted models the v2 notebook saved to
analytics.model_objects; computes everything else from features_current in memory.

The blended log-odds score is
    z = wH * (0.5 * z_checklist + 0.5 * z_trees) + (1 - wH) * (z_today + offset)
so starting a "typical never-donor" at the population average of each part and adding each
part's difference lands exactly on the alum's own score.
"""
from __future__ import annotations

import gzip
import json
import math

import numpy as np
import pandas as pd

from propensity import inside, modeling
from propensity.features import BY_NAME
from propensity.modeling import split_kinds


def _logit(p):
    return modeling.logit(p)


def _group_cols(names: np.ndarray, cols: list[str]) -> dict[str, np.ndarray]:
    """Transformed column positions (from the checklist's preprocessing) belonging to each signal."""
    num, cat = split_kinds(cols)
    out = {}
    for c in cols:
        if c in cat:
            out[c] = np.array([n.startswith(f"cat__{c}_") for n in names])
        else:
            out[c] = np.array([n in (f"num__{c}", f"num__missingindicator_{c}") for n in names])
    return out


class Linear:
    """Exact per-signal pushes of a logistic regression, centred on the population average."""

    def __init__(self, f: modeling.Fitted, X: pd.DataFrame):
        self.f = f
        pre, lr = f.model.named_steps["pre"], f.model.named_steps["lr"]
        self.pre, self.coef, self.b = pre, lr.coef_[0], float(lr.intercept_[0])
        Z = pre.transform(f.matrix(X))
        self.mu = Z.mean(axis=0)
        self.groups = _group_cols(pre.get_feature_names_out(), f.cols)
        C = (Z - self.mu) * self.coef
        self.all = pd.DataFrame({s: C[:, m].sum(axis=1) for s, m in self.groups.items()}, index=X.index)
        self.z = self.b + Z @ self.coef
        self.mean_z = float(self.z.mean())

    def pushes(self, row: pd.DataFrame) -> dict[str, float]:
        Z = self.pre.transform(self.f.matrix(row))[0]
        c = (Z - self.mu) * self.coef
        return {s: float(c[m].sum()) for s, m in self.groups.items()}


class Trees:
    """A shallow LightGBM model as plain trees, with its nudges for any alum."""

    def __init__(self, f: modeling.Fitted, X: pd.DataFrame, meta: dict, fmt_val, words):
        self.f = f
        b = f.model.booster_
        self.booster = b
        dump = b.dump_model()
        self.names = dump["feature_names"]
        self.T = b.num_trees()
        stats = meta.get("leaf_stats") or []
        self.trees, self.leafval = [], []
        for t, info in enumerate(dump["tree_info"]):
            vals = {}
            node = self._node(info["tree_structure"], vals, stats[t] if t < len(stats) else None, fmt_val, words)
            self.trees.append(node)
            L = max(vals) + 1 if vals else 1
            self.leafval.append(np.array([vals.get(k, 0.0) for k in range(L)]))
        # population average of each tree's leaf value, accumulated in chunks to keep memory low
        M = f.matrix(X)
        sums = np.zeros(self.T)
        zsum = np.zeros(len(X))
        for k in range(0, len(X), 8000):
            leaves = b.predict(M.iloc[k:k + 8000], pred_leaf=True)
            v = np.stack([self.leafval[t][leaves[:, t]] for t in range(self.T)], axis=1)
            sums += v.sum(axis=0)
            zsum[k:k + 8000] = v.sum(axis=1)
        self.mean_leaf = sums / len(X)
        self.z = zsum
        self.mean_z = float(zsum.mean())
        gain = b.feature_importance("gain")
        split = b.feature_importance("split")
        self.asks = sorted([{"key": n, "gain": float(g), "splits": int(s)} for n, g, s in zip(self.names, gain, split) if s],
                           key=lambda d: -d["gain"])

    def _node(self, n: dict, vals: dict, st, fmt_val, words) -> dict:
        if "leaf_index" in n or "split_index" not in n:
            i = int(n.get("leaf_index", 0))
            vals[i] = float(n["leaf_value"])
            out = {"leaf": i, "v": round(float(n["leaf_value"]), 5)}
            if st and i < len(st):
                out["n"], out["g"] = st[i]
            return out
        f = self.names[n["split_feature"]]
        meta = BY_NAME.get(f)
        kind = meta.kind if meta else "num"
        w = meta.words if meta else f
        dl = bool(n.get("default_left"))
        if n["decision_type"] == "==":
            codes = [int(c) for c in str(n["threshold"]).split("||") if c != ""]
            cats = self.f.categories.get(f, [])
            vals_ = [cats[c] for c in codes if c < len(cats)]
            q = {"f": f, "kind": "cat", "text": w, "in": vals_}
            yes, no = n["left_child"], n["right_child"]           # in the set goes left
            yes_missing = dl
        elif kind == "bool":
            q = {"f": f, "kind": "bool", "text": w}
            yes, no = n["right_child"], n["left_child"]           # true (1) is above the threshold
            yes_missing = not dl
        else:
            q = {"f": f, "kind": "num", "text": w, "thr": float(n["threshold"]), "label": fmt_val(f, float(n["threshold"]))}
            yes, no = n["right_child"], n["left_child"]           # "above the threshold?"
            yes_missing = not dl
        q["missing"] = "yes" if yes_missing else "no"
        q["yes"] = self._node(yes, vals, st, fmt_val, words)
        q["no"] = self._node(no, vals, st, fmt_val, words)
        # LightGBM's internal_count is the tree's 80% bagging sample; leaves carry full-data counts
        # (leaf_stats), so sum those to keep every box consistent with the ones below it.
        kids = [q["yes"].get("n", q["yes"].get("count")), q["no"].get("n", q["no"].get("count"))]
        q["count"] = int(sum(kids)) if None not in kids else int(n.get("internal_count", 0))
        return q

    def leaves(self, row: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(self.f.matrix(row), pred_leaf=True)[0]


class Today:
    """Model C (today's sources): per-signal pushes centred on the population average."""

    def __init__(self, f, X: pd.DataFrame):
        self.f = f
        if f.kind == "logit":
            self.lin = Linear(f, X)
            self.z, self.mean_z = self.lin.z, self.lin.mean_z
        else:
            self.lin = None
            M = f.matrix(X)
            c = f.model.booster_.predict(M, pred_contrib=True)
            self.cmean = c.mean(axis=0)
            self.z = c.sum(axis=1)
            self.mean_z = float(self.z.mean())

    def pushes(self, row: pd.DataFrame) -> dict[str, float]:
        if self.lin:
            return self.lin.pushes(row)
        c = self.f.model.booster_.predict(self.f.matrix(row), pred_contrib=True)[0] - self.cmean
        return {s: float(v) for s, v in zip(self.f.cols, c[:-1])}


class ModelView:
    def __init__(self, store, mobj: pd.DataFrame | None, fmt_val, value_effects):
        self.store = store
        self.fmt_val, self.value_effects = fmt_val, value_effects
        self.ok = mobj is not None and len(mobj) > 0
        self._cache: dict[str, dict] = {}
        self._gz: dict[str, bytes] = {}
        if not self.ok:
            return
        self.hist = {r.train_window: (r.blob, json.loads(r.meta)) for r in mobj.itertuples() if r.part == "history"}
        today = mobj[mobj["part"] == "today"].iloc[0]
        print("rebuilding today's model view ...")
        self.today = Today(inside.unpack(today.blob), store.feats)

    def windows(self) -> list[str]:
        return list(self.hist) if self.ok else []

    def get(self, w: str) -> dict | None:
        if not self.ok:
            return None
        w = w if w in self.hist else self.store.default_window
        if w not in self.hist:
            return None
        if w not in self._cache:
            blob, meta = self.hist[w]
            f = inside.unpack(blob)
            lg, tr = inside.parts(f)
            X = self.store.feats
            words = lambda k: BY_NAME[k].words if k in BY_NAME else k
            v = {"meta": meta, "f": f,
                 "lin": Linear(lg, X) if lg is not None else None,
                 "trees": Trees(tr, X, meta, self.fmt_val, words) if tr is not None else None}
            wh = float(meta.get("weight_h", 0.5))
            hw = (0.5, 0.5) if (lg is not None and tr is not None) else ((1.0, 0.0) if lg is not None else (0.0, 1.0))
            v["wh"], v["hw"] = wh, hw
            z = np.zeros(len(X))
            if v["lin"]:
                z += wh * hw[0] * v["lin"].z
            if v["trees"]:
                z += wh * hw[1] * v["trees"].z
            z += (1 - wh) * (self.today.z + meta.get("offset", 0.0))
            v["z"] = z
            # check against the stored score for this window: the walkthrough must land on it
            ct = self.store.contrib.get(w)
            if ct is not None:
                stored = ct["base"].fillna(0).to_numpy() + ct[self.store.signals].fillna(0).sum(axis=1).to_numpy()
                v["max_gap"] = float(np.nanmax(np.abs(stored - z)))
                print(f"model view {w}: largest gap between rebuilt and stored score {v['max_gap']:.2e} (log-odds)")
            self._cache[w] = v
        return self._cache[w]

    # ---- the model in general -----------------------------------------------------------------
    def summary_gz(self, w: str) -> bytes:
        v = self.get(w)
        if v is None:
            return gzip.compress(b'{"ok":false}')
        key = w if w in self.hist else self.store.default_window
        if key in self._gz:
            return self._gz[key]
        wh, hw = v["wh"], v["hw"]
        X = self.store.feats
        out = {"ok": True, "window": key, "weight_h": wh, "half": hw,
               "today_kind": self.today.f.kind, "history_kind": v["f"].kind,
               "max_gap": v.get("max_gap")}
        # how much each part moves scores, on the final score's scale
        mv = {}
        if v["lin"]:
            mv["checklist"] = float(np.mean(np.abs(wh * hw[0] * (v["lin"].z - v["lin"].mean_z))))
        if v["trees"]:
            mv["trees"] = float(np.mean(np.abs(wh * hw[1] * (v["trees"].z - v["trees"].mean_z))))
        mv["today"] = float(np.mean(np.abs((1 - wh) * (self.today.z - self.today.mean_z))))
        out["moves"] = mv
        zt = np.full(len(X), wh * (hw[0] * (v["lin"].mean_z if v["lin"] else 0) + hw[1] * (v["trees"].mean_z if v["trees"] else 0))
                     + (1 - wh) * (self.today.mean_z + v["meta"].get("offset", 0.0)))
        out["start_p"] = float(1 / (1 + math.exp(-zt[0])))
        if v["lin"]:
            eff = v["lin"].all * (wh * hw[0])
            out["checklist"] = {"effects": self.value_effects(eff, X, list(eff.columns)),
                                "spread": {s: float(eff[s].quantile(0.95) - eff[s].quantile(0.05)) for s in eff.columns}}
        if v["trees"]:
            t = v["trees"]
            out["trees"] = {"n": t.T, "depth": int(t.f.model.get_params().get("max_depth", 3)),
                            "learning_rate": float(t.f.model.get_params().get("learning_rate", 0)),
                            "scale": wh * hw[1], "trees": t.trees, "asks": t.asks,
                            "mean_leaf": np.round(t.mean_leaf, 5).tolist(),
                            "curve": v["meta"].get("tree_curve"), "curve_test": v["meta"].get("tree_curve_test"),
                            "train_rows": v["meta"].get("train_rows"), "train_firsts": v["meta"].get("train_firsts"),
                            "years": v["meta"].get("years")}
        self._gz[key] = gzip.compress(json.dumps(out, separators=(",", ":")).encode())
        return self._gz[key]

    # ---- one alum, step by step ------------------------------------------------------------------
    def walk(self, cid: int, w: str) -> dict:
        v = self.get(w)
        if v is None or cid not in self.store.feats.index:
            return {"ok": False}
        wh, hw = v["wh"], v["hw"]
        row = self.store.feats.loc[[cid]]
        start = wh * (hw[0] * (v["lin"].mean_z if v["lin"] else 0) + hw[1] * (v["trees"].mean_z if v["trees"] else 0)) \
            + (1 - wh) * (self.today.mean_z + v["meta"].get("offset", 0.0))
        out = {"ok": True, "window": w, "start_z": start}
        total = start
        if v["lin"]:
            p = {s: wh * hw[0] * x for s, x in v["lin"].pushes(row).items()}
            out["checklist"] = sorted([[s, round(x, 5)] for s, x in p.items() if abs(x) > 1e-6], key=lambda a: -abs(a[1]))
            total += sum(p.values())
        if v["trees"]:
            t = v["trees"]
            lv = t.leaves(row)
            vals = np.array([t.leafval[k][lv[k]] for k in range(t.T)])
            nud = wh * hw[1] * (vals - t.mean_leaf)
            out["trees"] = {"leaf": lv.astype(int).tolist(), "nudge": np.round(nud, 6).tolist()}
            total += float(nud.sum())
        p = {s: (1 - wh) * x for s, x in self.today.pushes(row).items()}
        out["today"] = sorted([[s, round(x, 5)] for s, x in p.items() if abs(x) > 1e-6], key=lambda a: -abs(a[1]))
        total += sum(p.values())
        out["final_z"] = total
        out["final_p"] = 1 / (1 + math.exp(-total))
        return out
