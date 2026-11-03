"""
IITB alumni donor propensity engine - version 3

Reads raw exports (Raiser's Edge, Almabase, email platform), audits them, back-tests two
explainable models, then scores every living alum.

  python donor_model.py --check    audit the input files only (fast, no training)
  python donor_model.py            audit, back-test, train and score

Settings and column names : config.json
Inputs                    : the data folder named in config.json (CSV or Excel)
Outputs                   : the output folder - data_audit.csv, model_report.txt,
                            scored_alumni.csv, fairness_check.csv
Needs                     : pip install pandas scikit-learn openpyxl
"""
import argparse
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegressionCV
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

warnings.filterwarnings("ignore", category=FutureWarning)   # scikit-learn API-change notices
HERE = Path(__file__).parent
UNKNOWN = {"", "unknown", "n/a", "na", "-", "none", "nan", "null", "nat"}
MILESTONES = (10, 20, 25, 30, 40, 50)
REQUIRED = {"alumni": ["alumni_id", "class_year"], "gifts": ["alumni_id", "gift_date", "amount_inr"],
            "events": ["alumni_id", "event_date"], "asks": ["alumni_id", "ask_date"],
            "email": ["alumni_id", "period_end_date", "sent"]}
YN_COLUMNS = ["life_member", "founder_or_owner", "investor", "email_engaged", "phone_available",
              "linkedin_available", "portal_registered", "batch_leader", "chapter_member",
              "mentoring_preference", "assigned_fundraiser", "do_not_solicit", "deceased"]
FILTERS = {"do_not_solicit", "deceased", "life_member_since"}
report = []


def log(text=""):
    print(text)
    report.append(str(text))


def months(n):
    return pd.DateOffset(months=int(n))


# =============================================================== loading and cleaning
def read_table(path):
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path, dtype=str).fillna("")
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def to_yn(s):
    v = s.astype(str).str.strip().str.lower()
    return np.where(v.isin(["y", "yes", "true", "1"]), "Y", np.where(v.isin(["n", "no", "false", "0"]), "N", ""))


def to_num(s):
    return pd.to_numeric(s.astype(str).str.replace(r"[^\d.\-]", "", regex=True), errors="coerce")


def load(cfg, base):
    folder = base / cfg["data_folder"]
    T = {}
    for key, fname in cfg["files"].items():
        path = folder / fname
        if not path.exists():
            if key in ("alumni", "gifts"):
                raise SystemExit(f"Required file missing: {path}")
            log(f"Optional file not found, skipping its features: {fname}")
            continue
        df = read_table(path)
        mapping = {k: v for k, v in cfg["column_names"].get(key, {}).items() if not k.startswith("_")}
        df = df.rename(columns={v: k for k, v in mapping.items() if v in df.columns and v != k})
        missing = [c for c in REQUIRED[key] if c not in df.columns]
        if missing:
            raise SystemExit(f"{fname} lacks required column(s) {missing}. Fix column_names in config.json.")
        T[key] = df.apply(lambda s: s.astype(str).str.strip())

    a = T["alumni"]
    before = len(a)
    a = a.drop_duplicates("alumni_id")
    if len(a) < before:
        log(f"Removed {before - len(a):,} duplicate alumni IDs.")
    for c in YN_COLUMNS:
        if c in a:
            a[c] = to_yn(a[c])
    if "deceased" in a:
        a = a[a["deceased"] != "Y"]
    a["class_year"] = to_num(a["class_year"])
    a = a[a["class_year"].between(1950, 2100)]
    for c in ["birth_year", "profile_completion"]:
        if c in a:
            a[c] = to_num(a[c])
    for c in ["life_member_since", "portal_last_login", "profile_last_updated"]:
        if c in a:
            a[c] = pd.to_datetime(a[c], errors="coerce", dayfirst=False)
    T["alumni"] = a.reset_index(drop=True)
    ids = set(a["alumni_id"])

    g = T["gifts"]
    g["gift_date"] = pd.to_datetime(g["gift_date"], errors="coerce")
    g["amount_inr"] = to_num(g["amount_inr"])
    excl = {x.lower() for x in cfg.get("exclude_gift_types", [])}
    if "gift_type" in g and excl:
        drop = g["gift_type"].str.lower().isin(excl)
        if drop.any():
            log(f"Ignoring {drop.sum():,} gifts of excluded types: {', '.join(sorted(excl))}.")
        g = g[~drop]
    if "is_reunion_campaign" in g:
        g["is_reunion_campaign"] = to_yn(g["is_reunion_campaign"]) == "Y"
    else:
        g["is_reunion_campaign"] = g.get("campaign", pd.Series("", index=g.index)).str.contains(
            "reunion|jubilee", case=False, regex=True)
    if "purpose_l1" not in g:
        g["purpose_l1"] = ""
    bad = g["gift_date"].isna() | ~(g["amount_inr"] > 0)
    unmatched = ~g["alumni_id"].isin(ids)
    log(f"Gifts: {len(g):,} rows; dropped {bad.sum():,} with no date or amount and "
        f"{(unmatched & ~bad).sum():,} whose alumni_id is not in the alumni file.")
    T["gifts"] = g[~bad & ~unmatched].copy()

    if "events" in T:
        e = T["events"]
        e["event_date"] = pd.to_datetime(e["event_date"], errors="coerce")
        e["attended"] = ~e.get("status", pd.Series("attended", index=e.index)).str.lower().str.contains("regist")
        e["is_reunion"] = e.get("event_name", pd.Series("", index=e.index)).str.contains("reunion|jubilee", case=False)
        T["events"] = e[e["event_date"].notna() & e["alumni_id"].isin(ids)].copy()
    if "asks" in T:
        k = T["asks"]
        k["ask_date"] = pd.to_datetime(k["ask_date"], errors="coerce")
        ch = k.get("channel", pd.Series("", index=k.index)).str.lower()
        k["kind"] = np.select([ch.str.contains("phon|call"), ch.str.contains("meet|visit"),
                               ch.str.contains("mail|appeal|letter")], ["phone", "meeting", "appeal"], "other")
        k["reached"] = to_yn(k["reached"]) == "Y" if "reached" in k else False
        T["asks"] = k[k["ask_date"].notna() & k["alumni_id"].isin(ids)].copy()
    if "email" in T:
        m = T["email"]
        m["period_end_date"] = pd.to_datetime(m["period_end_date"], errors="coerce")
        for c in ["sent", "opened", "clicked"]:
            m[c] = to_num(m[c]) if c in m else 0.0
        T["email"] = m[m["period_end_date"].notna() & m["alumni_id"].isin(ids)].fillna(0).copy()
    return T


