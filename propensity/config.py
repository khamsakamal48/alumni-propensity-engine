"""Every date, threshold and rule the engine uses, in one place, so a reviewer can check them."""
from datetime import date

VERSION = "v1.0"

# ---- Data period -------------------------------------------------------------------------
DATA_END = date(2026, 11, 4)          # last day of gift data used (gifts run to 2026-11-01)

# ---- Model H (history): honest time split ------------------------------------------------
# Train: alumni who had not given by 2021-01-01; label = first gift in 2021-2023.
# Test:  alumni who had not given by 2024-01-01; label = first gift 2024-01-01 .. DATA_END.
H_TRAIN_ASOF = date(2021, 1, 1)
H_TEST_ASOF = date(2024, 1, 1)
LABEL_YEARS = 3

# ---- Model C (current): history + current-state sources ----------------------------------
# Cohort: alumni who had not given by 2026-05-01; label = first gift 2026-05-01 .. DATA_END.
# Netcore features use only sends before the cohort date. Judged by out-of-fold scores,
# because the current sources do not exist for any earlier period.
C_ASOF = date(2026, 5, 1)
NETCORE_FIRST = date(2025, 10, 3)
NETCORE_WINDOW_DAYS = (C_ASOF - NETCORE_FIRST).days   # same window length when scoring today

# ---- Fundraiser ranking: average of the two models' log-odds -------------------------------
# On the May-Nov 2026 cohort Model C finds "other cause" first gifts (40% in its top decile vs
# 13% for Model H) but misses reunion/legacy ones (7% vs 47%); over 2024-26 about half of first
# gifts were reunion/legacy. A fixed 50/50 average keeps both strengths. Not tuned: 70 donors
# cannot support tuning a weight.
BLEND_WEIGHT_H = 0.5
# Today's model learns from first gifts since C_ASOF only (70 in Nov 2026), too few to judge
# ~20 hostels: 12 of H5's 17 went to one scholarship drive and put H5 first. Hostel comes from
# the multi-year history model alone (decided 1 Dec 2026).
C_EXCLUDE = ["hostel", "hostel_give_rate", "hostel_give_rate_5y", "batch_hostel_give_rate", "batch_hostel_give_rate_5y"]

# ---- Targets -----------------------------------------------------------------------------
DONOR_GIFT_TYPES = ("Donation", "PledgePayment", "GiftInKind", "Other")
# Reunion and batch-legacy campaigns do not count towards the major-gift target (#5).
REUNION_CAMPAIGN_REGEX = (r"reunion|jubilee|batch|class of|legacy|\bC ?'?\d{2}\b|"
                          r"\b19[4-9]\d\b|\b20[0-2]\d\b")
MAJOR_THRESHOLDS = {"major_1l": 1e5, "major_10l": 1e6}   # INR, lifetime, non-reunion gifts

# ---- Population --------------------------------------------------------------------------
# An alum enters a cohort only if they graduated at least this many calendar years before the
# snapshot. 15% of 2024-26 "first gifts" were graduating-class gifts ("Class of 2025",
# "Class of 2026 Legacy Project") made in the graduation year, which no alumni history predicts.
MIN_YEARS_OUT = 1

# ---- Feature rules -----------------------------------------------------------------------
REUNION_YEARS = (10, 25, 50)          # decennial, silver and golden jubilee
REUNION_HALF_WIDTH = 2                # "reunion within 2 years"
SMOOTHING_PRIOR = 30                  # pseudo-count for peer giving rates (shrinks small batches)
REUNION_EVENT_REGEX = r"reunion|jubilee|hurrah|decennial"
SENIOR_TITLE_REGEX = (r"\b(founder|co-?founder|ceo|cto|cfo|coo|chief|president|chairman|"
                      r"managing director|md|partner|owner|vp|vice president|svp|evp|director|head)\b")
FOUNDER_REGEX = r"\b(founder|co-?founder|owner|promoter)\b"
METROS = {
    "Mumbai": r"mumbai|bombay|thane|navi mumbai|powai",
    "Bengaluru": r"bengaluru|bangalore",
    "Pune": r"pune",
    "Delhi NCR": r"delhi|gurgaon|gurugram|noida|ghaziabad|faridabad",
    "Hyderabad": r"hyderabad|secunderabad",
    "Chennai": r"chennai|madras",
}
TOP_N_CATEGORIES = 20                 # rarer departments / industries fall into "Other"

