"""Section 8: turn every score into its top reasons, in plain words.

Contributions are SHAP values on the log-odds scale: each alum starts at the average and each
fact pushes the score up or down; the pushes add up exactly to the alum's score.
- Trees: exact TreeSHAP from LightGBM (`pred_contrib=True`).
- Logistic regression: coefficient x (value - average value), which is the exact SHAP value for
  a linear model with independent features. One-hot columns are summed back to their feature.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import BY_NAME
from .modeling import Fitted, split_kinds


def contributions(f: Fitted, X: pd.DataFrame, background: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per-alum, per-feature contribution to the log-odds score. Columns = f.cols + ['_base']."""
    if getattr(f, "kind", None) == "blend":
        return blend([(w, contributions(part, X, background)) for w, part in zip(f.weights, f.parts)])
    M = f.matrix(X)
    if f.kind == "trees":
        c = f.model.booster_.predict(M, pred_contrib=True)
        return pd.DataFrame(c, index=X.index, columns=f.cols + ["_base"])
    pre, lr = f.model.named_steps["pre"], f.model.named_steps["lr"]
    Z = pre.transform(M)
    Zb = pre.transform(f.matrix(background if background is not None else X))
    mu = Zb.mean(axis=0)
    coef = lr.coef_[0]
    contrib = (Z - mu) * coef
    names = pre.get_feature_names_out()
    num, cat = split_kinds(f.cols)
    out = pd.DataFrame(index=X.index)
    for col in f.cols:
        if col in cat:
            mask = np.array([n.startswith(f"cat__{col}_") for n in names])
        else:
            mask = np.array([n in (f"num__{col}", f"num__missingindicator_{col}") for n in names])
        out[col] = contrib[:, mask].sum(axis=1)
    out["_base"] = lr.intercept_[0] + (mu * coef).sum()
    return out


def blend(weighted: list[tuple[float, pd.DataFrame]]) -> pd.DataFrame:
    """Combine contribution tables of several models: [(weight, contributions), ...].

    Contributions are additive in log-odds, so the weighted sum explains the blended score
    exactly. A feature used by only one model contributes only through that model.
    """
    cols = sorted(set().union(*[c.columns for _, c in weighted]) - {"_base"})
    out = None
    for w, c in weighted:
        part = c.reindex(columns=cols + ["_base"], fill_value=0.0) * w
        out = part if out is None else out + part
    return out


def importance(contrib: pd.DataFrame) -> pd.DataFrame:
    c = contrib.drop(columns="_base")
    t = pd.DataFrame({"mean_abs_impact": c.abs().mean(), "mean_impact": c.mean()})
    t["group"] = [BY_NAME[n].group for n in t.index]
    t["plain_words"] = [BY_NAME[n].words for n in t.index]
    return t.sort_values("mean_abs_impact", ascending=False)


# Plain sentences for yes/no signals: (when true, when false)
YES_NO = {
    "reunion_window": ("a 10/25/50-year reunion is within 2 years", "no big reunion within 2 years"),
    "life_member": ("Life Member of IITBAA", "not a Life Member of IITBAA"),
    "chapter_member": ("belongs to an alumni chapter", "not in an alumni chapter"),
    "portal_registered": ("registered on the alumni portal", "not registered on the alumni portal"),
    "nc_on_list": ("receives DRF/IITBAA emails", "not on the DRF/IITBAA email list"),
    "nc_unsub": ("unsubscribed from DRF/IITBAA emails", "has not unsubscribed"),
    "nc_hard_bounce": ("email address bounces", "email address works"),
    "la_has_profile": ("has a current job profile (Live Alumni)", "no current job profile (Live Alumni)"),
    "la_title_senior": ("holds a senior title", "not in a senior title"),
    "pc_in_research": ("found by the Prominent Companies research", "not in the Prominent Companies research"),
    "pc_founder": ("founder or co-founder", "not a founder"),
    "pc_investor": ("investor (VC / angel)", "not an investor"),
}
RATE_PHRASE = {
    "batch_give_rate": "of their batch have given",
    "hostel_give_rate": "of their hostel's alumni have given",
    "batch_hostel_give_rate": "of their batch-and-hostel peers have given",
    "dept_give_rate": "of their department's alumni have given",
    "batch_give_rate_5y": "of their batch gave in the last 5 years",
    "hostel_give_rate_5y": "of their hostel's alumni gave in the last 5 years",
    "batch_hostel_give_rate_5y": "of their batch-and-hostel peers gave in the last 5 years",
    "dept_give_rate_5y": "of their department's alumni gave in the last 5 years",
}