def data_end_date(T, cfg):
    if cfg.get("data_end_date"):
        return pd.Timestamp(cfg["data_end_date"])
    ends = [T["gifts"]["gift_date"].max()]
    for key, col in [("events", "event_date"), ("asks", "ask_date"), ("email", "period_end_date")]:
        if key in T and len(T[key]):
            ends.append(T[key][col].max())
    return min(max(ends), pd.Timestamp.today().normalize())


# =============================================================== data audit
def is_known(s):
    if pd.api.types.is_datetime64_any_dtype(s) or pd.api.types.is_numeric_dtype(s):
        return s.notna()
    return ~s.astype(str).str.strip().str.lower().isin(UNKNOWN)


def audit(T, cfg):
    a = T["alumni"]
    donor = a["alumni_id"].isin(T["gifts"]["alumni_id"]).to_numpy()
    A = cfg["audit"]
    static, current, never = set(cfg["static_columns"]), set(cfg["current_state_columns"]), set(cfg["never_use_columns"])
    activity = set(cfg.get("activity_columns", []))
    lm_dated = ("life_member_since" in a and "life_member" in a
                and a.loc[a["life_member"] == "Y", "life_member_since"].notna().mean() >= 0.5)
    rows = []
    for c in a.columns:
        if c == "alumni_id":
            continue
        k = is_known(a[c]).to_numpy()
        cov, cd, cn = k.mean(), k[donor].mean(), k[~donor].mean()
        ratio = cd / cn if cn > 0 else np.inf
        yes_d = yes_n = np.nan
        if c in YN_COLUMNS:
            yes_d, yes_n = (a[c][donor] == "Y").mean(), (a[c][~donor] == "Y").mean()
        if c in never:
            role = "Not used (never_use_columns)"
        elif c in activity:
            role = "Card only: current activity value, would leak in the back-test"
        elif c in FILTERS:
            role = "Filter or helper, not an input"
        elif c == "class_year":
            role = "Core (static fact)"
        elif c == "life_member" and lm_dated:
            role = "Core (dated history via life_member_since)"
        elif c not in static | current:
            role = "Not used (not listed in config)"
        elif cov < A["min_coverage"]:
            role = f"Pitch only (under {A['min_coverage']:.0%} filled)"
        elif c in current and ratio > A["max_donor_coverage_ratio"]:
            role = "Excluded: filled far more often for donors (would leak)"
        elif cov < A["missing_flag_below"]:
            role = "Input with missing flag" + (" (static)" if c in static else " (current value)")
        else:
            role = "Core" + (" (static fact)" if c in static else " (current value)")
        rows.append({"source": "alumni", "parameter": c, "filled_all": cov, "filled_donors": cd,
                     "filled_non_donors": cn, "donor_vs_non_donor_ratio": ratio,
                     "share_Y_donors": yes_d, "share_Y_non_donors": yes_n, "role": role})
    for key, label in [("gifts", "Giving history and outcome (dated)"), ("events", "Dated input (safe for back-test)"),
                       ("asks", "Dated input (safe for back-test)"), ("email", "Dated input (safe for back-test)")]:
        if key in T:
            k = a["alumni_id"].isin(T[key]["alumni_id"]).to_numpy()
            rows.append({"source": key, "parameter": f"has any {key} record", "filled_all": k.mean(),
                         "filled_donors": k[donor].mean(), "filled_non_donors": k[~donor].mean(),
                         "donor_vs_non_donor_ratio": np.nan if key == "gifts" else k[donor].mean() / max(k[~donor].mean(), 1e-9),
                         "share_Y_donors": np.nan, "share_Y_non_donors": np.nan, "role": label})
    return pd.DataFrame(rows)


def usable_current(aud):
    ok = aud["role"].str.startswith(("Core (current", "Input with missing flag (current"))
    return set(aud.loc[ok & (aud["source"] == "alumni"), "parameter"])


# =============================================================== features as of a snapshot
LABELS = {
    "years_since_graduation": "years since graduation", "in_25_29_year_band": "25-29 years after graduation",
    "reunion_in_window": "milestone reunion ahead", "years_to_next_milestone": "years to next reunion",
    "degree": "degree", "department": "department", "hostel": "hostel", "age": "age",
    "ever_donated": "has given before", "lifetime_giving_inr": "lifetime giving", "number_of_gifts": "number of gifts",
    "months_since_last_gift": "months since last gift", "years_since_first_gift": "years since first gift",
    "largest_gift_inr": "largest gift", "distinct_purposes": "causes supported", "reunion_campaign_gifts": "reunion gifts",
    "giving_1y_ago_inr": "giving, last 12 months", "giving_2y_ago_inr": "giving, 1-2 years ago",
    "giving_3y_ago_inr": "giving, 2-3 years ago", "giving_4y_ago_inr": "giving, 3-4 years ago",
    "giving_5y_ago_inr": "giving, 4-5 years ago", "gave_last_12m": "gave in last 12 months",
    "giving_years_last_5": "years with a gift (of last 5)", "giving_trend_5y": "giving trend",
    "upgrade_signal": "upgrade in last 12 months", "gave_at_last_milestone": "gave at last reunion",
    "top_past_purpose": "past cause", "batch_donor_rate": "batch-mates who give",
    "batch_recent_rate": "batch-mates giving recently", "hostel_donor_rate": "hostel-mates who give",
    "hostel_batch_donors": "hostel+batch friends who give", "life_member": "Life Member",
    "events_attended_3y": "events attended, 3 yrs", "events_registered_3y": "events registered, 3 yrs",
    "events_attended_ever": "events attended", "months_since_last_event": "months since last event",
    "reunions_attended": "reunions attended", "asks_3y": "asks received, 3 yrs", "email_appeals_3y": "email appeals, 3 yrs",
    "phonathon_attempts_3y": "phonathon calls, 3 yrs", "phonathon_reached_3y": "phonathon conversations, 3 yrs",
    "meetings_3y": "meetings, 3 yrs", "ever_asked": "has been asked before", "months_since_last_ask": "months since last ask",
    "emails_sent_12m": "emails sent, 12 months", "email_open_rate_12m": "email open rate",
    "email_click_rate_12m": "email click rate", "abroad": "lives abroad", "country_group": "country",
    "city_tier": "city", "employer_known": "employer on file", "job_title_known": "job title on file",
    "sector": "sector", "seniority": "seniority", "founder_or_owner": "founder or owner", "investor": "investor",
    "email_status": "email status", "email_engaged": "engages with email", "phone_available": "phone on file",
    "linkedin_available": "LinkedIn on file", "portal_registered": "on alumni portal",
    "days_since_portal_login": "days since portal login", "days_since_profile_update": "days since profile update",
    "profile_completion": "profile completion", "batch_leader": "batch leader", "chapter_member": "chapter member",
    "mentoring_preference": "open to mentoring", "birth_year_known": "birth year on file",
}
AMOUNTS = ["lifetime_giving_inr", "largest_gift_inr"] + [f"giving_{k}y_ago_inr" for k in range(1, 6)]
PROFILE_FEATURES = {   # current-state column -> features derived from it
    "country": ["abroad", "country_group"], "city_tier": ["city_tier"], "employer": ["employer_known"],
    "job_title": ["job_title_known"], "sector": ["sector"], "seniority": ["seniority"],
    "founder_or_owner": ["founder_or_owner"], "investor": ["investor"], "email_status": ["email_status"],
    "email_engaged": ["email_engaged"], "phone_available": ["phone_available"],
    "linkedin_available": ["linkedin_available"], "portal_registered": ["portal_registered"],
    "portal_last_login": ["days_since_portal_login"], "profile_last_updated": ["days_since_profile_update"],
    "profile_completion": ["profile_completion"], "batch_leader": ["batch_leader"],
    "chapter_member": ["chapter_member"], "mentoring_preference": ["mentoring_preference"],
    "birth_year": ["birth_year_known"],
}


