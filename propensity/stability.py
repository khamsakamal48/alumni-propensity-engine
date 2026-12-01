"""v2: is a signal steady across years, or carried by one campaign?

Leadership saw a hostel come out as a strong signal and suspected an old hostel-specific
campaign behind it. This module finds such signals from the data, without being told which:

1. lift_table: for each cohort year, each group's first-gift rate vs that year's average.
2. concentrated: groups whose extra first gifts (above what the year's average predicts)
   pile up in a few years: a campaign, not a lasting pattern.
3. campaign_attribution: for a flagged group and years, which campaigns those first gifts went
   to, and how much of each campaign's first-time donors came from that group.
4. window_ranks: how strongly each signal pushes scores under each training window.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import Sources

HOSTEL_CAMPAIGN_REGEX = r"hostel|\bH-? ?\d{1,2}\b|tansa"


def lift_table(X: pd.DataFrame, y: pd.Series, col: str) -> pd.DataFrame:
    """Long table: cohort, group, pool, firsts, rate, year average, lift, excess firsts."""
    d = pd.DataFrame({"cohort": X["cohort"].to_numpy(), "group": X[col].astype(str).to_numpy(),
                      "y": np.asarray(y).astype(int)})
    t = d.groupby(["cohort", "group"])["y"].agg(firsts="sum", pool="size").reset_index()
    base = d.groupby("cohort")["y"].mean().rename("year_rate")
    t = t.join(base, on="cohort")
    t["rate"] = t["firsts"] / t["pool"]
    t["lift"] = t["rate"] / t["year_rate"]
    t["expected"] = t["pool"] * t["year_rate"]
    t["excess"] = t["firsts"] - t["expected"]
    return t


def concentrated(lt: pd.DataFrame, top_k: int = 3, min_excess: float = 10.0) -> pd.DataFrame:
    """Per group: overall lift, total excess first gifts, and the share of that excess made in
    its top_k years. A high share means the signal is one or two campaigns, not a habit."""
    rows = []
    for g, t in lt.groupby("group"):
        pos = t["excess"].clip(lower=0)
        tot_excess = t["excess"].sum()
        top = t.sort_values("excess", ascending=False).head(top_k)
        rows.append({
            "group": g,
            "pool_person_years": int(t["pool"].sum()),
            "first_gifts": int(t["firsts"].sum()),
            "overall_lift": t["firsts"].sum() / t["expected"].sum(),
            "excess_first_gifts": tot_excess,
            "share_of_excess_in_top_years": pos.nlargest(top_k).sum() / pos.sum() if pos.sum() > 0 else np.nan,
            "top_years": ", ".join(str(int(c)) for c in top["cohort"]),
            "lift_in_top_years": top["firsts"].sum() / top["expected"].sum(),
            "lift_other_years": (t["firsts"].sum() - top["firsts"].sum())
                                / max(1e-9, t["expected"].sum() - top["expected"].sum()),
            "lift_last_3_years": (t.nlargest(3, "cohort")["firsts"].sum()
                                  / t.nlargest(3, "cohort")["expected"].sum()),
        })
    out = pd.DataFrame(rows).set_index("group")
    out["campaign_driven"] = ((out["excess_first_gifts"] >= min_excess)
                              & (out["lift_in_top_years"] >= 1.5 * out["lift_other_years"].clip(lower=1.0)))
    return out.sort_values("excess_first_gifts", ascending=False)


def first_gift_campaigns(src: Sources, X: pd.DataFrame, y: pd.DataFrame) -> pd.DataFrame:
    """One row per (cohort, alum) who made a first gift: the campaign of that first gift."""
    pos = y[y["gave"]].copy()
    g = src.gifts.sort_values("gift_date").drop_duplicates("constituent_id").set_index("constituent_id")
    pos["campaign"] = pos.index.to_series().map(g["campaign"]).fillna("(no campaign)")
    return pos


def campaign_attribution(src: Sources, X: pd.DataFrame, y: pd.DataFrame, col: str, group: str,
                         years: list[int], mapping: pd.DataFrame | None = None, top: int = 8) -> pd.DataFrame:
    """Campaigns behind a group's first gifts in the given cohort years.

    share_of_group: share of the group's first gifts in those years that went to the campaign.
    group_share_of_campaign: share of the campaign's first-time donors (all groups, same years)
    who belong to the group. Both high = a campaign aimed at that group."""
    pos = first_gift_campaigns(src, X, y)
    grp = X.loc[y["gave"].to_numpy(), col].astype(str).to_numpy()
    pos["group"] = grp
    pos = pos[pos["cohort"].isin(years)]
    mine = pos[pos["group"] == group]
    c = mine["campaign"].value_counts().head(top).rename("first_gifts_from_group").to_frame()
    c["share_of_group"] = c["first_gifts_from_group"] / max(1, len(mine))
    allc = pos["campaign"].value_counts()
    c["campaign_first_gifts_all_groups"] = allc.reindex(c.index)
    c["group_share_of_campaign"] = c["first_gifts_from_group"] / c["campaign_first_gifts_all_groups"]
    c["hostel_named"] = c.index.str.contains(HOSTEL_CAMPAIGN_REGEX, case=False, regex=True)
    if mapping is not None:
        m = mapping.set_index("key")
        k = c.index.str.strip().str.lower()
        c["l1"] = m["l1"].reindex(k).to_numpy()
        c["l2"] = m["l2"].reindex(k).to_numpy()
    return c


def hostel_named_campaigns(src: Sources) -> pd.DataFrame:
    """Campaigns whose name mentions a hostel, with gifts and donors by gift year."""
    g = src.gifts[src.gifts["campaign"].fillna("").str.contains(HOSTEL_CAMPAIGN_REGEX, case=False, regex=True)]
    return (g.assign(year=g["gift_date"].dt.year)
             .groupby(["campaign", "year"]).agg(gifts=("amount", "size"), donors=("constituent_id", "nunique"))
             .reset_index().sort_values(["donors"], ascending=False))


def window_ranks(contribs: dict[str, pd.DataFrame], features: list[str] | None = None) -> pd.DataFrame:
    """Mean absolute push of each signal on today's scores, and its rank, per training window."""
    imp = {w: c.drop(columns="_base").abs().mean() for w, c in contribs.items()}
    t = pd.DataFrame(imp).fillna(0.0)
    ranks = t.rank(ascending=False, method="min").astype(int).add_suffix(" rank")
    out = pd.concat([t, ranks], axis=1)
    if features:
        out = out.loc[[f for f in features if f in out.index]]
    return out


