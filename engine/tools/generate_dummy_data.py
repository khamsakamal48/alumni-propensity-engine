"""Dummy raw exports shaped like Raiser's Edge + Almabase, for the v3 engine.

  python engine/tools/generate_dummy_data.py      writes engine/data/ (gitignored)

Files: alumni.csv, gifts.csv, events.csv, asks.csv, email_activity.csv
Calibrated loosely to the counts in the team's parameter note (about 9% ever-donors, 44% Life
Members, alumni abroad giving about 3x, first gifts peaking 25-29 years after graduation,
employer/title filled far more often for donors). All people are fictitious.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = (Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]) / "data"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(11)
N = 20000
END = pd.Timestamp("2026-09-30")
YEARS = np.arange(2000, 2027)


def sig(x):
    return 1 / (1 + np.exp(-x))


def dates_in_year(y, n):
    last = 272 if y == 2026 else 364                 # 2026 data stops at 30 Sep
    return pd.Timestamp(f"{y}-01-01") + pd.to_timedelta(rng.integers(0, last + 1, n), unit="D")


# ------------------------------------------------------------ profile
cy_all = np.arange(1965, 2026)
w = np.exp(0.04 * (cy_all - 1965))
cy = rng.choice(cy_all, N, p=w / w.sum())
deg = np.where(cy >= 1995,
               rng.choice(["B.Tech", "Dual Degree", "M.Tech", "M.Sc", "PhD", "MBA", "M.Des"], N,
                          p=[0.36, 0.15, 0.20, 0.08, 0.10, 0.08, 0.03]),
               rng.choice(["B.Tech", "M.Tech", "M.Sc", "PhD", "M.Des"], N, p=[0.5, 0.26, 0.09, 0.12, 0.03]))
eng = ["Computer Science & Engg", "Electrical Engg", "Mechanical Engg", "Chemical Engg", "Civil Engg",
       "Aerospace Engg", "Metallurgical Engg & Materials Science", "Engineering Physics"]
sci = ["Chemistry", "Physics", "Mathematics", "Earth Sciences", "Biosciences & Bioengg"]
dept = np.where(deg == "MBA", "SJM School of Management",
                np.where(deg == "M.Des", "IDC School of Design",
                         np.where(deg == "M.Sc", rng.choice(sci, N),
                                  rng.choice(eng, N, p=[0.2, 0.18, 0.18, 0.13, 0.12, 0.08, 0.07, 0.04]))))
dept = np.where(rng.random(N) < 0.065, "", dept)                       # ~93% filled
hostel = np.array([f"Hostel {k}" for k in rng.integers(1, 19, N)], dtype=object)
hostel[rng.random(N) < 0.13] = "Other"
hostel[rng.random(N) < 0.04] = ""
gender = np.where(rng.random(N) < np.clip(0.06 + 0.004 * (cy - 1965), 0.06, 0.22), "F", "M")
grad_age = pd.Series(deg).map({"B.Tech": 22, "Dual Degree": 23, "M.Tech": 24, "M.Sc": 23, "PhD": 28,
                               "MBA": 25, "M.Des": 24}).to_numpy()
birth = cy - grad_age - rng.integers(0, 3, N)
ug = np.isin(deg, ["B.Tech", "Dual Degree"])
p_abroad = 0.14 + 0.10 * np.isin(dept, eng[:2]) + 0.07 * ((cy >= 1975) & (cy <= 2005)) + 0.04 * np.isin(deg, ["PhD", "M.Sc"])
abroad = rng.random(N) < p_abroad
country = np.where(abroad, rng.choice(["USA", "UK", "Singapore", "UAE", "Canada", "Germany", "Australia"], N,
                                      p=[0.62, 0.07, 0.08, 0.07, 0.07, 0.04, 0.05]), "India")
city_tier = np.where(abroad, "Abroad", rng.choice(["Metro", "Tier-2", "Other"], N, p=[0.6, 0.25, 0.15]))
mumbai = (city_tier == "Metro") & (rng.random(N) < 0.45)

aff = rng.normal(size=N) + 0.2 * ug
habit = rng.normal(size=N)
cap = rng.normal(size=N) + 0.4 * abroad
life = rng.random(N) < sig(-0.5 + 0.6 * aff + 0.3 * ug + 0.2 * (cy < 2000))
life_since = np.where(rng.random(N) < 0.8, cy, cy + rng.integers(1, 15, N))
life_since = np.minimum(life_since, 2026)
has_email = rng.random(N) < sig(1.8 - 0.03 * np.maximum(2026 - cy - 20, 0) + 0.4 * aff)
has_phone = rng.random(N) < 0.78

# ------------------------------------------------------------ yearly simulation
T = len(YEARS)
gave = np.zeros((N, T), bool)
amt = np.zeros((N, T))
batch_ids = cy
gifts, events, asks, emails = [], [], [], []
ever = np.zeros(N, bool)
for k, y in enumerate(YEARS):
    ysg = y - cy
    e = ysg >= 1
    milestone = np.isin(ysg, [10, 20, 25, 30, 40, 50])
    # engagement (portal era from 2015)
    ev_reg = np.zeros(N, int); ev_att = np.zeros(N, int); reun = np.zeros(N, bool)
    if y >= 2015:
        ev_reg = rng.poisson(np.exp(-2.4 + 0.7 * aff + 0.5 * mumbai + 0.3 * life)) * e
        ev_att = rng.binomial(ev_reg, 0.6)
        reun = e & milestone & (rng.random(N) < sig(-1.0 + 0.9 * aff + 0.4 * ~abroad))
        for i in np.where(ev_reg > 0)[0]:
            for d, att in zip(dates_in_year(y, ev_reg[i]), np.arange(ev_reg[i]) < ev_att[i]):
                events.append((i, d, rng.choice(["Alumni Day", "Chapter Meet", "Webinar", "Campus Visit Day",
                                                 "Roadshow", "Hostel Night"]), "Attended" if att else "Registered"))
        for i in np.where(reun)[0]:
            label = {25: "Silver Jubilee", 50: "Golden Jubilee"}.get(int(ysg[i]), f"{int(ysg[i])}-Year")
            events.append((i, pd.Timestamp(f"{y}-12-{rng.integers(15, 28)}") if y < 2026 else dates_in_year(y, 1)[0],
                           f"{label} Reunion {y}", "Attended"))
        ev_att = ev_att + reun
    # asks
    appeal = e & has_email & (y >= 2015)
    phon = e & has_phone & ~abroad & (y >= 2016) & (rng.random(N) < 0.10 + 0.08 * ever)
    reached = phon & (rng.random(N) < 0.45)
    meet = e & (rng.random(N) < np.where(ever, 0.10 * sig(cap), 0.004))     # mostly after a first gift
    for i in np.where(appeal)[0]:
        asks.append((i, dates_in_year(y, 1)[0], "Email appeal", ""))
    for i in np.where(phon)[0]:
        asks.append((i, dates_in_year(y, 1)[0], "Phonathon", "Y" if reached[i] else "N"))
    for i in np.where(meet)[0]:
        asks.append((i, dates_in_year(y, 1)[0], "Meeting", ""))
    if y >= 2016:
        sent = np.where(appeal, 12, 0)
        op = rng.binomial(sent, sig(-1.4 + 0.6 * aff))
        cl = rng.binomial(op, sig(-1.8 + 0.4 * aff))
        for i in np.where(sent > 0)[0]:
            emails.append((i, pd.Timestamp(f"{y}-12-31") if y < 2026 else END, sent[i], op[i], cl[i]))
    # peer effect: batch giving last year
    if k:
        s = pd.Series(gave[:, k - 1].astype(float)).groupby(batch_ids)
        rate = ((s.transform("sum") - gave[:, k - 1]) / np.maximum(s.transform("count") - 1, 1)).to_numpy()
        overall = gave[:, k - 1][e].mean() if e.any() else 0
    else:
        rate = np.zeros(N); overall = 0
    g1 = gave[:, k - 1] if k else np.zeros(N, bool)
    g2 = gave[:, k - 2] if k > 1 else np.zeros(N, bool)
    band = (ysg >= 25) & (ysg <= 29)
    z = (-6.85 + 2.7 * g1 + 0.6 * g2 + 0.8 * habit + 0.55 * aff + 1.3 * abroad + 0.3 * life + 0.45 * cap
         + 1.3 * band + 0.6 * (ysg == 25) + 1.0 * (ysg == 50) + 0.4 * milestone
         + 0.35 * reached + 0.15 * np.minimum(ev_att, 3) + 0.5 * reun + 0.4 * meet
         + 2.0 * (rate - overall) + 0.25 * appeal + rng.normal(0, 0.6, N))
    gk = e & (rng.random(N) < sig(z))
    mu = np.log(4000) + 0.5 * cap + 0.8 * abroad + 0.5 * band + 0.3 * habit
    mu = np.where(g1, 0.6 * np.log(np.maximum(amt[:, k - 1], 500)) + 0.4 * mu, mu)
    a = np.round(np.exp(rng.normal(mu, 0.8)), -2)
    big = gk & (cap > 1.2) & (rng.random(N) < 0.04)
    a = np.where(big, a * rng.uniform(15, 60, N), a)
    amt[:, k] = np.where(gk, np.maximum(a, 500), 0)
    gave[:, k] = gk
    ever |= gk
    for i in np.where(gk)[0]:
        yr = int(ysg[i])
        reunion_camp = (yr in (24, 25, 26) and rng.random() < 0.7) or (yr in (49, 50, 51) and rng.random() < 0.7)
        camp = (f"Class of {cy[i]} {'Golden' if yr >= 49 else 'Silver'} Jubilee Campaign" if reunion_camp
                else rng.choice(["Annual Appeal", "Scholarship Drive", "Hostel Renovation", "Department Fund",
                                 "Standalone gift", "Giving Day"], p=[0.25, 0.15, 0.1, 0.1, 0.3, 0.1]))
        purpose = "Standalone" if rng.random() < 0.7 else rng.choice(
            ["Scholarships", "Hostel", "Department", "Research / CoE", "Infrastructure", "Unrestricted"],
            p=[0.3, 0.2, 0.15, 0.05, 0.1, 0.2])
        gifts.append((i, dates_in_year(y, 1)[0], amt[i, k], camp, purpose, "Y" if reunion_camp else "N",
                      rng.choice(["Online", "Cheque", "Bank transfer", "IITBHF (USD converted)"],
                                 p=[0.4, 0.2, 0.2, 0.2]) if abroad[i] else rng.choice(["Online", "Cheque", "Bank transfer"])))

# ------------------------------------------------------------ current-state profile (as exported today)
donor = ever
emp_known = rng.random(N) < np.where(donor, 0.87, 0.62)          # records get updated when someone gives
title_known = emp_known & (rng.random(N) < np.where(donor, 0.95, 0.88))
birth_known = rng.random(N) < np.where(donor, 0.80, 0.72)
marital = np.where(rng.random(N) < np.where(donor, 0.29, 0.05), rng.choice(["Married", "Single"], N, p=[0.9, 0.1]), "")
assigned = (rng.random(N) < np.where(donor, 0.16, 0.007))
portal = rng.random(N) < sig(-1.6 + 0.8 * aff + 0.5 * (cy > 2000))
last_login = np.where(portal, (END - pd.to_timedelta(rng.integers(1, 1100, N), unit="D")).strftime("%Y-%m-%d"), "")
upd = (END - pd.to_timedelta(np.where(donor, rng.integers(1, 700, N), rng.integers(1, 2500, N)), unit="D")).strftime("%Y-%m-%d")
email_status = np.where(has_email, np.where(rng.random(N) < 0.9, "Active", "Bounced"), "None")
alumni = pd.DataFrame({
    "alumni_id": [f"RE-{100000 + i}" for i in range(N)],
    "class_year": cy, "degree": deg, "department": dept, "hostel": hostel, "gender": gender,
    "birth_year": np.where(birth_known, birth, np.nan),
    "country": country, "city_tier": city_tier,
    "life_member": np.where(life, "Y", "N"),
    "life_member_since": np.where(life, [f"{y}-07-15" for y in life_since], ""),
    "employer": np.where(emp_known, rng.choice(["Tata Consultancy Services", "Google", "Reliance", "Infosys", "L&T",
                                                "Microsoft", "Own company", "IIT Bombay", "Goldman Sachs"], N), ""),
    "job_title": np.where(title_known, rng.choice(["Engineer", "Manager", "Director", "VP", "Founder", "Professor",
                                                   "Consultant", "CEO"], N), ""),
    "sector": np.where(rng.random(N) < 0.03, rng.choice(["Technology", "Finance", "Manufacturing"], N), ""),
    "seniority": "", "founder_or_owner": "", "investor": "",
    "email_status": email_status,
    "email_engaged": np.where((email_status == "Active") & (rng.random(N) < sig(-0.6 + 0.9 * aff)), "Y", "N"),
    "phone_available": np.where(has_phone, "Y", "N"),
    "linkedin_available": np.where(rng.random(N) < sig(0.6 + 0.03 * (cy - 1995)), "Y", "N"),
    "portal_registered": np.where(portal, "Y", "N"), "portal_last_login": last_login,
    "profile_last_updated": upd,
    "profile_completion": np.clip(np.round(45 + 15 * aff + 10 * donor + rng.normal(0, 12, N)), 0, 100),
    "batch_leader": np.where(rng.random(N) < 0.008 + 0.01 * (aff > 1), "Y", "N"),
    "chapter_member": np.where(rng.random(N) < sig(-0.1 + 0.5 * aff + 0.4 * abroad), "Y", "N"),
    "mentoring_preference": np.where(rng.random(N) < sig(-1.6 + 0.6 * aff), "Y", "N"),
    "marital_status": marital,
    "assigned_fundraiser": np.where(assigned, "Y", "N"),
    "do_not_solicit": np.where(rng.random(N) < 0.02, "Y", "N"),
})
ids = alumni["alumni_id"].to_numpy()
pd.DataFrame(gifts, columns=["i", "gift_date", "amount_inr", "campaign", "purpose_l1", "is_reunion_campaign", "gift_type"]) \
    .assign(alumni_id=lambda d: ids[d.i], gift_date=lambda d: pd.to_datetime(d.gift_date).dt.strftime("%Y-%m-%d")) \
    .drop(columns="i")[["alumni_id", "gift_date", "amount_inr", "campaign", "purpose_l1", "is_reunion_campaign", "gift_type"]] \
    .to_csv(OUT / "gifts.csv", index=False)
pd.DataFrame(events, columns=["i", "event_date", "event_name", "status"]) \
    .assign(alumni_id=lambda d: ids[d.i], event_date=lambda d: pd.to_datetime(d.event_date).dt.strftime("%Y-%m-%d")) \
    [["alumni_id", "event_date", "event_name", "status"]].to_csv(OUT / "events.csv", index=False)
pd.DataFrame(asks, columns=["i", "ask_date", "channel", "reached"]) \
    .assign(alumni_id=lambda d: ids[d.i], ask_date=lambda d: pd.to_datetime(d.ask_date).dt.strftime("%Y-%m-%d")) \
    [["alumni_id", "ask_date", "channel", "reached"]].to_csv(OUT / "asks.csv", index=False)
pd.DataFrame(emails, columns=["i", "period_end_date", "sent", "opened", "clicked"]) \
    .assign(alumni_id=lambda d: ids[d.i], period_end_date=lambda d: pd.to_datetime(d.period_end_date).dt.strftime("%Y-%m-%d")) \
    [["alumni_id", "period_end_date", "sent", "opened", "clicked"]].to_csv(OUT / "email_activity.csv", index=False)
alumni.to_csv(OUT / "alumni.csv", index=False)

g = pd.read_csv(OUT / "gifts.csv")
print("alumni", N, "| ever donated", round(donor.mean(), 3), "| life members", round(life.mean(), 3))
print("donor rate abroad vs India:", round(donor[abroad].mean(), 3), round(donor[~abroad].mean(), 3))
print("donor rate life vs not:", round(donor[life].mean(), 3), round(donor[~life].mean(), 3))
first = g.assign(y=g.gift_date.str[:4].astype(int)).groupby("alumni_id").y.min()
fy = pd.Series(cy, index=ids).reindex(first.index)
print("years after graduation at first gift (share):",
      (first - fy).clip(0, 40).value_counts(normalize=True).sort_index().loc[20:32].round(3).to_dict())
print("first gifts 2024-26:", int((first >= 2024).sum()), "| gifts rows", len(g), "| >=1L gifts", int((g.amount_inr >= 1e5).sum()))
for f in ["events", "asks", "email_activity"]:
    print(f, len(pd.read_csv(OUT / f"{f}.csv")))
print("employer filled donors vs non:", round(emp_known[donor].mean(), 2), round(emp_known[~donor].mean(), 2))

