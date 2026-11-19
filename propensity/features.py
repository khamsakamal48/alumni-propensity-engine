"""Section 3: build the feature table for any snapshot date.

Every feature is computed "as of" a snapshot date T. Dated facts (gifts, actions, portal
registration, Netcore sends) are cut at T. Undated facts (address, Life Member, Almabase
events, Live Alumni job) are today's values; they are marked `dated=False` in the catalog and
go through the leakage check in section 4 before a model may use them.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from . import config as C
from .data import Sources, first_gift_dates, is_reunion_campaign, netcore_window
from .ppp import ratio as ppp_ratio


# ---- feature catalog ---------------------------------------------------------------------

@dataclass(frozen=True)
class Feature:
    name: str
    group: str          # CASE-style engagement mode / plan group
    source: str
    models: str         # "H" = Model H and C, "C" = Model C only, "-" = stored, not modelled
    dated: bool         # True when the value is known to be as of the snapshot
    kind: str           # "num", "bool" or "cat"
    words: str          # plain-English label for reasons
    since: str = "v1"   # "v2" = added for the v2 stacked model; v1 never offers it


CATALOG = [
    # Life stage
    Feature("yrs_since_grad", "Life stage", "RE school", "H", True, "num", "years since graduation"),
    Feature("reunion_window", "Life stage", "RE school", "H", True, "bool", "a 10/25/50-year reunion is within 2 years"),
    Feature("degree_group", "Life stage", "RE school", "H", True, "cat", "first IITB degree"),
    Feature("n_iitb_degrees", "Life stage", "RE school", "H", True, "num", "number of IITB degrees"),
    # Belonging
    Feature("department", "Belonging", "RE school", "H", True, "cat", "department"),
    Feature("hostel", "Belonging", "RE school", "H", True, "cat", "hostel"),
    Feature("batch_give_rate", "Belonging", "RE gifts", "H", True, "num", "share of their batch who have given"),
    Feature("hostel_give_rate", "Belonging", "RE gifts", "H", True, "num", "share of their hostel's alumni who have given"),
    Feature("batch_hostel_give_rate", "Belonging", "RE gifts", "H", True, "num", "share of their batch-and-hostel peers who have given"),
    Feature("dept_give_rate", "Belonging", "RE gifts", "H", True, "num", "share of their department's alumni who have given"),
    # Membership
    Feature("life_member", "Membership", "RE codes", "H", False, "bool", "Life Member of IITBAA"),
    Feature("chapter_member", "Membership", "Almabase", "C", False, "bool", "belongs to an alumni chapter"),
    # Experiential
    Feature("drf_contacts", "Experiential", "RE actions", "H", True, "num", "earlier contacts from DRF (calls, meetings)"),
    Feature("events_n", "Experiential", "Almabase", "C", False, "num", "alumni events registered for"),
    Feature("reunion_events_n", "Experiential", "Almabase", "C", False, "num", "reunion events registered for"),
    # Geography
    Feature("country_group", "Geography", "RE address", "H", False, "cat", "country of residence"),
    Feature("india_metro", "Geography", "RE address", "H", False, "cat", "city"),
    # Portal
    Feature("portal_registered", "Portal", "Almabase", "H", True, "bool", "registered on the alumni portal"),
    Feature("yrs_on_portal", "Portal", "Almabase", "H", True, "num", "years on the alumni portal"),
    Feature("profile_completion", "Portal", "Almabase", "C", False, "num", "portal profile completeness"),
    # Communication (Netcore, window before the snapshot)
    Feature("nc_on_list", "Communication", "Netcore", "C", True, "bool", "on the DRF/IITBAA email list"),
    Feature("nc_sent", "Communication", "Netcore", "C", True, "num", "emails received"),
    Feature("nc_clicked", "Communication", "Netcore", "C", True, "num", "emails clicked"),
    Feature("nc_click_rate", "Communication", "Netcore", "C", True, "num", "share of emails clicked"),
    Feature("nc_unsub", "Communication", "Netcore", "C", True, "bool", "unsubscribed"),
    Feature("nc_hard_bounce", "Communication", "Netcore", "C", True, "bool", "email address bounces"),
    # Career (current job; whole career feeds capacity only)
    Feature("la_has_profile", "Career", "Live Alumni", "C", False, "bool", "has a Live Alumni job profile"),
    Feature("la_log_salary", "Career", "Live Alumni", "C", False, "num", "estimated salary"),
    Feature("la_title_senior", "Career", "Live Alumni", "C", False, "bool", "holds a senior title"),
    Feature("la_company_size", "Career", "Live Alumni", "C", False, "num", "employer headcount"),
    Feature("la_company_type", "Career", "Live Alumni", "C", False, "cat", "employer type"),
    Feature("la_industry", "Career", "Live Alumni", "C", False, "cat", "employer industry"),
    # v2: peer giving over the last PEER_WINDOW_YEARS only, so an old one-off campaign fades out
    Feature("batch_give_rate_5y", "Belonging", "RE gifts", "H", True, "num", "share of their batch who gave in the last 5 years", "v2"),
    Feature("hostel_give_rate_5y", "Belonging", "RE gifts", "H", True, "num", "share of their hostel's alumni who gave in the last 5 years", "v2"),
    Feature("batch_hostel_give_rate_5y", "Belonging", "RE gifts", "H", True, "num", "share of their batch-and-hostel peers who gave in the last 5 years", "v2"),
    Feature("dept_give_rate_5y", "Belonging", "RE gifts", "H", True, "num", "share of their department's alumni who gave in the last 5 years", "v2"),
    # v2: Prominent Companies 2026 research (current job, 12 Nov 2026; undated, so leakage-checked)
    Feature("pc_in_research", "Career", "Prominent Companies 2026", "H", False, "bool", "found by the Prominent Companies research", "v2"),
    Feature("pc_company_tier", "Career", "Prominent Companies 2026", "H", False, "cat", "employer on the wealth-creating company watchlist", "v2"),
    Feature("pc_category", "Career", "Prominent Companies 2026", "H", False, "cat", "employer category", "v2"),
    Feature("pc_seniority_band", "Career", "Prominent Companies 2026", "H", False, "cat", "seniority", "v2"),
    Feature("pc_founder", "Career", "Prominent Companies 2026", "H", False, "bool", "founder or co-founder", "v2"),
    Feature("pc_investor", "Career", "Prominent Companies 2026", "H", False, "bool", "investor (VC / angel)", "v2"),
    Feature("pc_tenure_yrs", "Career", "Prominent Companies 2026", "H", False, "num", "years at current company", "v2"),
    Feature("pc_log_comp", "Career", "Prominent Companies 2026", "H", False, "num", "estimated total pay", "v2"),
    # Stored for provenance and capacity, never modelled
    Feature("birth_year", "Life stage", "RE / imputed", "-", False, "num", "birth year"),
]
BY_NAME = {f.name: f for f in CATALOG}


def catalog_frame() -> pd.DataFrame:
    return pd.DataFrame([f.__dict__ for f in CATALOG])


def model_features(model: str, dropped: set[str] = frozenset(), v2: bool = False) -> list[str]:
    """Features offered to Model 'H' or 'C', minus any dropped by the leakage check.

    v2=False keeps the v1 feature set exactly (the v1 notebook stays reproducible)."""
    allowed = {"H": {"H"}, "C": {"H", "C"}}[model]
    return [f.name for f in CATALOG if f.models in allowed and f.name not in dropped
            and (v2 or f.since == "v1")]


V2_PEER_5Y = ["batch_give_rate_5y", "hostel_give_rate_5y", "batch_hostel_give_rate_5y", "dept_give_rate_5y"]
V1_PEER = ["batch_give_rate", "hostel_give_rate", "batch_hostel_give_rate", "dept_give_rate"]
RESEARCH = [f.name for f in CATALOG if f.source == "Prominent Companies 2026"]


# ---- helpers -----------------------------------------------------------------------------

def _degree_group(d: pd.Series) -> pd.Series:
    d = d.fillna("")
    out = pd.Series("Other", index=d.index)
    out[d.str.contains(r"Master|M\.Tech|M\.Sc|M\.B\.A|M\.Des|M\.Phil|Diploma|P\.G\.", case=False)] = "PG"
    out[d.str.contains(r"Bachelor|B\.Tech|B\. Tech|Dual Degree|Integrated|B\.Sc|B\.S\.", case=False)] = "UG"
    out[d.str.contains(r"Ph\.?D|D\.Phil", case=False) & ~d.str.contains("Dual", case=False)] = "PhD"
    out[d.eq("")] = "Unknown"
    return out


def _hostel(h: pd.Series) -> pd.Series:
    n = h.fillna("").str.extract(r"Hostel\s*(\d+)", expand=False)
    out = ("H" + n).where(n.notna(), "Other/unknown")
    out[h.fillna("").str.contains("Tansa", case=False)] = "Tansa"
    return out


EUROPE = {"Germany", "France", "Netherlands", "Switzerland", "Sweden", "Ireland", "Italy", "Spain",
          "Belgium", "Denmark", "Norway", "Finland", "Austria", "Poland", "Luxembourg", "Portugal"}


def _country_group(c: pd.Series) -> pd.Series:
    c = c.fillna("")
    named = {"India": "India", "United States": "United States", "United Kingdom": "United Kingdom",
             "Canada": "Canada", "Singapore": "Singapore", "United Arab Emirates": "UAE",
             "Australia": "Australia"}
    out = c.map(named)
    out = out.where(out.notna(), np.where(c.isin(EUROPE), "Europe", np.where(c.eq(""), "Unknown", "Other abroad")))
    return out.astype(str)


def _metro(city: pd.Series, country_group: pd.Series) -> pd.Series:
    city = city.fillna("").str.lower()
    out = pd.Series(np.where(country_group.eq("India"), "Other India", "Abroad/unknown"), index=city.index)
    for name, rx in C.METROS.items():
        out[country_group.eq("India") & city.str.contains(rx, regex=True)] = name
    return out


def _size_min(s: pd.Series) -> pd.Series:
    """'1001-5000 employees' -> 1001; '10001+ employees' -> 10001; 'Myself Only' -> 1."""
    s = s.fillna("")
    n = s.str.extract(r"(\d[\d,]*)", expand=False).str.replace(",", "").astype(float)
    n[s.str.contains("Myself", case=False)] = 1
    return n


def _top_n(s: pd.Series, n: int = C.TOP_N_CATEGORIES, other: str = "Other") -> pd.Series:
    keep = s.value_counts().head(n).index
    return s.where(s.isin(keep) | s.isna(), other)


def _smoothed_rate(key: pd.Series, gave: pd.Series, prior: float) -> pd.Series:
    """Peer giving rate for each row's group, shrunk towards the overall rate."""
    base = gave.mean()
    g = pd.DataFrame({"k": key, "y": gave}).groupby("k")["y"].agg(["sum", "count"])
    rate = (g["sum"] + prior * base) / (g["count"] + prior)
    return key.map(rate).fillna(base).astype(float)


