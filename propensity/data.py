"""Section 1-2: load every source once and link them into one record per alum.

Link keys
- Almabase  -> RE by lookup_id ("Constituent Id" is the RE lookup ID).
- Live Alumni -> RE by lookup_id, else by a personal or business email that matches exactly one alum.
- Netcore   -> RE by email. An address held by more than one constituent is set aside.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from . import config as C
from .db import query


@dataclass
class Sources:
    alumni: pd.DataFrame          # one row per living alum (index constituent_id)
    school: pd.DataFrame          # IITB degree rows
    gifts: pd.DataFrame           # counting gifts, all constituents
    actions: pd.DataFrame
    relationships: pd.DataFrame
    almabase: pd.DataFrame        # one row per alum, index constituent_id
    live_alumni: pd.DataFrame     # matched profiles, index constituent_id
    live_alumni_unmatched: pd.DataFrame
    email_map: pd.DataFrame       # email -> constituent_id (unique addresses only)
    netcore_range: tuple
    link_report: pd.DataFrame = field(default=None)
    prominent: pd.DataFrame = field(default=None)   # Prominent Companies 2026, index constituent_id
    _netcore_cache: dict = field(default_factory=dict, repr=False)

    def netcore(self, start: date, end: date) -> pd.DataFrame:
        """Netcore activity per alum for sends in [start, end). Held in memory only."""
        key = (start, end)
        if key not in self._netcore_cache:
            nc = query("netcore.sql", db="netcore", start=str(start), end=str(end))
            nc = nc.merge(self.email_map, on="email", how="inner")
            agg = nc.groupby("constituent_id")[["n_sent", "n_opened", "n_clicked",
                                                 "n_hard_bounce", "n_unsub"]].sum()
            self._netcore_cache[key] = agg
        return self._netcore_cache[key]


def _dedupe_almabase(ab: pd.DataFrame) -> pd.DataFrame:
    ab = ab.copy()
    ab["_reg"] = ab["is_registered"].eq("Yes")
    ab["_n_ev"] = ab["events"].map(lambda e: len(e) if isinstance(e, list) else 0)
    ab = ab.sort_values(["_reg", "profile_completion", "_n_ev"], ascending=False)
    return ab.drop_duplicates("constituent_id").drop(columns=["_reg", "_n_ev"]).set_index("constituent_id")


def load_sources(verbose: bool = True, prominent: str | None = None) -> Sources:
    """prominent: None (v1), "analytics" (read analytics.prominent_alums) or "workbook" (read
    the research xlsx directly, e.g. before the one-off analytics load)."""
    say = print if verbose else (lambda *a, **k: None)

    alumni = query("alumni.sql")
    alumni["lookup_id"] = alumni["lookup_id"].astype(str)
    alumni = alumni.set_index("constituent_id")
    say(f"alumni (living): {len(alumni):,}")

    school = query("school.sql")
    school = school[school["constituent_id"].isin(alumni.index)]
    school["class_of"] = pd.to_numeric(school["class_of"], errors="coerce")
    gifts = query("gifts.sql")
    gifts["gift_date"] = pd.to_datetime(gifts["gift_date"])
    gifts["amount"] = pd.to_numeric(gifts["amount"], errors="coerce").fillna(0.0)
    actions = query("actions.sql")
    actions["action_date"] = pd.to_datetime(actions["action_date"])
    rel = query("relationships.sql")
    for c in ("relation_id", "start_y", "end_y"):
        rel[c] = pd.to_numeric(rel[c], errors="coerce")
    alumni["birthdate_y"] = pd.to_numeric(alumni["birthdate_y"], errors="coerce")

    # --- emails: keep addresses that belong to exactly one constituent
    em = query("emails.sql").drop_duplicates()
    owners = em.groupby("email")["constituent_id"].nunique()
    shared = owners[owners > 1].index
    email_map = em[~em["email"].isin(shared)].drop_duplicates("email")
    email_map = email_map[email_map["constituent_id"].isin(alumni.index)]

    lk = alumni.reset_index()[["constituent_id", "lookup_id"]]

    # --- Almabase
    ab = query("almabase.sql")
    ab["lookup_id"] = ab["lookup_id"].astype(str)
    ab_raw_n = ab["lookup_id"].nunique()
    ab = ab.merge(lk, on="lookup_id", how="inner")
    almabase = _dedupe_almabase(ab)
    for c in ("registration_date", "last_login_date"):
        almabase[c] = pd.to_datetime(almabase[c])

    # --- Live Alumni: lookup_id first, then unique email
    la = query("live_alumni.sql", db="live_alumni")
    la["lookup_id"] = la["lookup_id"].astype(str).str.replace(r"\.0$", "", regex=True)
    by_id = la.merge(lk, on="lookup_id", how="left")
    rest = by_id[by_id["constituent_id"].isna()].drop(columns="constituent_id")
    e2c = email_map.set_index("email")["constituent_id"]
    rest["constituent_id"] = rest["email"].map(e2c).fillna(rest["business_email"].map(e2c))
    rest["link"] = "email"
    hit = by_id[by_id["constituent_id"].notna()].assign(link="lookup_id")
    la_all = pd.concat([hit, rest[rest["constituent_id"].notna()]])
    la_all["constituent_id"] = la_all["constituent_id"].astype("int64")
    # one profile per alum: prefer a lookup_id link, then the one with salary data
    la_all["_has_sal"] = la_all["salary_max_usd"].notna()
    la_all = (la_all.sort_values(["link", "_has_sal"], ascending=[False, False])
                    .drop_duplicates("constituent_id").drop(columns="_has_sal")
                    .set_index("constituent_id"))
    la_unmatched = rest[rest["constituent_id"].isna()].drop(columns="constituent_id")

    nc_range = tuple(query("netcore_range.sql", db="netcore").iloc[0])

    n = len(alumni)
    report = pd.DataFrame([
        ("Raiser's Edge living alumni", n, 1.0, "master record"),
        ("Almabase profile", len(almabase), len(almabase) / n, f"lookup_id ({ab_raw_n:,} distinct IDs in Almabase)"),
        ("Live Alumni profile", len(la_all), len(la_all) / n,
         f"lookup_id {int((la_all.link == 'lookup_id').sum()):,} + email {int((la_all.link == 'email').sum()):,}"),
        ("Live Alumni, not matched to a living alum", len(la_unmatched), None, "capacity-only list (may include non-alumni RE records)"),
        ("Email addresses usable for matching", len(email_map), None,
         f"{len(shared):,} shared addresses set aside"),
    ], columns=["source", "alumni", "share", "link"])
    pc = None
    if prominent:
        from . import prominent as P
        pc = P.read_from_analytics() if prominent == "analytics" else P.read_workbook()[0]
        pc["lookup_id"] = pc["lookup_id"].astype(str)
        pc = pc.merge(lk, on="lookup_id", how="inner").drop_duplicates("constituent_id").set_index("constituent_id")
        report.loc[len(report)] = ("Prominent Companies 2026 research", len(pc), len(pc) / n,
                                   "RE lookup_id from the research's own RE link")
    say(report.to_string(index=False))

    return Sources(alumni, school, gifts, actions, rel, almabase, la_all, la_unmatched,
                   email_map, nc_range, report, pc)


# ---- giving facts used by labels and features ---------------------------------------------

def first_gift_dates(src: Sources) -> pd.Series:
    return src.gifts.groupby("constituent_id")["gift_date"].min()


def is_reunion_campaign(campaign: pd.Series) -> pd.Series:
    return campaign.fillna("").str.contains(C.REUNION_CAMPAIGN_REGEX, case=False, regex=True)


def netcore_window(as_of: date, src: Sources) -> tuple[date, date]:
    """The Netcore window that ends at the snapshot, same length for training and scoring."""
    last = pd.Timestamp(src.netcore_range[1]).date() + timedelta(days=1)
    end = min(as_of, last)
    return end - timedelta(days=C.NETCORE_WINDOW_DAYS), end
