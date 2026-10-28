"""
Build the model's input files from the re_data Postgres database (read-only).

  python extract_from_re.py            writes real_data/alumni.csv, gifts.csv, events.csv, asks.csv

Connection: PGHOST, PGPORT, PGDATABASE and PGUSER come from the environment or from the
repo's local .env file (copy .env.example; .env is gitignored). The password comes from
PGPASSWORD in that .env or from your own pgpass file (%APPDATA%\\postgresql\\pgpass.conf).
Nothing about the connection is stored in this file.
Only pseudonymous Raiser's Edge constituent IDs and attributes leave the database:
no names, emails, phone numbers or employer names. real_data/ is gitignored: never commit it.

Rules agreed with the team (13 Oct 2026):
- Living alumni = individual constituents with an active 'Alumni' code, not deceased or inactive.
- Pledges are ignored. Pledge payments, donations, gifts in kind and 'Other' gifts count.
- 'HF Funds Raised but not received' gifts count: the donor has given to the US Heritage Foundation.
- Reunion registration fees are not donations and are dropped.
- Events exist only from May 2022 ('Events Attended' custom field).
- Life Membership has no start date, so it is a current value.
"""
import os
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg2

warnings.filterwarnings("ignore")
HERE = Path(__file__).parent
OUT = HERE / "real_data"
IITB = "Indian Institute of Technology Bombay"


