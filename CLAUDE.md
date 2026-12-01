# Alumni Propensity & Affinity Engine: project context

This file loads automatically in every Claude session started in this folder. Keep it current: when a decision changes, edit it here.

## Goal
IIT Bombay DRF (fundraising) wants to score about 68k non-donor alumni on three things:
- **propensity**: will they give?
- **affinity**: which cause (scholarship, hostel, research, infrastructure…)?
- **capacity**: how much to ask?

The engine must be explainable to the CEO, CFO and COO. No black box.

The pipeline:
1. A monthly rescan scores every alum.
2. A parallel **enrichment loop** fills data gaps.
3. Deep research runs on the shortlist.
4. Fundraisers do the outreach.
5. Outcomes feed back into retraining.

## Where things are
- `docs/business-plan.md`: the plan, and the source of truth. A leadership copy lives in a Claude Doc: https://claude.ai/code/artifact/1e614f2b-74d9-4e96-b47e-acee7d854415
- `docs/parameter-inventory.md`: the 44 parameters with coverage counts
- `recon/0*.sql`: read-only recon queries
- **v1 model:** `notebooks/propensity_v1.ipynb` calls the `propensity/` package. SQL is in `sql/` and every date, threshold and rule is in `propensity/config.py`. The venv is `~/.venvs/propensity`; it lives outside Drive because Drive can't hold symlinks.
- **Other source databases on the server:** `netcore` (table `detailed_report`, linked by email; its `re_id` is empty) and `live_alumni` (table `data`, one row per person × education/award etc.; `Person Constituent ID` = RE lookup_id). Almabase is `re_data.almabase_raw`; its `Constituent Id` = RE `lookup_id`, not `id`. Events come from Almabase `Event Name (1..15)` and are undated.
- **Explorer deployment (Dec 1):** `Dockerfile` + `docker-compose.yml`, steps in `DEPLOY.md`. The image holds code only and reads the run from Postgres at start-up. There is no login (Dec 1: intranet only, few users); nginx serves it at `/propensity-scoring/` and the page uses relative URLs. `requirements-server.txt` pins scikit-learn/LightGBM to the notebook's versions so the pickled models load. The export also carries "Why this cause", "Why the model picked them" and "Who could introduce them". Introducers (`analytics.connections`) are computed for every scored never-donor, not only the shortlist.
- **Signals explorer design:** `PRODUCT.md` (who it is for and what it must prove), `DESIGN.md` + `.impeccable/design.json` (the board-pack visual system: IITB navy band, Source Serif 4 + Schibsted Grotesk self-hosted in `app/assets/`), surface brief in `.impeccable/surfaces/`. `.impeccable/review/` holds screenshots with real names and is gitignored.
- GitHub (private): https://github.com/khamsakamal48/alumni-propensity-engine. Open decisions are issues labelled `decision` (#1–#7).
- **CRM data:** Postgres in docker container `postgres` (localhost:5432, db `re_data`). Credentials are in the local `.env`, which is gitignored. Run queries with `docker exec -i postgres psql -U $PGUSER -d re_data`.
- **Almabase extract:** `Additional Data Points/AlmaBase Data/AB_Data.csv` (103,759 profiles × 637 columns; `Constituent Id` links to RE `constituent_list.lookup_id` (not `id`)). It will become a Postgres table after the leadership review.
- **Campaign taxonomy:** `Additional Data Points/Campaign Grouping/Level Mapping v9.xlsx`. L3 names match `campaign_list.description`.
- **Deep research skill:** `../Alumni HNI Research/Research Process/Donor Relations/donor-research`. It estimates net worth and assigns band A/B/C/CoW.