def describe(name: str, v) -> str:
    """One fact about an alum in plain words."""
    f = BY_NAME[name]
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return {"la_log_salary": "salary not known", "la_company_size": "employer size not known",
                "nc_click_rate": "not on the email list", "la_company_type": "employer type not known",
                "la_industry": "employer industry not known", "pc_log_comp": "pay not estimated",
                "pc_tenure_yrs": "time at current company not known"}.get(name, f"{f.words}: not known")
    if name in ("pc_company_tier", "pc_category", "pc_seniority_band") and v == "Not in research":
        return "not in the Prominent Companies research"
    if name == "pc_company_tier":
        return "employer not on the wealth-creating company watchlist" if v == "Not on watchlist" \
            else f"works at a {v.lower()} company"
    if name == "pc_category":
        return "employer not on the watchlist" if v == "Not on watchlist" else f"works in {v}"
    if name == "pc_log_comp":
        return f"estimated total pay about USD {10 ** v:,.0f}"
    if name == "pc_tenure_yrs":
        return f"{v:.0f} year{'s' if round(v) != 1 else ''} at current company"
    if name in RATE_PHRASE:
        return f"{v:.0%} {RATE_PHRASE[name]}"
    if name in YES_NO:
        return YES_NO[name][0 if bool(v) else 1]
    if name == "yrs_since_grad":
        return f"{int(v)} years since graduation"
    if name == "n_iitb_degrees":
        return f"{int(v)} IITB degree{'s' if int(v) != 1 else ''}"
    if name == "la_log_salary":
        return f"estimated salary about USD {10 ** v:,.0f}"
    if name == "nc_click_rate":
        return f"clicked {v:.0%} of emails received"
    if name == "nc_sent":
        return f"received {int(v)} DRF/IITBAA emails"
    if name == "nc_clicked":
        return f"clicked {int(v)} emails"
    if name == "la_company_size":
        return f"employer has {int(v):,}+ staff"
    if name == "drf_contacts":
        return "no earlier DRF calls or meetings" if v == 0 else f"{int(v)} earlier DRF call{'s' if v != 1 else ''} or meetings"
    if name == "events_n":
        return "has not registered for alumni events" if v == 0 else f"registered for {int(v)} alumni event{'s' if v != 1 else ''}"
    if name == "reunion_events_n":
        return "no reunion events" if v == 0 else f"registered for {int(v)} reunion event{'s' if v != 1 else ''}"
    if name == "yrs_on_portal":
        yrs = round(v)
        return ("not on the alumni portal" if v == 0 else "joined the alumni portal this year" if yrs == 0
                else f"{yrs} year{'s' if yrs != 1 else ''} on the alumni portal")
    if name == "profile_completion":
        return f"portal profile {v:.0f}% complete"
    if name == "india_metro":
        return {"Abroad/unknown": "lives abroad", "Other India": "lives in India outside the big metros"}.get(v, f"lives in {v}")
    if name == "country_group":
        return "lives in India" if v == "India" else "country not known" if v == "Unknown" else f"lives in {v}"
    if f.kind == "cat":
        return f"{f.words}: {v}"
    return f"{f.words}: {v:,.0f}" if float(v).is_integer() else f"{f.words}: {v:,.2f}"


