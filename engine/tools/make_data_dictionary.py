"""Input specification for donor_model.py v3: the five files to export and every column.

  python engine/tools/make_data_dictionary.py        writes docs/data-dictionary.md
"""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[2] / "docs" / "data-dictionary.md"
R, O = "Required", "Optional"
RE, AB, EM = "Raiser's Edge", "Almabase", "Email platform"
rows = [
    # alumni.csv
    ("alumni.csv", "alumni_id", R, "Pseudonymous ID, the same in every file (RE Constituent ID)", "Text", "RE-100001", RE, "Join key. No names, emails or phone numbers anywhere."),
    ("alumni.csv", "class_year", R, "Batch: year of first IITB degree", "Year", "1998", RE, "Static input; drives reunion timing"),
    ("alumni.csv", "degree", O, "Degree at IITB", "Text", "B.Tech", RE, "Static input"),
    ("alumni.csv", "department", O, "Department or school", "Text", "Mechanical Engg", RE, "Static input"),
    ("alumni.csv", "hostel", O, "Hostel as a student (clean 'Other' where possible)", "Text", "Hostel 4", RE, "Static input; also hostel-mates' giving rate"),
    ("alumni.csv", "multiple_iitb_degrees", O, "Holds more than one IITB degree", "Y/N", "N", RE, "Static input"),
    ("alumni.csv", "gender", O, "Gender", "Text", "M / F", RE, "Never a model input; used only for the fairness check"),
    ("alumni.csv", "birth_year", O, "Year of birth; blanks are imputed from degree and class year", "Year", "1976", f"{RE} / {AB}", "Static input (age) plus a known/imputed flag"),
    ("alumni.csv", "country", O, "Current country", "Text", "India / USA", f"{RE} / {AB}", "Current value: lives abroad, country group"),
    ("alumni.csv", "city_tier", O, "Metro / Tier-2 / Other / Abroad", "Text", "Metro", f"{RE} / {AB}", "Current value"),
    ("alumni.csv", "life_member", O, "Life Member", "Y/N", "Y", f"{RE} / {AB}", "Dated input if life_member_since is filled, else current value"),
    ("alumni.csv", "life_member_since", O, "Date Life Membership started", "Date", "1998-07-15", RE, "Makes Life Member safe in the back-test"),
    ("alumni.csv", "employer", O, "Current employer", "Text", "Infosys", f"{RE} / {AB}", "Used as 'employer known'; the audit excludes it if filled far more often for donors"),
    ("alumni.csv", "job_title", O, "Current job title", "Text", "Director", f"{RE} / {AB}", "Same rule as employer"),
    ("alumni.csv", "sector", O, "Industry (from enrichment)", "Text", "Technology", "Enrichment", "Input once 30%+ filled"),
    ("alumni.csv", "seniority", O, "Seniority (from enrichment)", "Text", "CXO", "Enrichment", "Input once 30%+ filled"),
    ("alumni.csv", "founder_or_owner", O, "Founder, owner or promoter (from enrichment)", "Y/N", "N", "Enrichment", "Input once 30%+ filled"),
    ("alumni.csv", "investor", O, "Angel, VC or PE investor (from enrichment)", "Y/N", "N", "Enrichment", "Input once 30%+ filled"),
    ("alumni.csv", "email_status", O, "Active / Bounced / None", "Text", "Active", AB, "Current value"),
    ("alumni.csv", "email_engaged", O, "Almabase 'engaged' flag", "Y/N", "Y", AB, "Card only: changes with recent activity, would leak in the back-test"),
    ("alumni.csv", "phone_available", O, "Phone on file", "Y/N", "Y", RE, "Current value"),
    ("alumni.csv", "linkedin_available", O, "LinkedIn profile on file", "Y/N", "Y", f"{RE} / {AB}", "Current value"),
    ("alumni.csv", "portal_registered", O, "Registered on the alumni portal", "Y/N", "Y", AB, "Card only (supply registration dates to make it an input)"),
    ("alumni.csv", "portal_last_login", O, "Last portal login", "Date", "2026-05-02", AB, "Card only: freshness"),
    ("alumni.csv", "profile_last_updated", O, "Almabase Profile Last Updated", "Date", "2025-11-20", AB, "Card only: freshness"),
    ("alumni.csv", "profile_completion", O, "Profile completion score", "0-100", "65", AB, "Card only"),
    ("alumni.csv", "batch_leader", O, "Batch Leader role", "Y/N", "N", f"{RE} relationships", "Current value"),
    ("alumni.csv", "chapter_member", O, "Chapter member or chapter preference", "Y/N", "Y", AB, "Current value"),
    ("alumni.csv", "mentoring_preference", O, "Open to mentoring", "Y/N", "N", AB, "Current value"),
    ("alumni.csv", "marital_status", O, "Marital status", "Text", "Married", RE, "Never a model input (recorded mostly for donors)"),
    ("alumni.csv", "assigned_fundraiser", O, "Has an assigned fundraiser", "Y/N", "N", RE, "Never a model input (exists mostly because someone gave)"),
    ("alumni.csv", "do_not_solicit", O, "Asked not to be contacted for fundraising (from contact consent)", "Y/N", "N", f"{AB} consent / {RE}", "Filter: listed as 'Do not solicit', never in an ask list"),
    ("alumni.csv", "deceased", O, "Deceased", "Y/N", "N", RE, "Filter: removed before scoring"),
    # gifts.csv
    ("gifts.csv", "alumni_id", R, "Donor's ID", "Text", "RE-100001", RE, "Join key"),
    ("gifts.csv", "gift_date", R, "Date of the gift", "Date", "2023-12-18", RE, "Giving history before each snapshot; outcome after it"),
    ("gifts.csv", "amount_inr", R, "Amount in INR (convert IITBHF USD gifts)", "Number", "25000", f"{RE} + IITBHF", "Giving history and both targets"),
    ("gifts.csv", "campaign", O, "Campaign or appeal name", "Text", "Class of 1998 Silver Jubilee Campaign", RE, "Reunion campaigns detected from 'reunion' or 'jubilee' if the next column is absent"),
    ("gifts.csv", "purpose_l1", O, "Level Mapping L1 purpose ('Standalone' if unclassified)", "Text", "Scholarships", "Level Mapping v9/v10", "Affinity: likely cause and causes supported"),
    ("gifts.csv", "is_reunion_campaign", O, "Gift belongs to a reunion campaign", "Y/N", "N", "Level Mapping", "Excluded from the major-gift target"),
    ("gifts.csv", "gift_type", O, "Cash / Online / Pledge payment / Life Membership ...", "Text", "Online", RE, "Types listed in exclude_gift_types are ignored"),
    # events.csv
    ("events.csv", "alumni_id", R, "Alum's ID", "Text", "RE-100001", AB, "Join key"),
    ("events.csv", "event_date", R, "Event date", "Date", "2024-12-20", AB, "Events before each snapshot"),
    ("events.csv", "event_name", O, "Event name", "Text", "Silver Jubilee Reunion 2024", AB, "Reunions detected from 'reunion' or 'jubilee'"),
    ("events.csv", "status", O, "Registered / Attended", "Text", "Attended", AB, "Registered-only counted separately"),
    # asks.csv
    ("asks.csv", "alumni_id", R, "Alum's ID", "Text", "RE-100001", RE, "Join key"),
    ("asks.csv", "ask_date", R, "Date the alum was asked or contacted", "Date", "2025-03-04", f"{RE} actions / appeals", "Asks before each snapshot; separates 'never asked' from 'asked, did not give'"),
    ("asks.csv", "channel", O, "Email appeal / Phonathon / Meeting / Letter", "Text", "Phonathon", RE, "Counts by channel"),
    ("asks.csv", "reached", O, "For calls: was the alum reached", "Y/N", "Y", RE, "Phonathon conversations"),
    # email_activity.csv
    ("email_activity.csv", "alumni_id", R, "Alum's ID", "Text", "RE-100001", EM, "Join key"),
    ("email_activity.csv", "period_end_date", R, "Date of the send, or end of the month or year summarised", "Date", "2025-12-31", EM, "Any granularity works"),
    ("email_activity.csv", "sent", R, "Emails sent in the period", "Number", "12", EM, "Open and click rates, last 12 months"),
    ("email_activity.csv", "opened", O, "Emails opened", "Number", "5", EM, ""),
    ("email_activity.csv", "clicked", O, "Emails clicked", "Number", "1", EM, ""),
]
df = pd.DataFrame(rows, columns=["file", "column", "required", "description", "format", "example", "source", "how_the_engine_uses_it"])
lines = ["# Data dictionary", "",
         "The files `engine/donor_model.py` reads, and every column. Only `alumni.csv` and `gifts.csv` are required.",
         "Generated by `engine/tools/make_data_dictionary.py`: edit that script, not this page.", ""]
for f, part in df.groupby("file", sort=False):
    lines += [f"## {f}", "", "| Column | Required | Description | Format | Example | Source | How the engine uses it |",
              "|---|---|---|---|---|---|---|"]
    for r in part.itertuples():
        cells = [f"`{r.column}`", r.required, r.description, r.format, r.example, r.source, r.how_the_engine_uses_it]
        lines.append("| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |")
    lines.append("")
OUT.write_text("\n".join(lines), encoding="utf-8")
print(len(df), "columns across", df.file.nunique(), "files;", (df.required == R).sum(), "required ->", OUT)