def loo_rate(flag, groups):
    s = pd.Series(flag.astype(float))
    tot = s.groupby(groups).transform("sum").to_numpy()
    cnt = s.groupby(groups).transform("count").to_numpy()
    return np.where(cnt > 1, (tot - s.to_numpy()) / np.maximum(cnt - 1, 1), np.nan)


def blank(s):
    return s.where(is_known(s), np.nan)


def build(T, S, cfg, data_end, profile_cols):
    """One row per alum who had graduated before snapshot S, using only what was known at S
    (plus the current-state columns allowed in profile_cols)."""
    a = T["alumni"]
    a = a[a["class_year"] < S.year].reset_index(drop=True)
    ids = a["alumni_id"]
    f = pd.DataFrame({"alumni_id": ids})
    W = cfg["window_months"]
    ysg = S.year - a["class_year"]
    f["years_since_graduation"] = ysg
    f["in_25_29_year_band"] = ysg.between(25, 29).astype(int)
    end = S + months(W)
    years_in = [y for y in range(S.year, end.year + 1) if S < pd.Timestamp(f"{y}-12-15") <= end]
    lab = pd.Series("No milestone", index=a.index)
    for y in years_in:
        m = y - a["class_year"]
        lab = np.where((lab == "No milestone") & (m == 25), "Silver Jubilee (25)",
                       np.where((lab == "No milestone") & (m == 50), "Golden Jubilee (50)",
                                np.where((lab == "No milestone") & m.isin([10, 20, 30, 40]), "Other milestone", lab)))
    f["reunion_in_window"] = lab
    nxt = np.full(len(a), 99)
    for m in MILESTONES:
        d = (a["class_year"] + m - S.year).to_numpy()
        nxt = np.where((d >= 0) & (d < nxt), d, nxt)
    f["years_to_next_milestone"] = nxt
    for c in ["degree", "department", "hostel"]:
        if c in a:
            f[c] = blank(a[c]).to_numpy()
    for c in cfg["static_columns"]:                        # any other static facts listed in config.json
        if c in a and c not in ("class_year", "degree", "department", "hostel", "birth_year"):
            v = a[c].astype(str).str.strip()
            f[c] = (v == "Y").astype(int).to_numpy() if set(v.unique()) <= {"Y", "N", ""} else blank(a[c]).to_numpy()
    if "birth_year" in a:
        gap = a["class_year"] - a["birth_year"]
        med = gap.groupby(a.get("degree", pd.Series("", index=a.index))).transform("median").fillna(gap.median())
        f["age"] = (S.year - a["birth_year"].fillna(a["class_year"] - med)).to_numpy()
    else:
        f["age"] = (ysg + 22).to_numpy()

    # ---- giving before S
    g = T["gifts"][T["gifts"]["gift_date"] < S]
    gb = g.groupby("alumni_id")
    agg = pd.DataFrame({"lifetime": gb["amount_inr"].sum(), "n": gb.size(), "first": gb["gift_date"].min(),
                        "last": gb["gift_date"].max(), "largest": gb["amount_inr"].max(),
                        "reunion": gb["is_reunion_campaign"].sum()}).reindex(ids)
    classified = g[is_known(g["purpose_l1"]) & ~g["purpose_l1"].str.lower().isin(["standalone", "unclassified", "other"])]
    agg["purposes"] = classified.groupby("alumni_id")["purpose_l1"].nunique().reindex(ids)
    top = classified.groupby("alumni_id")["purpose_l1"].agg(lambda s: s.value_counts().index[0]).reindex(ids)
    ever = agg["n"].fillna(0).to_numpy() > 0
    f["ever_donated"] = ever.astype(int)
    f["lifetime_giving_inr"] = agg["lifetime"].fillna(0).to_numpy()
    f["number_of_gifts"] = agg["n"].fillna(0).to_numpy()
    f["months_since_last_gift"] = ((S - agg["last"]).dt.days / 30.44).to_numpy()
    f["years_since_first_gift"] = ((S - agg["first"]).dt.days / 365.25).to_numpy()
    f["largest_gift_inr"] = agg["largest"].fillna(0).to_numpy()
    f["distinct_purposes"] = agg["purposes"].fillna(0).to_numpy()
    f["reunion_campaign_gifts"] = agg["reunion"].fillna(0).to_numpy()
    bands = []
    for k in range(1, 6):
        lo, hi = S - months(12 * k), S - months(12 * (k - 1))
        b = g[(g["gift_date"] >= lo) & (g["gift_date"] < hi)].groupby("alumni_id")["amount_inr"].sum().reindex(ids).fillna(0)
        f[f"giving_{k}y_ago_inr"] = b.to_numpy()
        bands.append(np.log1p(b.to_numpy()))
    lb = np.column_stack(bands)                              # column 0 = last 12 months
    x = -np.arange(5.0) - (-np.arange(5.0)).mean()
    f["gave_last_12m"] = (lb[:, 0] > 0).astype(int)
    f["giving_years_last_5"] = (lb > 0).sum(axis=1)
    f["giving_trend_5y"] = ((lb - lb.mean(axis=1, keepdims=True)) * x).sum(axis=1) / (x ** 2).sum()
    f["upgrade_signal"] = lb[:, 0] - np.log1p(np.expm1(lb[:, 1:]).mean(axis=1))
    last_ms = np.full(len(a), -1)
    for m in MILESTONES:
        yr = (a["class_year"] + m).to_numpy()
        last_ms = np.where((yr < S.year) & (yr > last_ms), yr, last_ms)
    gy = g.assign(y=g["gift_date"].dt.year)[["alumni_id", "y"]].drop_duplicates()
    pairs = set(zip(gy["alumni_id"], gy["y"]))
    f["gave_at_last_milestone"] = np.where(
        last_ms < 0, "No reunion yet",
        np.where([(i, y) in pairs or (i, y + 1) in pairs for i, y in zip(ids, last_ms)], "Y", "N"))
    f["top_past_purpose"] = np.where(top.notna(), top, np.where(ever, "Unclassified", "Not a donor"))

    # ---- peers before S
    recent = f["gave_last_12m"].to_numpy()
    f["batch_donor_rate"] = loo_rate(ever, a["class_year"])
    f["batch_recent_rate"] = loo_rate(recent, a["class_year"])
    if "hostel" in a:
        h = blank(a["hostel"]).fillna("Unknown")
        f["hostel_donor_rate"] = np.where(h == "Unknown", np.nan, loo_rate(ever, h))
        hb = pd.Series(ever.astype(int)).groupby([h, a["class_year"]]).transform("sum").to_numpy() - ever
        f["hostel_batch_donors"] = np.where(h == "Unknown", np.nan, hb)

    # ---- Life Member: dated history when most members have a start date, otherwise a current value
    if "life_member" in a:
        lm = a["life_member"] == "Y"
        dated = "life_member_since" in a and a.loc[lm, "life_member_since"].notna().mean() >= 0.5
        if dated:
            since = a["life_member_since"]
            f["life_member"] = (lm & (since.isna() | (since < S))).astype(int).to_numpy()
        elif "life_member" in profile_cols:
            f["life_member"] = lm.astype(int).to_numpy()

    # ---- events, asks, email before S
    s3 = S - months(36)
    if "events" in T:
        e = T["events"][T["events"]["event_date"] < S]
        att = e[e["attended"]]
        f["events_registered_3y"] = e[e["event_date"] >= s3].groupby("alumni_id").size().reindex(ids).fillna(0).to_numpy()
        f["events_attended_3y"] = att[att["event_date"] >= s3].groupby("alumni_id").size().reindex(ids).fillna(0).to_numpy()
        f["events_attended_ever"] = att.groupby("alumni_id").size().reindex(ids).fillna(0).to_numpy()
        f["months_since_last_event"] = ((S - att.groupby("alumni_id")["event_date"].max().reindex(ids)).dt.days / 30.44).to_numpy()
        f["reunions_attended"] = att[att["is_reunion"]].groupby("alumni_id").size().reindex(ids).fillna(0).to_numpy()
    if "asks" in T:
        k = T["asks"][T["asks"]["ask_date"] < S]
        k3 = k[k["ask_date"] >= s3]
        cnt = lambda d: d.groupby("alumni_id").size().reindex(ids).fillna(0).to_numpy()
        f["asks_3y"] = cnt(k3)
        f["email_appeals_3y"] = cnt(k3[k3["kind"] == "appeal"])
        f["phonathon_attempts_3y"] = cnt(k3[k3["kind"] == "phone"])
        f["phonathon_reached_3y"] = cnt(k3[(k3["kind"] == "phone") & k3["reached"]])
        f["meetings_3y"] = cnt(k3[k3["kind"] == "meeting"])
        f["ever_asked"] = (cnt(k) > 0).astype(int)
        f["months_since_last_ask"] = ((S - k.groupby("alumni_id")["ask_date"].max().reindex(ids)).dt.days / 30.44).to_numpy()
    if "email" in T:
        m = T["email"]
        m = m[(m["period_end_date"] < S) & (m["period_end_date"] >= S - months(12))].groupby("alumni_id")[["sent", "opened", "clicked"]].sum().reindex(ids)
        f["emails_sent_12m"] = m["sent"].fillna(0).to_numpy()
        f["email_open_rate_12m"] = (m["opened"] / m["sent"].where(m["sent"] > 0)).to_numpy()
        f["email_click_rate_12m"] = (m["clicked"] / m["sent"].where(m["sent"] > 0)).to_numpy()

    # ---- current-state profile columns that passed the audit
    for c in profile_cols:
        if c not in a:
            continue
        if c == "country":
            ctry = blank(a[c]).str.strip().str.title()
            f["abroad"] = np.where(ctry.isna(), np.nan, (ctry != "India").astype(float))
            grp = np.where(ctry == "India", "India",
                           np.where(ctry.isin(["Usa", "United States", "Us", "United States Of America"]), "USA", "Other"))
            f["country_group"] = np.where(ctry.isna(), "Unknown", grp)
        elif c in ("employer", "job_title"):
            f[f"{c}_known"] = is_known(a[c]).astype(int).to_numpy()
        elif c in ("city_tier", "sector", "seniority", "email_status"):
            f[c] = blank(a[c]).to_numpy()
        elif c in YN_COLUMNS:
            f[c] = np.where(a[c] == "Y", 1.0, np.where(a[c] == "N", 0.0, np.nan))
        elif c == "portal_last_login":
            f["days_since_portal_login"] = (data_end - a[c]).dt.days.to_numpy()
        elif c == "profile_last_updated":
            f["days_since_profile_update"] = (data_end - a[c]).dt.days.to_numpy()
        elif c == "profile_completion":
            f[c] = a[c].to_numpy()
        elif c == "birth_year":
            f["birth_year_known"] = a[c].notna().astype(int).to_numpy()
    return f


