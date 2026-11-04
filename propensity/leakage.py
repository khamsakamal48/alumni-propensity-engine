"""Section 4: test each undated feature for "donor-only coverage" before a model may use it.

The trap (CLAUDE.md): officers update records after a donation, so a field that is filled in
mostly for people who have *already* given re-finds donors instead of predicting them.

Test, run on today's data for every alum:
  cov_never  = coverage among alumni who have never given
  cov_past   = coverage among alumni who first gave before the Model C cohort date
  cov_future = coverage among alumni who first gave after it (the Model C label window)

A field that genuinely predicts giving should be about as common among future donors as among
past donors. A field filled in *because* someone gave is common among past donors only.

Rule: an undated feature is dropped when cov_past / cov_never >= PAST_RATIO and
cov_future / cov_never < FUTURE_RATIO. Dated features are never dropped by this test (they are
cut at the snapshot, so they cannot follow the gift). Every outcome is listed with its reason.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import BY_NAME

PAST_RATIO = 1.5
FUTURE_RATIO = 1.2


def _covered(s: pd.Series) -> pd.Series:
    f = BY_NAME[s.name]
    if f.kind == "bool":
        return s.fillna(False).astype(bool)
    if f.kind == "cat":
        return s.notna() & ~s.astype(str).isin(["Unknown", "Other/unknown", "Abroad/unknown", "nan", "None"])
    return s.notna() & s.ne(0)


def coverage_check(feats_all: pd.DataFrame, first_gift: pd.Series, cohort_date) -> pd.DataFrame:
    """feats_all: build_features(..., population='all', current=True) as of today."""
    fg = feats_all.index.to_series().map(first_gift)
    T = pd.Timestamp(cohort_date)
    groups = {"never": fg.isna(), "past": fg < T, "future": fg >= T}
    rows = []
    for name, feat in BY_NAME.items():
        if name not in feats_all or feat.models == "-":
            continue
        cov = _covered(feats_all[name])
        r = {g: cov[m].mean() for g, m in groups.items()}
        past_ratio = r["past"] / r["never"] if r["never"] > 0 else np.inf
        fut_ratio = r["future"] / r["never"] if r["never"] > 0 else np.inf
        if feat.dated:
            keep, why = True, "dated: cut at the snapshot"
        elif past_ratio >= PAST_RATIO and fut_ratio < FUTURE_RATIO:
            keep, why = False, "filled in mainly after a gift (past donors only)"
        elif past_ratio >= PAST_RATIO:
            keep, why = True, "donor-skewed, but future donors show it too: kept, watch in SHAP"
        else:
            keep, why = True, "coverage similar across groups"
        rows.append({"feature": name, "group": feat.group, "source": feat.source, "dated": feat.dated,
                     "cov_never": r["never"], "cov_past_donors": r["past"], "cov_future_donors": r["future"],
                     "past_vs_never": past_ratio, "future_vs_never": fut_ratio, "keep": keep, "reason": why,
                     "n_future": int(groups["future"].sum())})
    return pd.DataFrame(rows).sort_values(["keep", "past_vs_never"], ascending=[True, False])


def dropped(report: pd.DataFrame, overrides: dict[str, bool] | None = None) -> set[str]:
    """Features to drop. `overrides` lets a reviewer force a decision: {"la_has_profile": False}."""
    keep = report.set_index("feature")["keep"].to_dict()
    keep.update(overrides or {})
    return {k for k, v in keep.items() if not v}