def group_check(X: pd.DataFrame, y: pd.DataFrame, col: str, cols: list[str], kind: str,
                windows: list[str], test_years: list[int]) -> pd.DataFrame:
    """Which view predicts a held-out year's first gifts per group better: the model, or each
    group's raw first-gift rate over the same training years (what the heatmap shows)?
    One row per window, test year and group: alumni, actual first gifts, model's expected
    first gifts, and the raw-rate expectation."""
    from . import modeling
    from .stack import take, window_years
    rows = []
    for w in windows:
        for ty in test_years:
            Xtr, ytr = take(X, y, window_years(w, ty - 1))
            Xt, yt = take(X, y, [ty])
            rate = pd.Series(ytr["gave"].to_numpy(), index=Xtr[col].astype(str).to_numpy()).groupby(level=0).mean()
            g = pd.DataFrame({"group": Xt[col].astype(str).to_numpy(), "actual": yt["gave"].astype(int).to_numpy(),
                              "model": modeling.fit(Xtr, ytr["gave"], cols, kind).predict(Xt)})
            g["raw"] = g["group"].map(rate).fillna(ytr["gave"].mean())
            t = g.groupby("group").agg(alumni=("actual", "size"), actual=("actual", "sum"),
                                       model=("model", "sum"), raw=("raw", "sum")).reset_index()
            rows.append(t.assign(signal=col, train_window=w, test_year=ty))
    return pd.concat(rows, ignore_index=True)