def outcome(T, S, end, threshold):
    g = T["gifts"]
    g = g[(g["gift_date"] >= S) & (g["gift_date"] < end)]
    gave = set(g["alumni_id"])
    major = g[~g["is_reunion_campaign"]].groupby("alumni_id")["amount_inr"].sum()
    return gave, set(major[major >= threshold].index)


def stack(T, snaps, cfg, data_end, profile_cols, window_end=None):
    parts = []
    for S in snaps:
        f = build(T, S, cfg, data_end, profile_cols)
        end = window_end or (S + months(cfg["window_months"]))
        gave, major = outcome(T, S, end, cfg["major_gift_threshold_inr"])
        f["snapshot"] = S.date().isoformat()
        f["y_give"] = f["alumni_id"].isin(gave).astype(int)
        f["y_major"] = f["alumni_id"].isin(major).astype(int)
        parts.append(f)
    return pd.concat(parts, ignore_index=True)


# =============================================================== models
def model_view(d):
    """Inputs as the models see them: rupee amounts on a log scale, bookkeeping columns removed."""
    X = d.drop(columns=[c for c in ["alumni_id", "snapshot", "y_give", "y_major"] if c in d.columns]).copy()
    for c in AMOUNTS:
        if c in X:
            X[c] = np.log1p(X[c])
    for c in X.columns:
        if not pd.api.types.is_numeric_dtype(X[c]):          # categories: blanks become "Unknown"
            X[c] = X[c].astype(object).where(X[c].notna(), "Unknown").astype(str).astype(object)
    return X


