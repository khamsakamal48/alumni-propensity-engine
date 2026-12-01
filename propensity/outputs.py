"""Sections 7 and 9: capacity tier, affinity, connections, shortlist and the analytics write.

Nothing here writes to the CRM. Everything lands in propensity_analytics.analytics with its
model version, source and computed_at, so a later run never has to recompute it.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .data import Sources, is_reunion_campaign
from .db import ROOT, query, write

LEVEL_MAPPING = ROOT / "Additional Data Points" / "Campaign Grouping" / "Level Mapping v9.xlsx"


# ---- capacity ----------------------------------------------------------------------------

def capacity_tier(cap: pd.DataFrame) -> pd.DataFrame:
    """Apply config.CAPACITY_RULES in order. Returns tier and the rule that set it."""
    tiers, why = [], []
    for r in cap.itertuples():
        for tier, text, rule in C.CAPACITY_RULES:
            try:
                hit = bool(rule(r))
            except TypeError:
                hit = False
            if hit:
                tiers.append(tier)
                why.append(text)
                break
    return pd.DataFrame({"capacity_tier": tiers, "capacity_rule": why}, index=cap.index)


# ---- affinity ----------------------------------------------------------------------------

def load_level_mapping(path: Path = LEVEL_MAPPING) -> pd.DataFrame:
    """Level Mapping v9: Level 3 Name == campaign_list.description. Read locally, never committed."""
    m = pd.read_excel(path)
    m = m.rename(columns={"Level 3 Name": "campaign", "Level 1 Name": "l1", "Level 2 Name": "l2"})
    m["key"] = m["campaign"].astype(str).str.strip().str.lower()
    return m.drop_duplicates("key")[["key", "l1", "l2"]]


def gift_causes(src: Sources, mapping: pd.DataFrame) -> pd.DataFrame:
    g = src.gifts.copy()
    g["key"] = g["campaign"].fillna("").str.strip().str.lower()
    g = g.merge(mapping, on="key", how="left")
    g["l1"] = g["l1"].fillna("Unmapped")
    g["reunion"] = is_reunion_campaign(g["campaign"])
    return g


def affinity(src: Sources, feats: pd.DataFrame, causes: pd.DataFrame) -> pd.DataFrame:
    """Most likely L1 cause for each alum, from the gifts of their peers.

    Peers are tried narrowest first: batch+hostel, batch, hostel, department. A peer group is
    used when its members made at least MIN_GIFTS classified gifts. Standalone, unmapped and
    reunion/legacy gifts carry no cause signal and are left out (issue #3).
    """
    MIN_GIFTS = 10
    usable = causes[~causes["l1"].isin(["Standalone", "Unmapped"]) & ~causes["reunion"]]
    alum = src.alumni.index
    peers = feats[["class_of", "hostel", "department"]].copy()
    # peer attributes must cover donors too, so rebuild them for every alum with a school record
    sc = src.school.dropna(subset=["class_of"]).sort_values(["constituent_id", "class_of"]).groupby("constituent_id").first()
    from .features import _hostel, _top_n
    allp = pd.DataFrame({"class_of": sc["class_of"], "hostel": _hostel(sc["hostel_raw"]),
                         "department": _top_n(sc["department"]).fillna("Unknown")})
    usable = usable[usable["constituent_id"].isin(alum)].join(allp, on="constituent_id", how="inner")

    levels = [("batch+hostel", ["class_of", "hostel"]), ("batch", ["class_of"]),
              ("hostel", ["hostel"]), ("department", ["department"])]
    result = pd.DataFrame(index=peers.index, columns=["affinity_l1", "affinity_share", "affinity_basis",
                                                       "affinity_n_gifts"], dtype=object)
    todo = pd.Series(True, index=peers.index)
    for basis, keys in levels:
        cnt = usable.groupby(keys + ["l1"]).size().rename("n").reset_index()
        tot = cnt.groupby(keys)["n"].transform("sum")
        cnt["share"] = cnt["n"] / tot
        cnt["total"] = tot
        best = cnt.sort_values("n", ascending=False).drop_duplicates(keys)
        best = best[best["total"] >= MIN_GIFTS]
        m = peers[todo].reset_index().merge(best, on=keys, how="inner").set_index(peers.index.name or "constituent_id")
        result.loc[m.index, ["affinity_l1", "affinity_share", "affinity_basis", "affinity_n_gifts"]] = \
            np.column_stack([m["l1"], m["share"], np.repeat(basis, len(m)), m["total"]])
        todo[m.index] = False
    overall = usable["l1"].value_counts(normalize=True)
    result.loc[todo, ["affinity_l1", "affinity_share", "affinity_basis", "affinity_n_gifts"]] = \
        [overall.index[0], overall.iloc[0], "all alumni", len(usable)]
    result["affinity_share"] = result["affinity_share"].astype(float)
    return result


# ---- connections (#9) --------------------------------------------------------------------

TIE_WEIGHTS = {"batch leader": 6, "same batch+hostel": 5, "overlapping employer": 4,
               "employer is an IITB donor": 3, "same batch+dept": 2, "same city": 1}


def connections(src: Sources, feats_all: pd.DataFrame, targets: pd.Index, per_alum: int = 5) -> pd.DataFrame:
    """Ranked connectors for each target alum. Connectors are alumni who have given.

    Not a model input, so cultivation fields would be allowed here; v1 uses only RE and
    Live Alumni facts. 'Employer is an IITB donor' returns the donor organisation's ID.
    """
    fg = src.gifts.groupby("constituent_id")["gift_date"].min()
    donors = feats_all.index[feats_all.index.isin(fg.index)]
    A = feats_all[["class_of", "hostel", "department"]].copy()
    A["city"] = src.alumni["address_city"].reindex(A.index).str.strip().str.lower()
    A["company"] = src.live_alumni["company"].reindex(A.index).str.strip().str.lower()
    T = A.loc[A.index.intersection(targets)]
    D = A.loc[donors]
    edges = []

    rel = src.relationships
    bl = rel[(rel["type"] == "Batch Leader") & rel["constituent_id"].isin(T.index) & rel["relation_id"].notna()]
    edges.append(pd.DataFrame({"constituent_id": bl["constituent_id"], "connector_id": bl["relation_id"].astype("int64"),
                               "tie": "batch leader"}))

    def pair(keys, tie):
        t = T.dropna(subset=keys).reset_index(names="constituent_id")
        d = D.dropna(subset=keys).reset_index(names="connector_id")
        if tie == "same batch+hostel":
            t, d = t[t["hostel"] != "Other/unknown"], d[d["hostel"] != "Other/unknown"]
        m = t[["constituent_id"] + keys].merge(d[["connector_id"] + keys], on=keys)
        m = m[m["constituent_id"] != m["connector_id"]]
        return m[["constituent_id", "connector_id"]].assign(tie=tie)

    edges += [pair(["class_of", "hostel"], "same batch+hostel"), pair(["company"], "overlapping employer"),
              pair(["class_of", "department"], "same batch+dept")]
    # same city is very broad: keep only donors in the same city AND within 5 batches. Each donor
    # is copied to the 11 batches it may match, so the join never builds every city pair.
    d = D.dropna(subset=["city", "class_of"]).reset_index(names="connector_id")
    d = pd.concat([d.assign(class_of=d["class_of"] + k) for k in range(-5, 6)])
    c = T.dropna(subset=["city", "class_of"]).reset_index(names="constituent_id")[["constituent_id", "city", "class_of"]].merge(
        d[["connector_id", "city", "class_of"]], on=["city", "class_of"])
    c = c[c["constituent_id"] != c["connector_id"]]
    edges.append(c[["constituent_id", "connector_id"]].assign(tie="same city"))

    orgs = query("org_donors.sql")
    om = T.dropna(subset=["company"]).reset_index(names="constituent_id").merge(
        orgs, left_on="company", right_on="org_name")
    edges.append(om[["constituent_id"]].assign(connector_id=om["org_id"], tie="employer is an IITB donor"))

    e = pd.concat(edges, ignore_index=True)
    e["weight"] = e["tie"].map(TIE_WEIGHTS)
    e = (e.groupby(["constituent_id", "connector_id"])
           .agg(score=("weight", "sum"), ties=("tie", lambda s: ", ".join(sorted(set(s), key=lambda t: -TIE_WEIGHTS[t]))))
           .reset_index().sort_values(["constituent_id", "score"], ascending=[True, False]))
    e["rank"] = e.groupby("constituent_id").cumcount() + 1
    e = e[e["rank"] <= per_alum]
    lk = src.alumni["lookup_id"]
    e["connector_lookup_id"] = e["connector_id"].map(lk)
    return e


# ---- write to analytics ------------------------------------------------------------------

def stamp(df: pd.DataFrame, **cols) -> pd.DataFrame:
    df = df.copy()
    for k, v in cols.items():
        df[k] = v
    if "model_version" not in cols:
        df["model_version"] = C.VERSION
    df["computed_at"] = datetime.now(timezone.utc)
    return df


def save_all(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Write each frame to analytics.<name> (replacing the previous run). Returns a log."""
    log = [(name, write(df, name)) for name, df in tables.items()]
    return pd.DataFrame(log, columns=["table", "rows_written"])


def derived_values(feats: pd.DataFrame) -> pd.DataFrame:
    """Imputed values in the long provenance format agreed for the analytics schema."""
    by = feats[["birth_year", "birth_year_imputed"]].reset_index(names="constituent_id")
    return pd.DataFrame({
        "constituent_id": by["constituent_id"], "field": "birth_year", "value": by["birth_year"],
        "is_imputed": by["birth_year_imputed"],
        "method": np.where(by["birth_year_imputed"], "class year minus median graduation age for degree group", "as recorded"),
        "source": np.where(by["birth_year_imputed"], "RE school_list", "RE constituent_list"),
        "confidence": np.where(by["birth_year_imputed"], "medium", "high"),
    })