# ---- main builder ------------------------------------------------------------------------

def build_features(src: Sources, as_of: date, population: str = "non_donors",
                   current: bool = True) -> pd.DataFrame:
    """One row per alum, features as of `as_of`.

    population: "non_donors" = alumni who had graduated by T and not given before T (the
                scoring / training population); "all" = every alum who had graduated by T (used
                by the leakage check).
    current:    include the current-state (Model C) sources.
    """
    T = pd.Timestamp(as_of)
    al = src.alumni.copy()

    # --- school: first IITB degree defines the batch
    sc = src.school.dropna(subset=["class_of"]).sort_values(["constituent_id", "class_of"])
    first = sc.groupby("constituent_id").first()
    al = al.join(first[["class_of", "degree", "department", "hostel_raw"]], how="left")
    al["n_iitb_degrees"] = sc.groupby("constituent_id").size().reindex(al.index).fillna(0)
    # Graduated in a calendar year before the snapshot. Gifts made in the graduation year are
    # almost all graduating-class gifts (a separate programme), so new graduates are left out.
    al = al[al["class_of"].notna() & (al["class_of"] <= T.year - C.MIN_YEARS_OUT) & (al["class_of"] >= 1950)]

    # --- giving before T
    fg = first_gift_dates(src)
    gave_before = al.index.to_series().map(fg).lt(T).fillna(False).astype(bool)
    al["gave_before"] = gave_before

    f = pd.DataFrame(index=al.index)
    f["lookup_id"] = al["lookup_id"]
    f["class_of"] = al["class_of"].astype(int)
    f["yrs_since_grad"] = T.year - al["class_of"]
    dist = np.min([np.abs(f["yrs_since_grad"] - r) for r in C.REUNION_YEARS], axis=0)
    f["reunion_window"] = dist <= C.REUNION_HALF_WIDTH
    f["degree_group"] = _degree_group(al["degree"])
    f["n_iitb_degrees"] = al["n_iitb_degrees"]
    f["department"] = _top_n(al["department"]).fillna("Unknown")
    f["hostel"] = _hostel(al["hostel_raw"])

    # peer giving rates (gifts before T only; the population's own rows are non-donors at T)
    y = gave_before.astype(float)
    f["batch_give_rate"] = _smoothed_rate(f["class_of"], y, C.SMOOTHING_PRIOR)
    f["hostel_give_rate"] = _smoothed_rate(f["hostel"], y, C.SMOOTHING_PRIOR)
    f["batch_hostel_give_rate"] = _smoothed_rate(f["class_of"].astype(str) + "|" + f["hostel"], y, C.SMOOTHING_PRIOR)
    f["dept_give_rate"] = _smoothed_rate(f["department"], y, C.SMOOTHING_PRIOR)
    # same rates over the last PEER_WINDOW_YEARS only (v2)
    lo = T - pd.DateOffset(years=C.PEER_WINDOW_YEARS)
    fgd = al.index.to_series().map(fg)
    y5 = (fgd.ge(lo) & fgd.lt(T)).astype(float)
    f["batch_give_rate_5y"] = _smoothed_rate(f["class_of"], y5, C.SMOOTHING_PRIOR)
    f["hostel_give_rate_5y"] = _smoothed_rate(f["hostel"], y5, C.SMOOTHING_PRIOR)
    f["batch_hostel_give_rate_5y"] = _smoothed_rate(f["class_of"].astype(str) + "|" + f["hostel"], y5, C.SMOOTHING_PRIOR)
    f["dept_give_rate_5y"] = _smoothed_rate(f["department"], y5, C.SMOOTHING_PRIOR)

    f["life_member"] = al["life_member"].astype(bool)

    act = src.actions[src.actions["action_date"] < T].groupby("constituent_id").size()
    f["drf_contacts"] = f.index.to_series().map(act).fillna(0)

    cg = _country_group(al["address_country"])
    f["country_group"] = cg
    f["india_metro"] = _metro(al["address_city"], cg)

    ab = src.almabase.reindex(f.index)
    reg = ab["registration_date"]
    f["portal_registered"] = reg.lt(T).fillna(False).astype(bool)
    f["yrs_on_portal"] = ((T - reg).dt.days / 365.25).where(reg < T, 0.0).fillna(0.0)

    # birth year, imputed from the median graduation age for the degree group where missing
    by = al["birthdate_y"]
    grad_age = (al["class_of"] - by).groupby(f["degree_group"]).median()
    f["birth_year"] = by.fillna(al["class_of"] - f["degree_group"].map(grad_age))
    f["birth_year_imputed"] = by.isna()

    if src.prominent is not None:
        f = f.join(research_features(src.prominent, f.index))

    if current:
        ev = ab["events"].map(lambda e: e if isinstance(e, list) else [])
        f["events_n"] = ev.map(len)
        f["reunion_events_n"] = ev.map(lambda e: int(pd.Series(e, dtype=str).str.contains(
            C.REUNION_EVENT_REGEX, case=False, regex=True).sum()))
        ch = ab["chapter"].astype("string").str.strip()
        f["chapter_member"] = ch.notna() & ~ch.isin(["", "NaN", "None", "nan"])
        f["chapter_member"] = f["chapter_member"].fillna(False).astype(bool)
        f["profile_completion"] = pd.to_numeric(ab["profile_completion"], errors="coerce")

        start, end = netcore_window(as_of, src)
        nc = src.netcore(start, end).reindex(f.index)
        f["nc_on_list"] = nc["n_sent"].fillna(0) > 0
        f["nc_sent"] = nc["n_sent"].fillna(0)
        f["nc_clicked"] = nc["n_clicked"].fillna(0)
        f["nc_click_rate"] = (nc["n_clicked"] / nc["n_sent"]).where(f["nc_on_list"])
        f["nc_unsub"] = nc["n_unsub"].fillna(0) > 0
        f["nc_hard_bounce"] = nc["n_hard_bounce"].fillna(0) > 0

        la = src.live_alumni.reindex(f.index)
        f["la_has_profile"] = la["la_id"].notna()
        sal = pd.to_numeric(la["salary_max_usd"], errors="coerce")
        f["la_log_salary"] = np.log10(sal.where(sal > 0))
        f["la_title_senior"] = la["title_senior"].fillna(False).astype(bool)
        f["la_company_size"] = _size_min(la["company_size"])
        ct = la["company_type"].replace({"Non Profit": "Nonprofit", "Educational Institution": "Educational",
                                         "Self-Owned": "Self-employed", "Self Owned": "Self-employed",
                                         "Self-Employed": "Self-employed", "Self Employed": "Self-employed",
                                         "Sole Proprietorship": "Self-employed"})
        f["la_company_type"] = ct
        f["la_industry"] = _top_n(la["industry"])
        # Live Alumni fills the RE address gap for country (current data, Model C only)
        la_cg = _country_group(la["la_country"])
        fill = f["country_group"].eq("Unknown") & la_cg.ne("Unknown")
        f.loc[fill, "country_group"] = la_cg[fill]

    f["gave_before"] = gave_before
    if population == "non_donors":
        f = f[~f["gave_before"]]
    return f