def drop_dead(X):
    dead = [c for c in X.columns if X[c].nunique(dropna=True) <= 1]
    return X.drop(columns=dead), dead


def preprocessor(num, cat, scale):
    numeric = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()) if scale else "passthrough"
    onehot = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=0.01, sparse_output=False)
    return ColumnTransformer([("num", numeric, num), ("cat", make_pipeline(
        SimpleImputer(strategy="constant", fill_value="Unknown"), onehot), cat)])


class Blend:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def predict_proba(self, X):
        return (self.a.predict_proba(X) + self.b.predict_proba(X)) / 2


def fit_models(X, y, groups, gb_params=None):
    num = X.select_dtypes("number").columns.tolist()
    cat = [c for c in X.columns if c not in num]
    for c in cat:
        X[c] = X[c].astype(object)
    cv = list(StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42).split(X, y, groups))
    lr = Pipeline([("prep", preprocessor(num, cat, True)),
                   ("clf", LogisticRegressionCV(Cs=np.logspace(-3, 1, 7), cv=cv, scoring="roc_auc", max_iter=5000))])
    lr.fit(X, y)
    base = Pipeline([("prep", preprocessor(num, cat, False)),
                     ("clf", HistGradientBoostingClassifier(max_iter=500, early_stopping=True, l2_regularization=1.0,
                                                            min_samples_leaf=50, random_state=42))])
    if gb_params is None:
        search = GridSearchCV(base, {"clf__learning_rate": [0.05, 0.1], "clf__max_leaf_nodes": [15, 31]},
                              cv=cv, scoring="roc_auc")
        search.fit(X, y)
        gb, gb_params = search.best_estimator_, search.best_params_
    else:
        gb = base.set_params(**gb_params).fit(X, y)
    return {"Logistic regression": lr, "Gradient boosting": gb, "Average of both": Blend(lr, gb)}, gb_params


def top_capture(y, p, share=0.10):
    y = np.asarray(y)
    if y.sum() == 0:
        return np.nan
    n = max(1, int(round(len(y) * share)))
    return y[np.argsort(-p)[:n]].sum() / y.sum()


def metrics(y, p):
    y = np.asarray(y)
    if y.sum() == 0 or y.sum() == len(y):
        return {"alumni": len(y), "positives": int(y.sum()), "ROC-AUC": np.nan, "PR-AUC": np.nan,
                "found in top 10%": np.nan, "found in top 20%": np.nan}
    return {"alumni": len(y), "positives": int(y.sum()), "ROC-AUC": roc_auc_score(y, p),
            "PR-AUC": average_precision_score(y, p), "found in top 10%": top_capture(y, p, 0.10),
            "found in top 20%": top_capture(y, p, 0.20)}