def load_env(path=HERE.parent / ".env"):
    """Read PG* settings from the repo's .env into the environment; values already set win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            key = key.strip()
            if sep and key.startswith("PG") and not key.startswith("#"):
                os.environ.setdefault(key, value.strip().strip('"').strip("'"))


def connect():
    load_env()
    missing = [k for k in ("PGHOST", "PGDATABASE", "PGUSER") if not os.environ.get(k)]
    if missing:
        sys.exit(f"Set {', '.join(missing)} in the repo's .env file (copy .env.example) or in your environment.")
    conn = psycopg2.connect(connect_timeout=15)            # libpq reads PGHOST, PGPORT, PGDATABASE, PGUSER, password
    conn.set_session(readonly=True, autocommit=True)
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = '300s'")
    return conn


def frame(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


ALUMNI = """
  select c.id from constituent_list c join constituent_code_list k on k.constituent_id = c.id
  where k.description = 'Alumni' and not coalesce(k.inactive, false)
    and c.type = 'Individual' and not coalesce(c.deceased, false) and not coalesce(c.inactive, false)
  group by c.id"""


def txt(v):
    """Text value, with None / NaN as empty string."""
    return "" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)


def degree_group(s):
    s = txt(s).lower()
    if "dual" in s:
        return "Dual Degree"
    if "b.tech" in s or "b. tech" in s or "bachelor of technology" in s:
        return "B.Tech"
    if "m.tech" in s or "master of technology" in s:
        return "M.Tech"
    if "ph.d" in s or "phd" in s or "doctor" in s:
        return "PhD"
    if "executive" in s and ("business" in s or "m.b.a" in s):
        return "EMBA"
    if "m.b.a" in s or "business administration" in s or "mba" in s:
        return "MBA"
    if "m.des" in s or "design" in s:
        return "M.Des"
    if "m.sc" in s or "master of science" in s:
        return "M.Sc"
    if "m.phil" in s:
        return "M.Phil"
    if "b.sc" in s or "bachelor of science" in s:
        return "B.Sc"
    if "diploma" in s or "p.g.d" in s:
        return "PG Diploma"
    return "Other" if s.strip() else ""


METROS = {"delhi", "new delhi", "gurgaon", "gurugram", "noida", "bengaluru", "bangalore", "chennai", "hyderabad",
          "secunderabad", "kolkata", "calcutta", "pune", "ahmedabad"}
MUMBAI = {"mumbai", "bombay", "thane", "navi mumbai", "new mumbai", "kalyan", "panvel"}


def city_tier(city, country):
    ctry = txt(country).strip().lower()
    if ctry and ctry != "india":
        return "Abroad"
    c = txt(city).strip().lower()
    if not c:
        return ""
    if c in MUMBAI:
        return "Mumbai region"
    if c in METROS:
        return "Other metro"
    return "Rest of India"


SECTOR_RULES = [
    ("Technology", r"software|internet|information technology|computer|semiconductor|telecom|it services|electronics|data"),
    ("Finance", r"financ|bank|invest|venture|capital|insurance|account"),
    ("Education & Research", r"educat|research|academ|e-learning"),
    ("Consulting", r"consult"),
    ("Manufacturing & Engineering", r"manufactur|automotive|mechanical|industrial|construction|chemical|oil|energy|"
                                    r"mining|steel|metal|aviation|aerospace|machinery|civil|utilities|renewable"),
    ("Healthcare & Pharma", r"health|pharma|biotech|medical|hospital"),
    ("Government & Public", r"government|public|defen|military|non-profit|nonprofit"),
]


def sector_group(s):
    s = txt(s).lower()
    if not s.strip():
        return ""
    for name, pat in SECTOR_RULES:
        if re.search(pat, s):
            return name
    return "Other"


def seniority_from_title(t):
    t = txt(t).lower()
    if not t.strip():
        return ""
    if re.search(r"retired", t):
        return "Retired"
    if re.search(r"\b(founder|co-founder|cofounder|owner|proprietor|promoter)\b", t):
        return "Founder / Owner"
    if re.search(r"\b(ceo|cto|cfo|coo|cio|chief|president|chairman|managing director|md)\b", t):
        return "CXO / MD"
    if re.search(r"\b(director|vp|vice president|head|partner|principal|general manager|gm|avp)\b", t):
        return "Senior management"
    if re.search(r"\b(professor|faculty|scientist|lecturer|researcher|postdoc)\b", t):
        return "Academic / Research"
    if re.search(r"\b(manager|lead|senior|architect|consultant|specialist)\b", t):
        return "Mid-level"
    return "Early / other"


def main():
    OUT.mkdir(exist_ok=True)
    conn = connect()

    # ---------------------------------------------------------------- alumni
    base = frame(conn, f"""
      select c.id as alumni_id, c.gender, c.birthdate_y, c.address_country, c.address_city, c.marital_status,
             (c.email_address is not null and not coalesce(c.email_do_not_email, false)) as re_email,
             (c.phone_number is not null) as re_phone, (c.online_presence_address is not null) as re_online,
             (c.constituent_assigned_fundraisers_0_id is not null) as assigned
      from constituent_list c where c.id in ({ALUMNI})""")
    school = frame(conn, f"""
      select constituent_id, class_of, degree, majors_0, social_organization from school_list
      where school = '{IITB}' and constituent_id in ({ALUMNI})""")
    school["yr"] = pd.to_numeric(school["class_of"].astype(str).str.extract(r"(\d{4})")[0], errors="coerce")
    school.loc[~school["yr"].between(1950, 2030), "yr"] = np.nan
    school = school.sort_values(["constituent_id", "yr"], na_position="last")
    first = school.groupby("constituent_id").head(1).set_index("constituent_id")
    n_deg = school.groupby("constituent_id").size()
    hostel = (school.assign(h=school["social_organization"].fillna("").str.split(",").str[0].str.strip()
                            .str.replace(r"\s+", " ", regex=True))
              .query("h != '' and h != 'Other' and h != 'Staff Quarter'")
              .groupby("constituent_id")["h"].first())
    codes = frame(conn, f"""
      select constituent_id, description from constituent_code_list
      where not coalesce(inactive, false) and description in ('Life Member') and constituent_id in ({ALUMNI})""")
    life = set(codes["constituent_id"])
    cf = frame(conn, f"""
      select parent_id as constituent_id, category, value from constituent_custom_fields
      where category in ('Chapter', 'Industry') and parent_id in ({ALUMNI})""")
    chapter = cf[(cf.category == "Chapter") & ~cf.value.fillna("").str.strip().str.lower().isin(["", "others", "unknown"])]
    chapter_ids = set(chapter["constituent_id"])
    industry = cf[cf.category == "Industry"].groupby("constituent_id")["value"].first()
    emp = frame(conn, f"""
      select constituent_id, position, is_primary_business, start_y from relationship_list
      where type = 'Employer' and constituent_id in ({ALUMNI})""")
    emp["is_primary_business"] = emp["is_primary_business"].fillna(False).astype(bool)
    emp = emp.sort_values(["constituent_id", "is_primary_business", "start_y"], ascending=[True, False, False])
    emp_first = emp.groupby("constituent_id").head(1).set_index("constituent_id")
    leaders = set(frame(conn, "select distinct relation_id from relationship_list where type = 'Batch Leader'")["relation_id"])
    ab = frame(conn, """
      select distinct on (cid) cid, "Email Status (1)" as email_status, "Is Engaged (1)" as engaged,
             "Is Registered" as registered, "Last Login Date" as last_login, "Profile Last Updated" as updated,
             "Profile Completion Score" as completion, "Can Email" as can_email, "Can Call" as can_call
      from (select *, case when "System Record Id" ~ '^[0-9]{1,15}(\\.0)?$'
                           then regexp_replace("System Record Id", '\\.0$', '')::bigint end as cid
            from almabase_raw) a                         -- System Record Id = RE internal id; 'Constituent Id' = RE lookup_id
      where cid is not null
      order by cid, "Profile Last Updated" desc nulls last""").set_index("cid")
    conn_ids = base["alumni_id"]

    a = pd.DataFrame({"alumni_id": conn_ids})
    a["class_year"] = first["yr"].reindex(conn_ids).to_numpy()
    a["degree"] = first["degree"].reindex(conn_ids).map(degree_group).to_numpy()
    a["department"] = first["majors_0"].reindex(conn_ids).fillna("").str.strip().to_numpy()
    a["hostel"] = hostel.reindex(conn_ids).fillna("").to_numpy()
    a["multiple_iitb_degrees"] = np.where(n_deg.reindex(conn_ids).fillna(0).to_numpy() > 1, "Y", "N")
    a["gender"] = base["gender"].fillna("").to_numpy()
    by = pd.to_numeric(base["birthdate_y"], errors="coerce")
    a["birth_year"] = by.where(by.between(1920, 2010)).to_numpy()
    a["country"] = base["address_country"].fillna("").str.strip().to_numpy()
    a["city_tier"] = [city_tier(ci, co) for ci, co in zip(base["address_city"], base["address_country"])]
    a["life_member"] = np.where(conn_ids.isin(life), "Y", "N")
    a["employer"] = np.where(conn_ids.isin(emp_first.index), "Y", "")              # known or not; no names
    titles = emp_first["position"].reindex(conn_ids)
    a["job_title"] = np.where(titles.fillna("").str.strip() != "", "Y", "")
    a["sector"] = industry.reindex(conn_ids).map(sector_group).fillna("").to_numpy()
    a["seniority"] = titles.map(seniority_from_title).fillna("").to_numpy()
    a["founder_or_owner"] = np.where(a["seniority"] == "Founder / Owner", "Y", np.where(a["seniority"] != "", "N", ""))
    s_ab = ab.reindex(conn_ids)
    st = s_ab["email_status"].fillna("").str.lower()
    a["email_status"] = np.select([st == "contactable", st.str.contains("bounce"), st == "invalid"],
                                  ["Active", "Bounced", "Invalid"],
                                  np.where(base["re_email"].to_numpy(), "Active (RE only)", "None"))
    a["email_engaged"] = np.where(s_ab["engaged"].fillna("").str.startswith("1"), "Y", np.where(s_ab["engaged"].notna(), "N", ""))
    a["phone_available"] = np.where(base["re_phone"].to_numpy(), "Y", "N")
    a["linkedin_available"] = np.where(base["re_online"].to_numpy(), "Y", "N")
    reg = s_ab["registered"].fillna("").str.lower()
    a["portal_registered"] = np.where(reg.isin(["true", "yes", "1"]), "Y", np.where(s_ab["registered"].notna(), "N", ""))
    a["portal_last_login"] = pd.to_datetime(s_ab["last_login"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("").to_numpy()
    a["profile_last_updated"] = pd.to_datetime(s_ab["updated"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("").to_numpy()
    a["profile_completion"] = pd.to_numeric(s_ab["completion"], errors="coerce").to_numpy()
    a["batch_leader"] = np.where(conn_ids.isin(leaders), "Y", "N")
    a["chapter_member"] = np.where(conn_ids.isin(chapter_ids), "Y", "N")
    a["marital_status"] = base["marital_status"].fillna("").to_numpy()
    a["assigned_fundraiser"] = np.where(base["assigned"].to_numpy(), "Y", "N")
    self_denied = (s_ab["can_email"].fillna("").str.contains("Denied by Self") |
                   s_ab["can_call"].fillna("").str.contains("Denied by Self"))
    a["do_not_solicit"] = np.where(self_denied.to_numpy(), "Y", "N")
    a = a[a["class_year"].notna()]
    a["class_year"] = a["class_year"].astype(int)
    a.to_csv(OUT / "alumni.csv", index=False, encoding="utf-8")

    # ---------------------------------------------------------------- gifts
    g = frame(conn, f"""
      select g.constituent_id as alumni_id, g.date::date as gift_date, g.amount_value as amount_inr,
             coalesce(c.description, '') as campaign, coalesce(f.description, '') as fund, g.type as gift_type,
             (lb.parent_id is not null) as legacy_tag
      from gift_list g
      left join campaign_list c on c.id = g.gift_splits_0_campaign_id
      left join fund_list f on f.id = g.gift_splits_0_fund_id
      left join (select distinct parent_id from gift_custom_fields where category = 'Legacy Batch Class') lb on lb.parent_id = g.id
      where g.constituent_id in ({ALUMNI}) and g.type not in ('Pledge', 'MatchingGiftPledge') and g.amount_value > 0""")
    fee = g["campaign"].str.contains(r"registration", case=False)
    g = g[~fee].copy()
    g["is_reunion_campaign"] = np.where(g["legacy_tag"] | g["campaign"].str.contains(
        r"reunion|jubilee|legacy|class of|batch", case=False), "Y", "N")
    g["purpose_l1"] = ""                                   # Level Mapping not available yet
    g = g[g["alumni_id"].isin(a["alumni_id"])]
    g[["alumni_id", "gift_date", "amount_inr", "campaign", "purpose_l1", "is_reunion_campaign", "gift_type", "fund"]] \
        .to_csv(OUT / "gifts.csv", index=False, encoding="utf-8")

    # ---------------------------------------------------------------- events (dated, May 2022 onwards)
    e = frame(conn, f"""
      select parent_id as alumni_id, date::date as event_date, value as event_name
      from constituent_custom_fields where category = 'Events Attended' and date is not null and parent_id in ({ALUMNI})""")
    e["status"] = "Attended"
    e = e[e["alumni_id"].isin(a["alumni_id"])]
    e.to_csv(OUT / "events.csv", index=False, encoding="utf-8")

    # ---------------------------------------------------------------- asks (calls, meetings, emails, solicitations)
    k = frame(conn, f"""
      select constituent_id as alumni_id, date::date as ask_date,
             case when category = 'Phone call' and type = 'Phonathon' then 'Phonathon'
                  when category = 'Phone call' then 'Phone call'
                  when category = 'Meeting' then 'Meeting'
                  when category = 'Email' then 'Email' end as channel,
             case when outcome = 'Successful' then 'Y' when outcome = 'Unsuccessful' then 'N' else '' end as reached
      from action_list where category in ('Phone call', 'Meeting', 'Email') and date is not null
        and constituent_id in ({ALUMNI})
      union all
      select constituent_id, ask_date::date, 'Solicitation', ''
      from opportunity_list where ask_date is not null and constituent_id in ({ALUMNI})""")
    k = k[k["alumni_id"].isin(a["alumni_id"])]
    k.to_csv(OUT / "asks.csv", index=False, encoding="utf-8")
    conn.close()

    print(f"alumni.csv : {len(a):,} living alumni with a class year")
    print(f"gifts.csv  : {len(g):,} gifts from {g['alumni_id'].nunique():,} alumni "
          f"({g['gift_date'].min()} to {g['gift_date'].max()}); dropped {int(fee.sum()):,} registration-fee rows")
    print("             by type:", g["gift_type"].value_counts().to_dict())
    print("             by fund:", g["fund"].value_counts().to_dict())
    print(f"             reunion / batch-campaign gifts: {(g['is_reunion_campaign'] == 'Y').sum():,}")
    print(f"events.csv : {len(e):,} attendances by {e['alumni_id'].nunique():,} alumni ({e['event_date'].min()} to {e['event_date'].max()})")
    print(f"asks.csv   : {len(k):,} asks for {k['alumni_id'].nunique():,} alumni; by channel {k['channel'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