def research_features(pc: pd.DataFrame, idx: pd.Index) -> pd.DataFrame:
    """Prominent Companies 2026 signals. Someone not in the research gets 'Not in research'
    (categories), False (flags) or blank (numbers); nothing is imputed."""
    from .prominent import log_comp
    r = pc.reindex(idx)
    inr = r["pc_seniority_band"].notna()
    out = pd.DataFrame(index=idx)
    out["pc_in_research"] = inr
    tier = r["pc_company_tier"].map({1.0: "Tier 1 watchlist", 2.0: "Tier 2 watchlist"})
    out["pc_company_tier"] = tier.where(tier.notna(), np.where(inr, "Not on watchlist", "Not in research"))
    cat = r["pc_category"].astype(object)
    out["pc_category"] = cat.where(cat.notna(), np.where(inr, "Not on watchlist", "Not in research"))
    sen = r["pc_seniority_band"].astype(object)
    out["pc_seniority_band"] = sen.where(inr, "Not in research")
    out["pc_founder"] = (r["pc_founder"].fillna(False).astype(bool) | r["pc_stealth"].fillna(False).astype(bool))
    out["pc_investor"] = r["pc_investor"].fillna(False).astype(bool)
    out["pc_tenure_yrs"] = pd.to_numeric(r["pc_tenure_yrs"], errors="coerce")
    out["pc_log_comp"] = log_comp(r["pc_comp_usd"])
    out["pc_match_method"] = r["pc_match_method"]          # not a feature: for the leakage split
    return out


