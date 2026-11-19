"""Sections 5-7: fit, test and compare models.

Two model types per target:
  - logistic regression: the readable baseline
  - gradient-boosted trees (LightGBM): used only if it ranks clearly better (see PREFER_TREES_IF)

Success measure (plan): share of real first-time donors found in the top 10% of the ranking.
Random picking finds 10%.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .features import BY_NAME

SEED = 20261104
# Trees replace logistic regression only if they capture at least this many more points of
# first-time donors in the top decile on the test set.
PREFER_TREES_IF = 0.02

# Logistic regression strength. 0.1 (stronger than sklearn's default 1.0) because Model C learns
# from ~70 donors: at 0.3 it leaned on employer size and on "size not known"; at 0.1 it ranks
# better out-of-fold and leans on degree, hostel giving, reunion timing and Life Membership.
LOGIT_C = 0.1

LGBM_PARAMS = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=50,
                   subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
                   random_state=SEED, verbose=-1)
# v2: shallow trees (depth 3). In the Nov 2026 bake-off (13 model types, two held-out years) shallow
# LightGBM beat deeper trees, CatBoost, random forest, EBM and neural networks on average.
SHALLOW_PARAMS = {**LGBM_PARAMS, "n_estimators": 800, "learning_rate": 0.02, "num_leaves": 7, "max_depth": 3,
                  "min_child_samples": 200}
# v2 default: 50/50 log-odds average of logistic regression and shallow trees. Trees find more
# reunion/legacy donors; logistic regression holds up better on first gifts to other causes; the
# blend kept both (bake-off, Nov 2026). Contributions of both parts add up, so reasons stay exact.
KINDS = ("logit", "trees", "trees_shallow", "blend")


def split_kinds(cols: list[str]) -> tuple[list[str], list[str]]:
    cat = [c for c in cols if BY_NAME[c].kind == "cat"]
    return [c for c in cols if c not in cat], cat


def _prep_numeric(X: pd.DataFrame, num: list[str]) -> pd.DataFrame:
    return X[num].astype(float)


@dataclass
class Fitted:
    kind: str                 # "logit" or "trees"
    cols: list[str]
    model: object
    categories: dict | None = None

    def matrix(self, X: pd.DataFrame) -> pd.DataFrame:
        num, cat = split_kinds(self.cols)
        M = _prep_numeric(X, num)
        for c in cat:
            if self.kind == "trees":
                M[c] = pd.Categorical(X[c].astype("string").fillna("Unknown"), categories=self.categories[c])
            else:
                M[c] = X[c].astype("string").fillna("Unknown").astype(object)
        return M[self.cols]

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.model.predict_proba(self.matrix(X))[:, 1]


@dataclass
class Blended:
    """Weighted log-odds average of fitted models; predicts and explains like one model."""
    parts: list
    weights: list
    cols: list[str]
    kind: str = "blend"

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        z = sum(w * logit(f.predict(X)) for w, f in zip(self.weights, self.parts))
        return 1 / (1 + np.exp(-z))


def fit(X: pd.DataFrame, y: pd.Series, cols: list[str], kind: str = "logit"):
    if kind == "blend":
        return Blended([fit(X, y, cols, "logit"), fit(X, y, cols, "trees_shallow")], [0.5, 0.5], cols)
    num, cat = split_kinds(cols)
    y = y.astype(int).to_numpy()
    if kind == "logit":
        pre = ColumnTransformer([
            ("num", Pipeline([("impute", SimpleImputer(strategy="median", add_indicator=True)),
                              ("scale", StandardScaler())]), num),
            ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=30,
                                  sparse_output=False), cat),
        ], verbose_feature_names_out=True)
        model = Pipeline([("pre", pre), ("lr", LogisticRegression(C=LOGIT_C, max_iter=5000))])
        f = Fitted("logit", cols, model)
        model.fit(f.matrix(X), y)
        return f
    cats = {c: sorted(X[c].astype("string").fillna("Unknown").unique().tolist()) for c in cat}
    params = SHALLOW_PARAMS if kind == "trees_shallow" else LGBM_PARAMS
    f = Fitted("trees", cols, LGBMClassifier(**params), cats)
    f.model.fit(f.matrix(X), y, categorical_feature=cat or "auto")
    return f


# ---- evaluation --------------------------------------------------------------------------

def top_share_capture(y, p, share: float = 0.10) -> float:
    y = np.asarray(y).astype(int)
    k = max(1, int(round(len(p) * share)))
    top = np.argsort(-np.asarray(p), kind="stable")[:k]
    return y[top].sum() / max(1, y.sum())


def evaluate(y, p, n_boot: int = 500, seed: int = SEED) -> dict:
    y = np.asarray(y).astype(int)
    p = np.asarray(p)
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() > 0:
            boots.append(top_share_capture(y[i], p[i]))
    cap = top_share_capture(y, p)
    return {"n": len(y), "positives": int(y.sum()), "base_rate": y.mean(),
            "auc": roc_auc_score(y, p) if 0 < y.sum() < len(y) else np.nan,
            "pr_auc": average_precision_score(y, p) if y.sum() else np.nan,
            "top10_capture": cap, "top10_ci_low": np.percentile(boots, 2.5),
            "top10_ci_high": np.percentile(boots, 97.5), "lift_top10": cap / 0.10}


def gains(y, p, points: int = 20) -> pd.DataFrame:
    """Cumulative share of donors found when calling down the ranked list."""
    y = np.asarray(y).astype(int)
    order = np.argsort(-np.asarray(p), kind="stable")
    cum = np.cumsum(y[order]) / max(1, y.sum())
    xs = np.linspace(0, 1, points + 1)[1:]
    return pd.DataFrame({"share_called": xs,
                         "share_of_donors_found": [cum[max(0, int(round(x * len(y))) - 1)] for x in xs]})


def decile_table(y, p) -> pd.DataFrame:
    d = pd.DataFrame({"y": np.asarray(y).astype(int), "p": p})
    d["decile"] = 10 - pd.qcut(d["p"].rank(method="first"), 10, labels=False)
    t = d.groupby("decile").agg(alumni=("y", "size"), donors=("y", "sum"), mean_score=("p", "mean"))
    t["give_rate"] = t["donors"] / t["alumni"]
    t["share_of_donors"] = t["donors"] / t["donors"].sum()
    t["cumulative_share"] = t["share_of_donors"].cumsum()
    return t


def out_of_fold(X: pd.DataFrame, y: pd.Series, cols: list[str], kind: str,
                folds: int = 5, repeats: int = 3, groups: pd.Series | None = None) -> np.ndarray:
    """Average out-of-fold score per alum (each alum is scored only by models that never saw them).

    groups: keep each group (default: batch, i.e. class year) wholly inside one fold. Gifts
    cluster by batch (one batch's scholarship drive can be a quarter of a small window), and
    splitting a batch across folds would let the model learn it from its own classmates.
    """
    yv = y.astype(int).to_numpy()
    g = (X["class_of"] if groups is None else groups).to_numpy()
    total = np.zeros(len(y))
    count = np.zeros(len(y))
    for r in range(repeats):
        sgkf = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=SEED + r)
        for tr, te in sgkf.split(X, yv, g):
            f = fit(X.iloc[tr], y.iloc[tr], cols, kind)
            total[te] += f.predict(X.iloc[te])
            count[te] += 1
    return total / count


def capture_by(y, p, segment: pd.Series, share: float = 0.10) -> pd.DataFrame:
    """Top-decile capture within each kind of donor (e.g. reunion/legacy first gift vs other).

    The ranking is over everyone; the share is of that segment's donors found in the top 10%.
    """
    y = pd.Series(np.asarray(y).astype(bool), index=segment.index)
    top = pd.Series(np.asarray(p), index=segment.index).rank(ascending=False, method="first") <= share * len(y)
    d = pd.DataFrame({"segment": segment[y], "in_top": top[y]})
    t = d.groupby("segment").agg(donors=("in_top", "size"), found_in_top10=("in_top", "mean"))
    t.loc["all donors"] = [len(d), d["in_top"].mean()]
    return t


def logit(p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def horizon_offset(p_h, p_c) -> float:
    """Shift that puts Model C's log-odds on Model H's scale (same average over the population).

    Model C is trained on a ~6-month window, Model H on 3 years, so their raw probabilities
    differ by a constant. Shifting does not change C's ranking; it makes the blended score read
    as Model H's "chance of a first gift within 3 years".
    """
    return float(np.mean(logit(p_h)) - np.mean(logit(p_c)))


def blend(p_h, p_c, weight_h: float, offset: float | None = None) -> np.ndarray:
    """Weighted average of two models on the log-odds scale, returned as a probability."""
    off = horizon_offset(p_h, p_c) if offset is None else offset
    z = weight_h * logit(p_h) + (1 - weight_h) * (logit(p_c) + off)
    return 1 / (1 + np.exp(-z))


def choose(metrics: dict[str, dict]) -> str:
    """Pick 'trees' only when they beat logistic regression clearly on top-decile capture."""
    gain = metrics["trees"]["top10_capture"] - metrics["logit"]["top10_capture"]
    return "trees" if gain >= PREFER_TREES_IF else "logit"


def metrics_frame(results: dict[str, dict]) -> pd.DataFrame:
    return pd.DataFrame(results).T[["n", "positives", "base_rate", "auc", "pr_auc", "top10_capture",
                                     "top10_ci_low", "top10_ci_high", "lift_top10"]]