def reasons(contrib: pd.DataFrame, X: pd.DataFrame, n: int = 5) -> pd.Series:
    """Top-n facts by size of their push, e.g. '▲ 26 years since graduation; ▼ not on the email list'."""
    c = contrib.drop(columns="_base")
    cols = c.columns.to_numpy()
    vals = c.to_numpy()
    order = np.argsort(-np.abs(vals), axis=1)[:, :n]
    out = []
    for i, idx in enumerate(order):
        row = X.iloc[i]
        parts = [("▲ " if vals[i, j] > 0 else "▼ ") + describe(cols[j], row[cols[j]]) for j in idx
                 if abs(vals[i, j]) > 1e-6]
        out.append("; ".join(parts))
    return pd.Series(out, index=X.index, name="reasons")


def waterfall_data(contrib: pd.DataFrame, X: pd.DataFrame, alum, n: int = 8) -> pd.DataFrame:
    """Rows for the 'Why this alum' chart: base, the n biggest pushes, then 'all other facts'."""
    c = contrib.loc[alum].drop("_base")
    top = c.reindex(c.abs().sort_values(ascending=False).index)[:n]
    rest = c.drop(top.index).sum()
    rows = [{"fact": describe(k, X.loc[alum, k]), "push": v} for k, v in top.items()]
    rows.append({"fact": "all other facts", "push": rest})
    return pd.DataFrame(rows), float(contrib.loc[alum, "_base"])


# ---- outreach talking points -------------------------------------------------------------
# A model signal is not always something a fundraiser can say. These are the signals that can
# shape an approach, each turned into a line a fundraiser can use. Pay, salary, portal
# completeness, email bounces and "not known" facts are never talking points.
REUNIONS = (10, 25, 50)
SENIOR_BANDS = ("CXO", "VP", "Director", "Partner")


def _next_reunion(yrs: float) -> int | None:
    for r in REUNIONS:
        if 0 <= r - yrs <= 2:
            return r
    return None