# Features excluded on principle, never offered to a model (CLAUDE.md leakage rules + fairness).
EXCLUDED = {
    "notes, opportunities, assigned fundraiser": "leakage: created because someone gave or was about to",
    "marital status": "leakage and privacy",
    "gender": "fairness: a score must not move because of gender; giving rates by gender are reported only",
    "Netcore mail-merge amounts": "they hold the gift amounts",
    "Almabase gift totals": "reconciliation only",
    "Live Alumni star rating / AI predictions": "vendor black box; compared, not used",
    "constituent codes other than Life Member": "Major Donor, Annual Giving etc. are set after giving",
    "employer missing": "officers update employers after donations, so missingness tracks donor status",
}

# ---- Capacity tier: written rules, not a model ------------------------------------------
# Applied in order; the first rule that matches sets the tier. Salary is Live Alumni's
# estimated maximum, converted to USD at market rates, then adjusted for purchasing power
# (propensity/ppp.py, World Bank 2025): an India salary of USD 60k counts as USD 260k, because
# a dollar buys about 4.3x as much in India. Thresholds are in US purchasing power.
CAPACITY_RULES = [
    ("A", "founder or owner of a company with 50+ staff",
     lambda r: r.founder_ever and r.company_size_min >= 51),
    ("A", "salary above USD 250k in US purchasing power",
     lambda r: r.salary_ppp_usd >= 250_000),
    ("A", "senior title at a 10,000+ company and 20+ years since graduation",
     lambda r: r.senior_now and r.company_size_min >= 10_001 and r.yrs_since_grad >= 20),
    ("B", "salary USD 100k-250k in US purchasing power",
     lambda r: r.salary_ppp_usd >= 100_000),
    ("B", "senior title now or in past jobs, and 15+ years since graduation",
     lambda r: (r.senior_now or r.senior_ever) and r.yrs_since_grad >= 15),
    ("C", "has job data below the B thresholds",
     lambda r: r.has_job_data),
    ("U", "no job or salary data: enrichment candidate",
     lambda r: True),
]

# ---- Output ------------------------------------------------------------------------------
SHORTLIST_SIZE = 500
N_REASONS = 5

# ==== v2: next year's new donors (Nov 17 leadership ask) ====================================
# Leadership asked for "this year's" likely first-time donors, learnt from every year of RE
# giving, and to see how the ranking changes when only recent years are used (a hostel signal
# looked driven by an old hostel campaign). v2 stacks one cohort per year: at each snapshot T,
# alumni who had not given yet, labelled by a first gift in the next HORIZON_MONTHS.
V2_VERSION = "v2.0"
HORIZON_MONTHS = 12
STACK_DAY = (11, 4)                   # snapshots on 4 Nov each year, the same day as DATA_END
STACK_FIRST_YEAR = 2007               # earliest snapshot year: 2005-06 had only 66 alumni first gifts each, 2007+ 138 or more
HOLDOUT_YEAR = 2025                   # cohort 2025-11-04 .. 2026-11-04 is the held-out check
# Training windows leadership can switch between: the N most recent yearly cohorts.
# "all" = every cohort from STACK_FIRST_YEAR.
TRAIN_WINDOWS = {"1y": 1, "2y": 2, "3y": 3, "5y": 5, "all": None}
DEFAULT_WINDOW = "all"                # replaced by the window with the best holdout capture
# Peer giving rates over a recent window, so an old one-off campaign fades out of the signal.
PEER_WINDOW_YEARS = 5

# Prominent Companies 2026 research (separate project, current job as of 12 Nov 2026).
PROMINENT_XLSX = ("/home/kamal/OneDrive/Analytics/Alums working in Prominent Companies 2026/"
                  "outputs/IITB_Prominent_Alums_2026.xlsx")
PROMINENT_SHEET = "All Included (A-C)"
PROMINENT_AS_OF = date(2026, 11, 12)
PROMINENT_TABLE = "prominent_alums"
