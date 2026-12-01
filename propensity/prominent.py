"""Prominent Companies 2026 research: load its per-alum job facts into the analytics schema.

The research (a separate project) took a watchlist of wealth-creating companies, found IITB
alumni working there through Live Alumni and Sales Navigator, and linked them to Raiser's Edge.
We reuse its job facts as signals. We do NOT reuse its score or tier: they include points for
past IITB giving (`Pts giving`) and Live Alumni's star rating, which would leak donor status.

Kept: company watchlist tier and category, seniority band, founder / investor flags, years at
the company, estimated compensation, company size and industry, country, city, and how the
row was linked to RE (so the leakage check can be split by link method).
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config as C

ID_COL = "RE constituent ID (lookup_id)"

KEEP = {
    "Company tier": "pc_company_tier",
    "Category": "pc_category",
    "Watchlist company": "pc_watchlist_company",
    "Seniority band": "pc_seniority_band",
    "Founder": "pc_founder",
    "Investor": "pc_investor",
    "Stealth startup": "pc_stealth",
    "Years at company": "pc_tenure_yrs",
    "Est. total compensation (USD)": "pc_comp_usd",
    "Comp. estimate source": "pc_comp_source",
    "Company size": "pc_company_size",
    "Company industry": "pc_company_industry",
    "Country": "pc_country",
    "City": "pc_city",
    "How linked to Raiser's Edge": "pc_match_method",
}
# Never loaded: composite score, its points, RE giving copies, vendor rating, contact details.
FORBIDDEN = ("Tier", "Score (0-100)", "Pts ", "RE lifetime giving", "RE gift count", "RE last gift date",
             "RE pledged amount", "RE pledge count", "Donor (gift or pledge)", "LA star rating",
             "Name", "LinkedIn", "Business email", "Personal email")

SENIORITY_ORDER = ["Owner / CXO / Partner", "VP / Director / Head", "Principal / Staff / Sr Manager",
                   "Senior IC", "Academic", "Ambiguous (Manager/Consultant/Scientist)",
                   "Ambiguous (no level in title)"]


def read_workbook(path: str = C.PROMINENT_XLSX, sheet: str = C.PROMINENT_SHEET) -> tuple[pd.DataFrame, dict]:
    """One row per RE lookup_id with the kept columns. Returns (frame, load report)."""
    raw = pd.read_excel(path, sheet_name=sheet)
    rep = {"rows_in_workbook": len(raw), "rows_with_re_id": int(raw[ID_COL].notna().sum())}
    df = raw[raw[ID_COL].notna()].copy()
    df["lookup_id"] = df[ID_COL].astype("int64").astype(str)
    df = df[["lookup_id"] + list(KEEP)].rename(columns=KEEP)

    for c in ("pc_founder", "pc_investor", "pc_stealth"):
        df[c] = df[c].astype("string").str.strip().str.lower().eq("yes").fillna(False).astype(bool)
    df["pc_company_tier"] = pd.to_numeric(df["pc_company_tier"], errors="coerce")
    df["pc_tenure_yrs"] = pd.to_numeric(df["pc_tenure_yrs"], errors="coerce")
    df["pc_comp_usd"] = pd.to_numeric(df["pc_comp_usd"], errors="coerce")
    df["pc_company_size"] = df["pc_company_size"].astype("string").str.replace(r"\s*employees$", "", regex=True)

    # one RE record linked to several research rows: keep the most senior / best-tier job
    df["_tier"] = df["pc_company_tier"].fillna(9)
    df["_sen"] = df["pc_seniority_band"].map({s: i for i, s in enumerate(SENIORITY_ORDER)}).fillna(99)
    dup = df["lookup_id"].duplicated(keep=False)
    rep["lookup_ids_with_several_rows"] = int(df.loc[dup, "lookup_id"].nunique())
    df = (df.sort_values(["lookup_id", "_tier", "_sen", "pc_comp_usd"], ascending=[True, True, True, False])
            .drop_duplicates("lookup_id").drop(columns=["_tier", "_sen"]))
    rep["unique_lookup_ids"] = len(df)

    leaked = [k for k in KEEP if any(k == f or k.startswith(f) for f in FORBIDDEN)]
    assert not leaked, f"forbidden research columns loaded: {leaked}"

    df["source"] = "prominent_companies_2026"
    df["as_of"] = C.PROMINENT_AS_OF
    df["loaded_at"] = datetime.now(timezone.utc)
    return df.reset_index(drop=True), rep


def load_to_analytics(path: str = C.PROMINENT_XLSX) -> dict:
    """One-off copy of the research into analytics.prominent_alums (replaces the previous copy)."""
    from .db import write
    df, rep = read_workbook(path)
    rep["rows_written"] = write(df, C.PROMINENT_TABLE)
    return rep


def read_from_analytics() -> pd.DataFrame:
    from .db import ANALYTICS_SCHEMA, analytics_engine
    return pd.read_sql_table(C.PROMINENT_TABLE, analytics_engine(), schema=ANALYTICS_SCHEMA)


def seniority_rank(band: pd.Series) -> pd.Series:
    """0 = Owner/CXO/Partner ... higher = more junior; NaN when not in the research."""
    return band.map({s: i for i, s in enumerate(SENIORITY_ORDER)}).astype(float)


def log_comp(comp: pd.Series) -> pd.Series:
    comp = pd.to_numeric(comp, errors="coerce")
    return np.log10(comp.where(comp > 0))