def talking_point(name: str, v, row: pd.Series | dict) -> str | None:
    """A line for the outreach brief, or None when the signal is not something to say."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    get = row.get if hasattr(row, "get") else (lambda k, d=None: d)
    batch = get("class_of")
    batch = None if batch is None or (isinstance(batch, float) and np.isnan(batch)) else int(batch)
    hostel, dept = get("hostel"), get("department")
    known = lambda x: isinstance(x, str) and x and not x.startswith(("Other", "Unknown"))
    if name in ("yrs_since_grad", "reunion_window"):
        r = _next_reunion(float(get("yrs_since_grad", np.nan) or np.nan)) if get("yrs_since_grad") is not None else None
        if r:
            return f"{r}-year reunion of the {batch} batch is coming up: invite them into the reunion or batch legacy gift"
        return None
    if name in ("hostel", "hostel_give_rate", "hostel_give_rate_5y") and known(hostel):
        if name == "hostel":
            return f"{hostel} alum: open with hostel memories and the {hostel} community"
        return f"{v:.0%} of {hostel} alumni have given{' in the last 5 years' if name.endswith('5y') else ''}: cite hostel-mates who already give"
    if name in ("batch_hostel_give_rate", "batch_hostel_give_rate_5y") and known(hostel) and batch:
        return f"{v:.0%} of their {hostel} batch-mates ({batch}) have given: name a batch-mate who gave"
    if name in ("batch_give_rate", "batch_give_rate_5y") and batch:
        return f"{v:.0%} of the {batch} batch have given: lead with batch momentum"
    if name in ("department", "dept_give_rate", "dept_give_rate_5y") and isinstance(dept, str) and dept:
        if name == "department":
            return f"{dept} alum: offer a department project or lab to support"
        return f"{v:.0%} of {dept} alumni have given: show what department alumni fund"
    if name == "degree_group":
        return {"PhD": "PhD alum: research and fellowship causes are a natural fit",
                "UG": "Undergraduate alum: campus life, hostel and scholarships resonate",
                "PG": "Postgraduate alum: department, labs and scholarships resonate"}.get(str(v))
    if name == "n_iitb_degrees" and v >= 2:
        return f"Holds {int(v)} IITB degrees: deep tie to the Institute"
    if name == "life_member" and bool(v):
        return "Life Member of IITBAA: already invested in the alumni community"
    if name == "chapter_member" and bool(v):
        return "Active in an alumni chapter: approach through the chapter"
    if name == "events_n" and v > 0:
        return f"Came to {int(v)} alumni event{'s' if v != 1 else ''}: follow up from the last one"
    if name == "reunion_events_n" and v > 0:
        return f"Registered for {int(v)} reunion event{'s' if v != 1 else ''}: build on the reunion connection"
    if name == "drf_contacts" and v > 0:
        return f"Has spoken with DRF {int(v)} time{'s' if v != 1 else ''} before: pick up that conversation"
    if name in ("country_group", "india_metro"):
        place = get("india_metro") if known(get("india_metro")) and get("india_metro") != "Abroad/unknown" else get("country_group")
        if known(place) and place != "India":
            return f"Lives in {place}: invite to the next alumni meet in {place}, or to campus on a visit"
        return None
    if name in ("portal_registered", "yrs_on_portal") and get("portal_registered"):
        return "Active on the alumni portal: reach them there as well as by email"
    if name in ("nc_clicked", "nc_click_rate") and (get("nc_clicked") or 0) > 0:
        return "Opens and clicks DRF emails: an email first is likely to be read"
    if name == "pc_founder" and bool(v):
        return "Founder or co-founder: talk about building something lasting, such as a named fund"
    if name == "pc_investor" and bool(v):
        return "Investor: frame the gift as backing IITB founders and research"
    if name == "pc_seniority_band" and isinstance(v, str) and any(k in v for k in SENIOR_BANDS) \
            or name == "la_title_senior" and bool(v):
        return "Senior leader: a peer-level ask from senior alumni or the Director's office fits"
    if name == "pc_company_tier" and isinstance(v, str) and v not in ("Not in research", "Not on watchlist"):
        return "Works at a wealth-creating company on the watchlist: point to alumni at similar firms who give"
    if name == "pc_category" and isinstance(v, str) and v not in ("Not in research", "Not on watchlist"):
        return f"Works in {v}: point to IITB alumni from the same field who give"
    return None


PITCHABLE = {"yrs_since_grad", "reunion_window", "hostel", "hostel_give_rate", "hostel_give_rate_5y",
             "batch_hostel_give_rate", "batch_hostel_give_rate_5y", "batch_give_rate", "batch_give_rate_5y",
             "department", "dept_give_rate", "dept_give_rate_5y", "degree_group", "n_iitb_degrees",
             "life_member", "chapter_member", "events_n", "reunion_events_n", "drf_contacts", "country_group",
             "india_metro", "portal_registered", "yrs_on_portal", "nc_clicked", "nc_click_rate", "pc_founder",
             "pc_investor", "pc_seniority_band", "la_title_senior", "pc_company_tier", "pc_category"}
# Talking points that fit almost everyone in the top of the list; they go after the specific ones.
GENERIC_HOOKS = {"degree_group", "portal_registered", "yrs_on_portal", "country_group"}


def talking_points(pairs: list[tuple[str, object]], row, n: int = 3) -> list[str]:
    """Distinct talking points for (signal, value) pairs already sorted strongest first."""
    out, later = [], []
    for name, v in pairs:
        if name not in PITCHABLE:
            continue
        try:
            h = talking_point(name, v, row)
        except Exception:
            h = None
        if h and h not in out and h not in later:
            (later if name in GENERIC_HOOKS else out).append(h)
    return (out + later)[:n]