def decile_table(y, p):
    """Who actually gave, by score decile (1 = the 10% with the highest scores)."""
    y = np.asarray(y)
    rank = np.empty(len(p), int)
    rank[np.argsort(-p, kind="stable")] = np.arange(len(p))
    t = (pd.DataFrame({"decile": rank * 10 // len(p) + 1, "y": y, "p": p})
         .groupby("decile").agg(alumni=("y", "size"), positives=("y", "sum"), mean_score=("p", "mean")).reset_index())
    t["rate"] = t["positives"] / t["alumni"]
    t["lift"] = t["rate"] / max(y.mean(), 1e-12)
    t["cumulative_share_found"] = t["positives"].cumsum() / max(y.sum(), 1)
    return t


# =============================================================== explanations
EXPLAIN_GROUPS = {   # related inputs are tested together, so the explanation never contradicts itself
    "giving": ["ever_donated", "lifetime_giving_inr", "number_of_gifts", "months_since_last_gift", "years_since_first_gift",
               "largest_gift_inr", "distinct_purposes", "reunion_campaign_gifts", "gave_last_12m", "giving_years_last_5",
               "giving_trend_5y", "upgrade_signal", "gave_at_last_milestone", "top_past_purpose"]
              + [f"giving_{k}y_ago_inr" for k in range(1, 6)],
    "reunion": ["reunion_in_window", "years_to_next_milestone", "in_25_29_year_band", "years_since_graduation", "age"],
    "events": ["events_registered_3y", "events_attended_3y", "events_attended_ever", "months_since_last_event", "reunions_attended"],
    "asks": ["asks_3y", "email_appeals_3y", "phonathon_attempts_3y", "phonathon_reached_3y", "meetings_3y", "ever_asked",
             "months_since_last_ask"],
    "email": ["emails_sent_12m", "email_open_rate_12m", "email_click_rate_12m"],
    "peers": ["batch_donor_rate", "batch_recent_rate", "hostel_donor_rate", "hostel_batch_donors"],
    "life": ["life_member"],
    "location": ["abroad", "country_group", "city_tier"],
    "academic": ["degree", "department", "hostel", "multiple_iitb_degrees"],
    "contact": ["email_status", "phone_available", "linkedin_available", "batch_leader", "chapter_member",
                "mentoring_preference", "employer_known", "job_title_known", "sector", "seniority", "founder_or_owner", "investor"],
}


def explain(model, X, population):
    """Per-alum drivers: how much the score changes when a group of related inputs is set to
    the typical values across all alumni."""
    base = model.predict_proba(X)[:, 1]
    deltas = {}
    for grp, cols in EXPLAIN_GROUPS.items():
        cols = [c for c in cols if c in X.columns]
        if not cols:
            continue
        Xr = X.copy()
        for c in cols:
            col = population[c]
            Xr[c] = col.median() if pd.api.types.is_numeric_dtype(col) else col.mode(dropna=True).iloc[0]
        deltas[grp] = base - model.predict_proba(Xr)[:, 1]
    return pd.DataFrame(deltas, index=X.index)


def _n(v, default=0.0):
    return default if v is None or (isinstance(v, float) and np.isnan(v)) else v


def describe(grp, r):
    """Plain-words summary of an alum's values for one group of inputs."""
    if grp == "giving":
        if not _n(r.get("ever_donated")):
            return "no gifts yet"
        return (f"{_n(r.get('number_of_gifts')):.0f} gifts, last {_n(r.get('months_since_last_gift')):.0f} months ago, "
                f"lifetime Rs {_n(r.get('lifetime_giving_inr')):,.0f}")
    if grp == "reunion":
        if r.get("reunion_in_window", "No milestone") != "No milestone":
            return f"{r['reunion_in_window']} reunion coming up"
        return f"{_n(r.get('years_since_graduation')):.0f} years since graduation, next reunion in {_n(r.get('years_to_next_milestone')):.0f} yrs"
    if grp == "events":
        s = f"{_n(r.get('events_attended_ever')):.0f} events attended ({_n(r.get('events_attended_3y')):.0f} in last 3 yrs)"
        return s + (f", {_n(r.get('reunions_attended')):.0f} reunions" if _n(r.get("reunions_attended")) else "")
    if grp == "asks":
        if not _n(r.get("ever_asked")):
            return "never asked"
        s = f"asked {_n(r.get('asks_3y')):.0f} times in 3 yrs"
        if _n(r.get("phonathon_reached_3y")):
            s += f", {_n(r.get('phonathon_reached_3y')):.0f} phonathon conversations"
        if _n(r.get("meetings_3y")):
            s += f", {_n(r.get('meetings_3y')):.0f} meetings"
        return s
    if grp == "email":
        o = r.get("email_open_rate_12m")
        return "no emails in last 12 months" if o is None or pd.isna(o) else f"opens {o:.0%} of emails"
    if grp == "peers":
        s = f"{_n(r.get('batch_donor_rate')):.0%} of batch-mates have given"
        return s + (f", {_n(r.get('hostel_batch_donors')):.0f} hostel+batch friends give" if _n(r.get("hostel_batch_donors")) else "")
    if grp == "life":
        return "Life Member" if _n(r.get("life_member")) else "not a Life Member"
    if grp == "location":
        c = r.get("country_group")
        return {"India": "lives in India", "USA": "lives in USA", "Other": "lives abroad (outside USA)"}.get(c, "location unknown")
    if grp == "academic":
        return ", ".join(str(r[c]) for c in ["degree", "department", "hostel"] if c in r and pd.notna(r[c]))
    if grp == "contact":
        flags = [lab for c, lab in [("batch_leader", "batch leader"), ("chapter_member", "chapter member"),
                                    ("mentoring_preference", "open to mentoring"), ("linkedin_available", "LinkedIn known"),
                                    ("phone_available", "phone known")] if _n(r.get(c)) == 1]
        if r.get("email_status") not in (None, "Active") and pd.notna(r.get("email_status")):
            flags.append(f"email {str(r['email_status']).lower()}")
        return ", ".join(flags) or "few contact details"
    return grp


def driver_text(D, F, n_up=3, n_down=1, floor=0.002):
    out = []
    for i in D.index:
        row, r = D.loc[i], F.loc[i]
        ups = row[row > floor].sort_values(ascending=False).head(n_up)
        downs = row[row < -floor].sort_values().head(n_down)
        parts = [f"+ {describe(g, r)}" for g in ups.index] + [f"- {describe(g, r)}" for g in downs.index]
        out.append("; ".join(parts) or "-")
    return out


# =============================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="audit the input files only")
    ap.add_argument("--config", default=HERE / "config.json", type=Path)
    args = ap.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8-sig"))     # tolerate Notepad's byte-order mark
    out_dir = HERE / cfg["output_folder"]
    out_dir.mkdir(exist_ok=True)

    T = load(cfg, HERE)
    data_end = data_end_date(T, cfg)
    a, g = T["alumni"], T["gifts"]
    donors = a["alumni_id"].isin(g["alumni_id"])
    log(f"\nAlumni: {len(a):,} | ever donated: {donors.sum():,} ({donors.mean():.1%}) | data runs to {data_end.date()}")
    log(f"Gifts: {len(g):,} from {g['gift_date'].min().date()} to {g['gift_date'].max().date()}")
    for key, col in [("events", "event_date"), ("asks", "ask_date"), ("email", "period_end_date")]:
        if key in T and len(T[key]):
            log(f"{key.title()}: {len(T[key]):,} rows from {T[key][col].min().date()} to {T[key][col].max().date()}")
    first = g.groupby("alumni_id")["gift_date"].min().dt.year.value_counts().sort_index()
    log("First gifts per year (last 8): " + ", ".join(f"{y}: {n}" for y, n in first.tail(8).items()))

    aud = audit(T, cfg)
    aud.to_csv(out_dir / "data_audit.csv", index=False, encoding="utf-8-sig", float_format="%.3f")
    show = aud.copy()
    for c in ["filled_all", "filled_donors", "filled_non_donors"]:
        show[c] = show[c].map(lambda v: f"{v:.0%}")
    show["donor_vs_non_donor_ratio"] = show["donor_vs_non_donor_ratio"].map(lambda v: "" if pd.isna(v) else f"{v:.2f}")
    log("\nData audit (filled = share of alumni with a usable value):")
    log(show[["source", "parameter", "filled_all", "filled_donors", "filled_non_donors",
              "donor_vs_non_donor_ratio", "role"]].to_string(index=False))
    profile_ok = usable_current(aud)
    all_profile = [c for c in cfg["current_state_columns"] + cfg.get("activity_columns", [])
                   if c in a.columns and c not in cfg["never_use_columns"]]
    log(f"\nProfile (current-value) columns passing the audit: {', '.join(sorted(profile_ok)) or 'none'}")
    if args.check:
        (out_dir / "model_report.txt").write_text("\n".join(report), encoding="utf-8")
        log(f"\nCheck finished. See {cfg['output_folder']}/data_audit.csv")
        return

    W, n_snap = cfg["window_months"], cfg["training_snapshots"]
    C = pd.Timestamp(cfg["backtest_cutoff"])
    train_snaps = [C - months(W + 12 * k) for k in range(n_snap)][::-1]
    log(f"\nBACK-TEST: models learn from snapshots {', '.join(str(s.date()) for s in train_snaps)} "
        f"(each followed by {W} months of outcomes, all before {C.date()}),")
    log(f"then score everyone as of {C.date()} and are checked against gifts from {C.date()} to {data_end.date()}.")

    sets = {"Strict: static facts + dated history": [],
            "Audited: + profile columns that passed the audit": sorted(profile_ok),
            "Unaudited: + every profile column (shows the leakage)": all_profile}
    tr_full = stack(T, train_snaps, cfg, data_end, all_profile)
    te_full = stack(T, [C], cfg, data_end, all_profile, window_end=data_end)
    profile_feats = {c: PROFILE_FEATURES.get(c, [c]) for c in all_profile}
    results, chosen, tuned, deciles = [], {}, {}, []
    for target, name in [("y_give", "Any gift"), ("y_major", f"Rs {cfg['major_gift_threshold_inr']:,}+ outside reunion campaigns")]:
        if tr_full[target].sum() < 30 or te_full[target].sum() < 10:
            log(f"\n{name}: too few cases to model ({tr_full[target].sum()} in training, "
                f"{te_full[target].sum()} in the test window). Skipped.")
            continue
        log(f"\nTarget: {name} | training cases {tr_full[target].sum():,} of {len(tr_full):,} rows | "
            f"test cases {te_full[target].sum():,} of {len(te_full):,} alumni")
        for set_name, cols in sets.items():
            drop = [f for c in all_profile if c not in cols for f in profile_feats[c]]
            Xtr, dead = drop_dead(model_view(tr_full.drop(columns=[d for d in drop if d in tr_full])))
            Xte = model_view(te_full).reindex(columns=Xtr.columns)
            models, params = fit_models(Xtr, tr_full[target].to_numpy(), tr_full["alumni_id"].to_numpy(),
                                        tuned.get(target))
            tuned.setdefault(target, params)
            new = te_full["ever_donated"].to_numpy() == 0
            for mname, mdl in models.items():
                p = mdl.predict_proba(Xte)[:, 1]
                for seg, mask in [("All alumni", np.ones(len(p), bool)), ("First-time (non-donors at cutoff)", new),
                                  ("Repeat (donors at cutoff)", ~new)]:
                    r = metrics(te_full[target].to_numpy()[mask], p[mask])
                    results.append({"target": name, "inputs": set_name, "model": mname, "segment": seg, **r})
                    if r["positives"]:
                        deciles.append(decile_table(te_full[target].to_numpy()[mask], p[mask])
                                       .assign(target=name, inputs=set_name, model=mname, segment=seg))
    res = pd.DataFrame(results)
    if res.empty:
        raise SystemExit("Nothing could be modelled; see messages above.")
    pd.set_option("display.width", 250)
    for name, block in res.groupby("target", sort=False):
        log(f"\n=== Back-test: {name} ===")
        tbl = block.pivot_table(index=["inputs", "model"], columns="segment", values="ROC-AUC", sort=False)
        log("ROC-AUC by group of alumni (1.0 perfect, 0.5 random):")
        log(tbl.round(3).to_string())
        cap = block.pivot_table(index=["inputs", "model"], columns="segment", values="found in top 10%", sort=False)
        log("Share of actual cases that were in the model's top 10%:")
        log(cap.round(3).to_string())
        aud_rows = block[block["inputs"].str.startswith(cfg["final_feature_set"].title())]
        best = aud_rows[aud_rows["segment"] == "All alumni"].sort_values("ROC-AUC", ascending=False).iloc[0]["model"]
        chosen[name] = best
        hl = aud_rows[(aud_rows["model"] == best) & (aud_rows["segment"] == "First-time (non-donors at cutoff)")].iloc[0]
        log(f"Chosen model: {best} on the {cfg['final_feature_set']} inputs.")
        log(f"Headline: of the {hl['positives']:,} alumni who had never given before {C.date()} and then gave "
            f"({'any gift' if name == 'Any gift' else name}) by {data_end.date()}, {hl['found in top 10%']:.0%} were in "
            f"the top 10% of non-donors as scored on {C.date()} (random would be 10%).")
        if hl["positives"] < 30:
            log(f"Caution: only {hl['positives']} such cases, so this percentage is unreliable.")
        dec = pd.concat(deciles, ignore_index=True)
        for seg in ["All alumni", "First-time (non-donors at cutoff)"]:
            d = dec[(dec["target"] == name) & (dec["inputs"] == aud_rows["inputs"].iloc[0]) & (dec["model"] == best)
                    & (dec["segment"] == seg)]
            if len(d):
                show = d[["decile", "alumni", "positives", "mean_score", "rate", "lift", "cumulative_share_found"]].copy()
                show["mean_score"] = show["mean_score"].map(lambda v: f"{v:.1%}")
                show["rate"] = show["rate"].map(lambda v: f"{v:.1%}")
                show["lift"] = show["lift"].map(lambda v: f"{v:.1f}x")
                show["cumulative_share_found"] = show["cumulative_share_found"].map(lambda v: f"{v:.0%}")
                log(f"By score decile, {seg.lower()} (predicted = average score, rate = share who actually gave):")
                log(show.rename(columns={"mean_score": "predicted", "cumulative_share_found": "found so far"})
                    .to_string(index=False))
    res.to_csv(out_dir / "backtest_results.csv", index=False, encoding="utf-8-sig", float_format="%.4f")
    if deciles:
        cols = ["target", "inputs", "model", "segment", "decile", "alumni", "positives", "mean_score", "rate", "lift",
                "cumulative_share_found"]
        pd.concat(deciles, ignore_index=True)[cols].to_csv(out_dir / "backtest_deciles.csv", index=False,
                                                           encoding="utf-8-sig", float_format="%.4f")

    # ---------------------------------------------------- final models and scoring
    final_cols = sorted(profile_ok) if cfg["final_feature_set"] == "audited" else []
    final_snaps = [data_end - months(W + 12 * k) for k in range(n_snap)][::-1]
    log(f"\nFINAL MODELS: learn from snapshots {', '.join(str(s.date()) for s in final_snaps)}; "
        f"score everyone as of {data_end.date()} for the next {W} months.")
    tr = stack(T, final_snaps, cfg, data_end, final_cols)
    now = build(T, data_end, cfg, data_end, final_cols)
    Xtr, _ = drop_dead(model_view(tr))
    Xnow = model_view(now).reindex(columns=Xtr.columns)
    scores = {}
    for target, name in [("y_give", "Any gift"), ("y_major", f"Rs {cfg['major_gift_threshold_inr']:,}+ outside reunion campaigns")]:
        if name not in chosen:
            continue
        models, _ = fit_models(Xtr.copy(), tr[target].to_numpy(), tr["alumni_id"].to_numpy(), tuned[target])
        m = models[chosen[name]]
        scores[target] = (m, m.predict_proba(Xnow)[:, 1])

    a_now = a.set_index("alumni_id").reindex(now["alumni_id"])
    out = pd.DataFrame({"alumni_id": now["alumni_id"], "class_year": a_now["class_year"].to_numpy()})
    for c in ["department", "hostel", "country"]:
        if c in a_now:
            out[c] = a_now[c].to_numpy()
    out["has_given_before"] = np.where(now["ever_donated"] == 1, "Y", "N")
    p = scores["y_give"][1]
    out["propensity_score"] = (p * 100).round(1)
    rank = pd.Series(p).rank(ascending=False, method="first").to_numpy()
    out["propensity_decile"] = ((rank - 1) * 10 // len(p) + 1).astype(int)
    high_prop = rank <= cfg["priority_top_share"] * len(p)
    if "y_major" in scores:
        pm = scores["y_major"][1]
        out["major_gift_score"] = (pm * 100).round(1)
        mrank = pd.Series(pm).rank(ascending=False, method="first").to_numpy()
        out["major_gift_decile"] = ((mrank - 1) * 10 // len(pm) + 1).astype(int)
        high_cap = (pm >= cfg.get("capacity_min_major_score", 0.05)) & (mrank <= cfg.get("capacity_top_share", 0.05) * len(pm))
    else:
        pm = np.zeros(len(p))
        out["major_gift_decile"] = 10
        high_cap = np.zeros(len(p), bool)
    dns = (a_now["do_not_solicit"] == "Y").to_numpy() if "do_not_solicit" in a_now else np.zeros(len(p), bool)
    out["priority_quadrant"] = np.select(
        [dns, high_prop & high_cap, ~high_prop & high_cap, high_prop],
        ["0 Do not solicit", "1 Donor Relations (likely, high capacity)", "2 Cultivate (capacity, less likely now)",
         "3 Annual giving (likely, smaller gifts)"], default="4 Steward (newsletters, events)")
    # typical gift: own median for past donors, recent first-gift median for others
    med_own = g.groupby("alumni_id")["amount_inr"].median().reindex(now["alumni_id"]).to_numpy()
    firsts = g.sort_values("gift_date").groupby("alumni_id").head(1)
    med_first = firsts[firsts["gift_date"] >= data_end - months(36)]["amount_inr"].median()
    typical = np.where(np.isnan(med_own), med_first, med_own)
    out["expected_gift_inr"] = np.round(p * typical, -2)
    largest = now["largest_gift_inr"].to_numpy()
    thr = cfg["major_gift_threshold_inr"]
    # Rule of thumb for a first conversation, to be reviewed by Donor Relations; SOP research overrides it.
    out["suggested_ask_band"] = np.select(
        [(largest >= thr) | (pm >= 0.10), (largest >= 25000) | (pm >= 0.03), now["ever_donated"] == 1],
        [f"Rs {thr / 1e5:g} lakh+", "Rs 25k - 1 lakh", "Rs 5k - 25k"], default="First gift: Rs 2k - 10k")
    out["likely_cause"] = np.where(~now["top_past_purpose"].isin(["Unclassified", "Not a donor"]), now["top_past_purpose"],
                                   np.where(now["reunion_in_window"] != "No milestone", "Batch reunion gift",
                                            "Not known yet (no classified past gift)"))
    out["reunion_in_window"] = now["reunion_in_window"].to_numpy()
    for c in cfg.get("activity_columns", []):                 # context for the fundraiser, not model inputs
        if c in a_now:
            v = a_now[c]
            out[c] = v.dt.strftime("%Y-%m-%d").to_numpy() if pd.api.types.is_datetime64_any_dtype(v) else v.to_numpy()
    out["why_this_score"] = "-"
    n_exp = min(cfg["explain_top_n"], len(out))
    idx = np.argsort(-p)[:n_exp]
    D = explain(scores["y_give"][0], Xnow.iloc[idx].copy(), Xnow)
    out.loc[out.index[idx], "why_this_score"] = driver_text(D, now.loc[D.index])
    out = out.sort_values("propensity_score", ascending=False)
    out.insert(0, "rank", range(1, len(out) + 1))
    out.to_csv(out_dir / "scored_alumni.csv", index=False, encoding="utf-8-sig")

    log(f"\nScored {len(out):,} alumni as of {data_end.date()}. Expected donors in the next {W} months: "
        f"{p.sum():,.0f}; expected first-time donors: {p[now['ever_donated'].to_numpy() == 0].sum():,.0f}.")
    log(out.groupby("priority_quadrant").agg(alumni=("alumni_id", "size"),
                                             expected_donors=("propensity_score", lambda s: s.sum() / 100)).round(0).to_string())

    if "gender" in a_now:
        gtab = pd.DataFrame({"gender": a_now["gender"].to_numpy(), "p": p, "top": rank <= 0.1 * len(p)})
        fair = gtab.groupby("gender").agg(alumni=("p", "size"), mean_score=("p", "mean"), share_in_top10=("top", "mean"))
        fair["share_of_alumni"] = fair["alumni"] / fair["alumni"].sum()
        fair["share_of_top10"] = gtab[gtab["top"]].groupby("gender").size().reindex(fair.index).fillna(0) / gtab["top"].sum()
        fair.to_csv(out_dir / "fairness_check.csv", encoding="utf-8-sig", float_format="%.3f")
        log("\nFairness check (gender is not a model input; this shows how scores fall across it):")
        log(fair[["alumni", "share_of_alumni", "share_of_top10", "mean_score"]].round(3).to_string())
    log(f"\nWrote to {cfg['output_folder']}/: scored_alumni.csv, backtest_results.csv, backtest_deciles.csv, "
        f"data_audit.csv, fairness_check.csv, model_report.txt")
    (out_dir / "model_report.txt").write_text("\n".join(report), encoding="utf-8")


if __name__ == "__main__":
    main()