## Decisions made (Oct 2026)
- **Two targets.**
    1. Any gift.
    2. ₹1L+ lifetime, outside reunion and batch-legacy campaigns. The threshold is still open (issue #5).
    - Reunion timing is a feature, not a label. First gifts spike 25–29 years after graduation.
- **Alumni definition:** constituent code `Alumni`, not deceased. That gives 75,320 alumni.
- **Donor definition (Nov 4):** at least one `gift_list` row of type `Donation`, `PledgePayment`, `GiftInKind` or `Other`. RE pledge rows (`Pledge`, `MatchingGiftPledge`) are ignored because they are inaccurate. That gives 6,128 alumni donors (752 pledge-only alumni are not donors). A separate pledge dataset from Kamal is not needed for v1.
- **Analytics storage (Nov 4):** derived values, features and scores live in a separate database `propensity_analytics` (schema `analytics`) on the 10.199.4.221 server, so they are not recomputed each run. Login `analytics_user` (`ANALYTICS_*` in `.env`) owns the schema and has no access to `re_data`. The CRM login stays read-only. Because they are separate databases, SQL cannot join across them: the notebook reads from `re_data`, joins in Python, and writes to `propensity_analytics`.
- **Almabase load is accepted as is (Nov 4):** the rows and columns missing versus the CSV were dummy data.
- **Live Alumni profiles with no RE match** may be used with whatever they contain (Nov 4).
- **Notebooks may be committed to GitHub,** with outputs stripped.
- **Enrichment** is a separate lightweight `alumni-enrichment` skill that outputs structured fields. `donor-research` runs only on the top N. Enrichment is prioritised by score uncertainty × value.
- **Derived and imputed values** (for example, birth year from the median graduation age) live in a Postgres `analytics` schema with provenance columns (value, is_imputed, method, source, confidence, computed_at). They are never written to the CRM by default. Enrichment output goes to `analytics.enrichment`, and only human-approved fields are written back to the CRM.
- **Leakage:** notes, opportunities, assigned fundraiser and marital status are excluded from training. Actions can be used only if dated before the first gift. Almabase gift totals are for reconciliation only.
- **Models:** logistic regression or gradient-boosted trees with SHAP explanations. Validate on a time split: train on data up to 2023, test on alumni who first gave in 2024–26.
- **Career history and industry:** the whole career (all past jobs) feeds capacity only. The current employer's industry also feeds propensity, if the backtest confirms it. Industry comes from an LLM that classifies each distinct employer against a fixed list, not from the Almabase field. Exit values come from enrichment plus free text already in the CRM.
- **Outside philanthropy** (COO's suggestion, Oct 13): giving to other institutions is an enrichment field (org, cause, role, amount band, year, source URL, confidence) in `analytics.enrichment`. It is used to prioritise deep research and to suggest the pitch cause. It is not a model feature in v1: there is no regular India source, coverage is biased, and it can't be backtested. Sources are quarterly trustee-register matches (990-PF, UK Charity Commission, MCA Section 8, NGO Darpan), yearly philanthropy lists, and `donor-research` (issue #8).
- **Connections layer** (Oct 13): each shortlisted alum gets a ranked list of connectors. The ties are: batch leader, same batch+hostel, overlapping employer, same batch+dept, same city, and an employer that is an IITB donor. The list is not a model input, so cultivation fields are allowed in it (issue #9).
- **MCA directorships / shareholdings** run as a quarterly batch, never inside `donor-research`. They become a model feature only if every alum is covered. A 500-alum pilot comes first (issue #10).
- **Scholarship received and student roles**: request them from the institute after the DPDP review (issue #11).
- **v1 model decisions (Nov 4):**
    - The fundraiser ranking is a fixed 50/50 average of Models H and C (`config.BLEND_WEIGHT_H`). Model C alone misses reunion and legacy donors. Revisit the weight once there are 200 or more recent donors.
    - Leadership sees the backtest split (reunion/legacy vs other first gifts) alongside the blended number. They care most about *who* the model picked and *why*, so the signals explorer (`app/`) is the main leadership view.
    - "Reunion events registered for" is kept. The explorer lets anyone untick a signal and see the list re-rank.
    - Capacity salaries are adjusted for purchasing power parity (World Bank 2025, `propensity/ppp.py`). Thresholds are in US purchasing power.
- **v2 model decisions (Nov 17, after the leadership review):**
    - The question is now "who among never-donors makes a first gift in the **next 12 months**" (`config.HORIZON_MONTHS`). The 2024–26 backtest was a check; v2 ranks today's non-donors.
    - Training stacks one cohort per year (4 Nov, from `STACK_FIRST_YEAR`). The 2025-11-04 cohort is the held-out check (`HOLDOUT_YEAR`).
    - Leadership wants to switch the training window and watch the list re-rank. Windows are pre-built (last 1, 2, 3, 5 years and all years, `TRAIN_WINDOWS`), each tested on the held-out year. There is no live retraining. The default is the window with the best held-out capture.
    - One hostel looked strong because of an old hostel campaign. Kamal did not name it. `propensity/stability.py` finds campaign-driven signals from the data. Peer giving rates also come in a last-5-years form (`*_give_rate_5y`).
    - The **Prominent Companies 2026 research** (`~/OneDrive/Analytics/Alums working in Prominent Companies 2026`) is loaded into `analytics.prominent_alums`. Its job facts are model signals (`pc_*`, leakage-checked) and feed capacity. Its score/tier are never used, because they include past-giving points.
    - **Model type (Nov 19 bake-off):** a 50/50 log-odds blend of logistic regression and shallow LightGBM (depth 3), `modeling.fit(kind="blend")`. 13 model types were tested on two held-out years (2024, 2025). Deeper trees, CatBoost, random forest, EBM and neural networks were no better or worse; neural nets were worst. The blend was never below logistic regression, and it kept logistic's strength on other-cause donors, which trees alone lost in 2025. Its reasons still add up exactly. Model type and default window are chosen on the average of both held-out years, never one.
    - Notebook: `notebooks/propensity_v2_new_donors.ipynb`. The default window fills the tables the app already reads. All windows also go to `*_by_window` tables.
- **Signals explorer v2 (Nov 20, after leadership said they only partly understood v1):**
    - Four tabs that explain themselves without a presenter: What this is, How it was built and tested, The signals, Who to approach. The DAA winner-patterns explorer was the reference.
    - The list covers all scored never-donors (paged, searchable, filterable), not just the top 100. The training-window switch re-ranks everything from the pre-built `*_by_window` tables. The hostel stability heatmap reads `signal_stability`.
    - **Excel export** (`/export`, openpyxl, built in memory): it follows the on-screen filter, window and switched-off signals. It has three sheets: Candidates, with each person's top 5 signals, their share of that person's score and up to 3 talking points; Signal weights; and Read me. It honours Hide names, warns before exporting names, and the filename carries CONFIDENTIAL. Talking points come only from signals that raise the person's chance and are sayable (`explain.PITCHABLE`, `explain.talking_points`). Pay is never a talking point.
    - The v2 notebook also writes `model_bakeoff` (section 5 comparison) and `source_coverage` (the link report). The 13-model-type bake-off of Nov 19 was not saved, so the page describes it in words only.
    - The app reads metrics by meaning (prefix match on `backtest_metrics.test`, plus `backtest_by_window`), never by exact v1 test names.
    - `EXPLORER_PORT` overrides the default port 8765.
    - **Inside the model tab (Nov 20):** the v2 notebook saves the fitted models to `analytics.model_objects`: pickled and base64-encoded, one history model per window plus today's model, with per-leaf training counts and an accuracy-vs-trees curve. `propensity/inside.py` holds the helpers and `app/model_view.py` rebuilds the views. The tab shows a recipe diagram (start, plus checklist, plus 800 trees, plus today's model, equals chance), a checklist scorecard, a tree browser with play, a "why 800 trees" curve, and what the trees ask about most. A full-screen per-alum walkthrough animates the chance through every checklist item, each tree (that alum's path lit) and today's model. The rebuilt score matches the stored score to about 1e-15 log-odds, and the server prints this gap at start-up.
    - The page uses the full screen width (`--gut` padding); it no longer has a 1504px cap.
- **Hostel only from the history model (Dec 1):** today's model (Model C) learns from about 70 first gifts since `C_ASOF`. 12 of H5's 17 went to the Kashyap-UK Memorial Scholarship, which put H5 at the top of Exhibit 13 while the 3-year heatmap had H7 first. Hostel and the hostel giving-rate signals are now excluded from Model C (`config.C_EXCLUDE`). The Hostel and Department panels show the group signal plus its giving-rate signals together. Exhibit 7b (`analytics.group_check`) tests, on held-out 2024 and 2025, whether the model or raw past rates predict first gifts per hostel better. They come out about equal.
- **Salesforce:** prototype outside Salesforce, port later. Claudeforce/Agentforce could host the enrichment agents.

## Known data facts
- `date_modified` in the CRM is mostly a 2024 migration stamp, so it is not a freshness signal.
- 78% of alumni gifts map to "Standalone" in Level Mapping v9, so affinity labels are thin until those are re-classified (issue #3).
- Officers update employment from LinkedIn ad hoc: before city events, after news, and after donations. There is no priority list. As a result 37% of non-donors lack an employer vs 14% of donors, so "employer missing" is donor-biased.
- Donor rate: 20.3% for alumni abroad vs 6.2% in India. 11.0% for Life Members vs 7.7% for non-members.

- About 15% of 2024–26 "first gifts" are graduating-class gifts ("Class of 2025", "Class of 2026 Legacy Project") made in the graduation year. The model leaves new graduates out of every cohort (`config.MIN_YEARS_OUT`).
- About half of 2024–26 first gifts by alumni went to a batch legacy or reunion campaign. Report model results split by this, not only blended.
- Gifts cluster by batch (17 of 70 first gifts in May–Nov 2026 went to one scholarship drive), so cross-validation must hold out whole batches.
- The constituent code `Heritage Foundation` (10,198 alumni) marks Heritage Foundation donors and US residents. Ignore it as a feature. Heritage gifts are already in `gift_list`.

## Rules
- Never commit alumni data, names, CSV/XLSX files, research briefs or credentials (DPDP Act 2023).
- The user (Kamal) wants pushback, not agreement. Ask before making assumptions.

## Next steps
Next steps are the open issues on GitHub. The leadership review of the doc comes first, then the Almabase load (#1).
