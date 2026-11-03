# Engine (version 3)

Scores every living alum on two questions, from data IIT Bombay already holds:

1. **Will they give anything in the coming window?** (propensity)
2. **Will they give Rs 1 lakh or more, outside reunion and batch campaigns?** (major-gift potential)

Before scoring, it back-tests itself: it learns only from data before a cutoff date, then checks how well it found the alumni who actually gave afterwards. Models are logistic regression and gradient boosting, plus their average. Every score comes with a plain-words "why this score".

The research behind it is in [`docs/research-report.html`](../docs/research-report.html). The input files and columns are in [`docs/data-dictionary.md`](../docs/data-dictionary.md).

## Files

| File | What it is |
|---|---|
| `donor_model.py` | The model: data check, back-test, training, scoring, explanations |
| `extract_from_re.py` | Read-only extraction from `re_data` into `real_data/` |
| `config.json` | Settings for the dummy data (24-month window, cutoff 2024-01-01) |
| `config_real.json` | Settings for the real extract (12-month window, cutoff 2025-01-01) |
| `tools/generate_dummy_data.py` | Builds 20,000 fictitious alumni in `data/` |
| `tools/make_data_dictionary.py` | Rebuilds `docs/data-dictionary.md` |

`data/`, `real_data/`, `outputs/` and `outputs_real/` are created when you run the scripts. Git ignores all four: never commit them.

## Setup (once)

```
pip install pandas scikit-learn openpyxl psycopg2-binary
```

For the real data, copy `.env.example` to `.env` in the repo root and fill in `PGHOST`, `PGPORT`, `PGDATABASE` and `PGUSER`. Put the password either in that `.env` as `PGPASSWORD` or in your own pgpass file (`%APPDATA%\postgresql\pgpass.conf` on Windows). The script connects read-only.

## Run on dummy data

From the repo root:

```
python engine/tools/generate_dummy_data.py
python engine/donor_model.py --check
python engine/donor_model.py
```

## Run on the real data

```
python engine/extract_from_re.py
python engine/donor_model.py --config engine/config_real.json --check
python engine/donor_model.py --config engine/config_real.json
```

The extraction takes a few minutes. The check takes about a minute; training on about 74,000 alumni takes about 20 minutes. Results go to `engine/outputs_real/`.

## What the check and the run produce

`--check` reads the files, reports rows, date ranges and unmatched IDs, and writes `data_audit.csv`. For every profile column it compares how often it is filled for donors and for non-donors, then gives it a role:

| Role | Rule |
|---|---|
| Core | Fixed facts (batch, degree, department, hostel, birth year) and current values that pass the audit |
| Excluded | A current value filled more than 1.25 times as often for donors: it was probably recorded because they gave, so it would leak the answer (employer, job title) |
| Pitch only | Under 30% filled; shown to fundraisers, not modelled |
| Card only | Moves with recent activity (Almabase engaged, portal login, profile last updated); shown on the list, never modelled |
| Never used | Gender (fairness check only), marital status, assigned fundraiser |

The full run writes:

| File | What to look at |
|---|---|
| `model_report.txt` | The back-test. Three input sets: **Strict** (fixed facts and dated history), **Audited** (what the final model uses) and **Unaudited** (every column, to show how much leakage would flatter the result). Headline: the share of first-time donors the model placed in its top 10%. |
| `scored_alumni.csv` | One row per alum, best first: both scores and deciles, priority group, expected gift, suggested ask band, likely cause, reunion in window, freshness dates and the reason |
| `backtest_results.csv` | Every back-test number |
| `backtest_deciles.csv` | Who actually gave, by score decile, for every model, input set and group: average score, actual rate, lift and the share of donors found so far |
| `data_audit.csv` | The audit |
| `fairness_check.csv` | How scores fall by gender |

Priority groups: **Donor Relations** (likely, high capacity), **Cultivate** (capacity, less likely now), **Annual giving** (likely, smaller gifts), **Steward**, and **Do not solicit** (opted out of fundraising contact). The ask band is a rule of thumb for a first conversation; Donor Research SOP bands always override it.

## Data rules in the real extract

- Living alumni: individual constituents with an active `Alumni` code, not deceased or inactive, with a valid IITB batch year (73,751 on 14 Oct 2026).
- Pledges are ignored. Donations, pledge payments, gifts in kind and 'Other' gifts count (5,732 alumni have given).
- 'HF Funds Raised but not received' gifts count: the donor has given to the US Heritage Foundation.
- Reunion registration fees are dropped. Reunion and batch-legacy gifts are kept but excluded from the major-gift target.
- Events come from the `Events Attended` custom field, which starts in May 2022. That is why the real run uses a 12-month window and a 2025 cutoff.
- Almabase joins on **System Record Id** (= `constituent_list.id`). Its "Constituent Id" holds the Raiser's Edge `lookup_id`. See [`docs/re-data-notes.md`](../docs/re-data-notes.md).
- Employer and job title leave the database only as "known / not known", never as names.

## Settings (`config*.json`)

| Setting | Meaning |
|---|---|
| `window_months` | Prediction window |
| `backtest_cutoff`, `training_snapshots` | Back-test learns only from data before the cutoff, from this many yearly snapshots |
| `major_gift_threshold_inr` | Major-gift definition (Rs 1 lakh) |
| `static_columns`, `current_state_columns`, `activity_columns`, `never_use_columns` | Which columns may be inputs, and how |
| `audit` | Pitch-only threshold, missing-flag threshold, donor-bias ratio |
| `priority_top_share`, `capacity_top_share`, `capacity_min_major_score` | Priority group cut-offs |
