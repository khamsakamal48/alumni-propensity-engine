# Parameter inventory

Source of truth for the engine's parameters. Add or change rows by pull request. See [business-plan.md](business-plan.md) for roles and rules.


**50 parameters: 22 usable from Raiser's Edge today, 15 need the Almabase load or an extract, 11 need enrichment or extraction, and 2 need research or taxonomy work.**

Where to find the numbers:

- **RE** counts are living alumni in Raiser's Edge, shown as *all / donors / non-donors*. The base is 75,320 / 6,877 / 68,443.
- **AB** counts are Almabase profiles (103,759, not yet matched to alumni).
- "0" means checked and absent.

| # | Parameter | Mode | Source | Coverage | Role | Action |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Class year | Academic | RE | 74,029 / 6,519 / 67,510 | Core | Use |
| 2 | Degree | Academic | RE | 73,978 / 6,514 / 67,464 | Core | Use |
| 3 | Department | Academic | RE | 70,332 / 6,452 / 63,880 | Core | Use |
| 4 | Hostel | Academic | RE | 72,366 / 6,484 / 65,882 | Core | Clean 9,526 "Other" |
| 5 | Years since graduation, reunion-year flag | Academic | Derived | about 74,000 | Core | Derive |
| 6 | Multiple IITB degrees | Academic | RE | not yet measured | Feature | Derive |
| 7 | Birth year / age | Demographic | RE + AB | 54,683 / 5,475 / 49,208 | Feature + imputed flag | Impute the rest |
| 8 | Gender | Demographic | RE | 75,318 | Core | Use |
| 9 | Country (India vs abroad) | Location | RE + AB | 75,217 / 6,819 / 68,398 | Core | Verify freshness |
| 10 | City (metro tier) | Location | RE + AB | 61,013 / 5,649 / 55,364 | Feature | Use |
| 11 | Marital status, spouse | Demographic | RE | 5,644 / 1,978 / 3,666 | Excluded (donor-biased) | Pitch only |
| 12 | Current employer | Career | RE + AB | RE 49,145 / 5,935 / 43,210; AB 48,666 | Feeds #15; missing flag only if backtest holds (donor-biased) | Reconcile RE vs AB, enrich |
| 13 | Job title | Career | RE + AB | RE 43,367 / 5,669 / 37,698; AB 39,736 | Feature | Enrich |
| 14 | Seniority level | Career | Derived from title | 0 | Feature | Derive + enrich |
| 15 | Sector / industry | Career | LLM classification of each distinct employer | 0 (existing AB field, 2,147, not used) | Current: propensity feature. History: capacity | Classify about 40k employers, validate on sample |
| 16 | Founder / owner / promoter | Capacity | RE + AB job titles, enrichment | RE 3,371 alumni; AB 2,941 | Capacity | Derive from titles, enrich |
| 17 | Investor (angel, VC, PE) | Capacity | — | 0 | Feature once enriched | Enrich |
| 18 | Employer size or valuation | Capacity | LLM employer classification | 0 | Capacity | Same pass as #15 |
| 19 | Net-worth band (A/B/C/CoW) | Capacity | donor-research skill | Shortlist only | Ask amount | Run on top N |
| 20 | Spouse company and profession | Capacity | AB | about 2,000–3,000 | Pitch only | Load |
| 21 | Lifetime giving, gift count, recency | Philanthropic | RE gifts | 6,877 donors | Label (target 2), upgrade model | Use |
| 22 | Life Member | Philanthropic | RE + AB | RE 32,990 / 3,617 / 29,373 | Core | Use |
| 23 | Events registered (count, names) | Experiential | AB | AB 10,814 with names | Feature | Load |
| 24 | Reunion attendance | Experiential | AB event names | in #23 | Feature | Derive |
| 25 | Roadshow / chapter meet attendance | Experiential | Event sheets | 0 loaded | Feature | Extract |
| 26 | Email status (contactable, bounced) | Communication | AB | AB 102,649 | Core | Load |
| 27 | Email "engaged" flag | Communication | AB | AB 102,649 | Core | Load |
| 28 | Email open / click history | Communication | Email platform | 0 loaded | Core once loaded | Extract |
| 29 | Portal registered, last login | Communication | AB | AB 21,006 / 20,426 | Feature | Load |
| 30 | Profile last updated, completion score | Communication | AB | AB 103,758 | Core + freshness | Load |
| 31 | Phonathon reached | Communication | RE actions | 9,627 / 1,262 / 8,365 | Feature, pre-gift only | Use with date rule |
| 32 | Contact consent (email, call, mail) | Communication | AB | AB 103,759 | Filter, not feature | Load |
| 33 | Batch Leader role | Volunteer | RE relationships | not yet measured | Feature | Derive |
| 34 | Chapter, mentoring preference | Volunteer | AB | AB 51,419 / 20,059 | Feature | Load |
| 35 | Alumni awards | Volunteer | AB | AB 367 | Pitch only | Load |
| 36 | Batch-mates' giving rate | Peer | Derived | about 74,000 | Core | Derive |
| 37 | Hostel-mates' giving rate | Peer | Derived | about 72,000 | Core | Derive |
| 38 | Past gift purpose (L1/L2) | Affinity | RE gifts + Level Mapping v9 | 22% of alumni gifts classified | Affinity label | Re-classify Standalone |
| 39 | Department / hostel link to a live project | Affinity | Derived | about 70,000 | Affinity rule | Derive |
| 40 | Interests, skills | Affinity | AB | AB 2,849 / 6,089 | Pitch only | Load |
| 41 | Outside philanthropy, boards, causes | Affinity | — | 0 | Affinity once enriched | Enrich |
| 42 | Notes, opportunities, assigned fundraiser | Cultivation | RE | 2,645 / 2,298 / 1,565 | Excluded (leakage) | Use for reporting only |
| 43 | Career history (past jobs, years, peak seniority, likely retired) | Capacity | RE + AB | RE 29,510 alumni with 2+ employer rows; AB 29,181 profiles with 2+ jobs | Capacity only | Derive |
| 44 | Exits / liquidity events | Capacity | RE headlines and notes, enrichment | not yet measured (about 160 keyword hits) | Capacity | Extract from CRM text, enrich |
| 45 | Indian company directorships | Capacity | MCA, via a bulk API or Tofler | 0 | Capacity; model feature only if every alum is looked up | Pilot on 500 alumni, then a quarterly batch |
| 46 | Listed-company holdings (promoter, holder above 1%, US insider) | Capacity | BSE/NSE shareholding patterns, SEC Form 4 and proxy statements | 0 | Capacity | Pilot with #45, then a quarterly batch |
| 47 | Scholarship received as a student | Affinity | Institute scholarship office | 0 | Affinity (scholarship cause); feature if the list is complete | Request after the DPDP review |
| 48 | Student roles (Gymkhana, hostel council, sports, cultural) | Affinity | Dean of Student Affairs, Gymkhana | 0 | Affinity (hostel, infrastructure) | Request after the DPDP review |
| 49 | Other degrees (IIM, foreign graduate schools) | Academic | RE `school_list` | 2,434 / 548 / 1,886 | Pitch only | Use |
| 50 | Connectors: batch leader, same batch and hostel, same employer in overlapping years, same batch and department, same city, employer that is an IITB donor | Connection | Derived from RE | Batch leader link 39,482 / 5,665 / 33,817; 1,631 non-donors work or worked at one of 174 donor organisations | Connection layer, not a model feature | Derive in the monthly rescan |

| 51 | Prominent Companies 2026: watchlist company tier and category, seniority band, founder / investor, years at company, estimated pay | Career | Prominent Companies research (Live Alumni + Sales Navigator, 12 Nov 2026) | 28,180 RE lookup IDs (6,239 at a watchlist company) | Feature (v2, leakage-checked) + capacity | Use; refresh with the research |
| 52 | Peer giving over the last 5 years (batch, hostel, batch+hostel, department) | Belonging | Derived from RE gifts | all alumni | Feature (v2) | Derive |

The counts come from read-only SQL on the CRM extract as of the date above. The queries are in the project repository under `recon/`.