# ---- labels ------------------------------------------------------------------------------

def labels(src: Sources, index: pd.Index, start: date, end: date) -> pd.DataFrame:
    """Targets for alumni in `index` (non-donors at `start`), over the window [start, end).

    gave      : first counting gift in the window.
    major_1l  : first gift in the window, and non-reunion gifts in the window total >= Rs 1 lakh.
    major_10l : same at Rs 10 lakh.
    """
    S, E = pd.Timestamp(start), pd.Timestamp(end)
    g = src.gifts[(src.gifts["gift_date"] >= S) & (src.gifts["gift_date"] < E)
                  & src.gifts["constituent_id"].isin(index)]
    out = pd.DataFrame(index=index)
    out["gave"] = index.isin(g["constituent_id"].unique())
    nonreu = g[~is_reunion_campaign(g["campaign"])].groupby("constituent_id")["amount"].sum()
    tot = index.to_series().map(nonreu).fillna(0)
    for name, thr in C.MAJOR_THRESHOLDS.items():
        out[name] = tot >= thr
    first = g.sort_values("gift_date").drop_duplicates("constituent_id").set_index("constituent_id")
    out["first_gift"] = index.to_series().map(first["gift_date"])
    out["first_gift_kind"] = np.where(
        index.to_series().map(is_reunion_campaign(first["campaign"])).fillna(False).astype(bool),
        "reunion / batch legacy", "other cause")
    out.loc[~out["gave"], "first_gift_kind"] = None
    return out


