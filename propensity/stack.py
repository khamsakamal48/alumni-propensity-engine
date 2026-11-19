"""v2: yearly stacked cohorts and the training-window menu.

At each snapshot T (4 Nov of a year) the cohort is every alum who had graduated and had not
given yet; the label is a first gift in the next HORIZON_MONTHS. Stacking one cohort per year
lets the model learn from every year's first-time donors instead of one window. The same alum
appears in many cohorts (until they give), each time with the facts known at that snapshot.

Training windows: "Ny" = the N most recent cohorts, "all" = every cohort since
STACK_FIRST_YEAR. The held-out check trains on cohorts that end before HOLDOUT_YEAR and tests
on the HOLDOUT_YEAR cohort, which no model in the check has seen.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from . import config as C
from .data import Sources
from .features import build_features, labels


def snapshot(year: int) -> date:
    return date(year, *C.STACK_DAY)


def label_end(T: date) -> date:
    end = (pd.Timestamp(T) + pd.DateOffset(months=C.HORIZON_MONTHS)).date()
    return min(end, C.DATA_END)


def window_years(window: str, last_year: int) -> list[int]:
    """Cohort years in a training window that ends with the cohort `last_year`."""
    n = C.TRAIN_WINDOWS[window]
    first = C.STACK_FIRST_YEAR if n is None else max(C.STACK_FIRST_YEAR, last_year - n + 1)
    return list(range(first, last_year + 1))


def build_stack(src: Sources, years: list[int], verbose: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Features and labels for each yearly cohort, stacked. Index = constituent_id (repeats
    across cohorts); column `cohort` = snapshot year. History-only features (current=False):
    Netcore, Almabase events and Live Alumni do not exist for past years."""
    Xs, ys = [], []
    for yr in years:
        T = snapshot(yr)
        X = build_features(src, T, population="non_donors", current=False)
        y = labels(src, X.index, T, label_end(T))
        X = X.assign(cohort=yr)
        y = y.assign(cohort=yr)
        Xs.append(X)
        ys.append(y)
        if verbose:
            print(f"cohort {T} -> {label_end(T)}: {len(X):,} non-donors, {int(y.gave.sum()):,} first gifts")
    X, y = pd.concat(Xs), pd.concat(ys)
    # an alum can only be in a cohort while still a non-donor
    fg = src.gifts.groupby("constituent_id")["gift_date"].min()
    first = X.index.to_series().map(fg)
    assert not (first < pd.to_datetime(X["cohort"].map(snapshot))).any(), "donor found in a later cohort"
    return X, y


def take(X: pd.DataFrame, y: pd.DataFrame, years: list[int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    m = X["cohort"].isin(years).to_numpy()
    return X[m], y[m]