# ---- capacity inputs (whole career; never a propensity feature) -------------------------

def capacity_inputs(src: Sources, feats: pd.DataFrame) -> pd.DataFrame:
    idx = feats.index
    la = src.live_alumni.reindex(idx)
    ab = src.almabase.reindex(idx)
    rel = src.relationships
    emp = rel[(rel["type"] == "Employer") & rel["constituent_id"].isin(idx)]

    titles = [ab[f"title_{i}"] for i in range(1, 6)]
    ab_titles = pd.concat(titles, axis=1).fillna("").astype(str).agg(" | ".join, axis=1)
    re_titles = emp.groupby("constituent_id")["position"].apply(
        lambda s: " | ".join(s.dropna().astype(str))).reindex(idx).fillna("")
    past = (ab_titles + " | " + re_titles).str.lower()
    now = la["title"].fillna("").astype(str).str.lower()

    starts = pd.concat([pd.to_numeric(ab[f"start_{i}"], errors="coerce") for i in range(1, 6)]
                       + [pd.to_numeric(la["job_start_y"], errors="coerce")], axis=1)
    re_start = emp.groupby("constituent_id")["start_y"].min().reindex(idx)
    first_job = pd.concat([starts, re_start], axis=1).min(axis=1)

    out = pd.DataFrame(index=idx)
    out["salary_max_usd"] = pd.to_numeric(la["salary_max_usd"], errors="coerce")
    # purchasing-power adjustment: where they work (Live Alumni), else where they live (RE)
    out["salary_country"] = la["la_country"].where(la["la_country"].notna(),
                                                   src.alumni["address_country"].reindex(idx))
    out["salary_source"] = np.where(out["salary_max_usd"].notna(), "Live Alumni", None)
    out["senior_now"] = la["title_senior"].fillna(False).astype(bool) | now.str.contains(C.SENIOR_TITLE_REGEX, regex=True)
    out["senior_ever"] = past.str.contains(C.SENIOR_TITLE_REGEX, regex=True)
    out["founder_ever"] = (past + " " + now).str.contains(C.FOUNDER_REGEX, regex=True)
    out["company_size_min"] = _size_min(la["company_size"])
    if src.prominent is not None:
        # v2: the research's compensation estimate (role x company x location benchmark) fills a
        # missing Live Alumni salary; its seniority band and founder flag add to the title rules.
        pc = src.prominent.reindex(idx)
        fill = out["salary_max_usd"].isna() & pc["pc_comp_usd"].notna()
        out.loc[fill, "salary_max_usd"] = pc.loc[fill, "pc_comp_usd"].astype(float)
        out.loc[fill, "salary_source"] = "Prominent Companies estimate"
        out["salary_country"] = out["salary_country"].where(out["salary_country"].notna(), pc["pc_country"])
        out["senior_now"] |= pc["pc_seniority_band"].isin(["Owner / CXO / Partner", "VP / Director / Head"])
        out["founder_ever"] |= pc["pc_founder"].fillna(False).astype(bool)
        out["company_size_min"] = out["company_size_min"].fillna(_size_min(pc["pc_company_size"]))
        out["has_job_data"] = pc["pc_seniority_band"].notna()
    out["salary_ppp_usd"] = out["salary_max_usd"] / out["salary_country"].map(ppp_ratio)
    out["yrs_since_grad"] = feats["yrs_since_grad"]
    out["career_years"] = (pd.Timestamp.today().year - first_job).where(first_job > 1940)
    out["has_job_data"] = (la["la_id"].notna() | past.str.strip(" |").ne("")
                           | out.get("has_job_data", pd.Series(False, index=idx)).fillna(False).astype(bool))
    return out
