# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- **Now (Nov 2026):** Kamal (DRF operations) presents the signals explorer on his own laptop to IIT Bombay leadership: the CEO, CFO and COO of the Development & Relations Foundation. They watch, ask "why this person?", and ask for a signal to be switched off. Feedback sessions, not self-serve.
- **Later (about Feb–Mar 2027, undecided):** it may be hosted on a server, where leadership and fundraisers would open it themselves. Design must not depend on a presenter narrating every label.

## Product Purpose
Ranks about 64.6k living non-donor alumni of IIT Bombay by their chance of a first gift. Each person comes with a capacity tier (A/B/C/U), a likely cause, plain-word reasons, and people who could introduce them. Success: leadership trusts the ranking enough to fund outreach to the shortlist, because they can see that it works (backtest) and why it picks each person (SHAP reasons). No black box.

## Positioning
Every score is decomposed into additive, named reasons (SHAP on log-odds), and anyone can switch a signal off and watch the list re-rank. Vendor scores (e.g. Live Alumni star ratings) give a number with no reason.

## Operating Context
- Served locally by `app/server.py` (127.0.0.1:8765) from the `propensity_analytics` database plus names from `re_data`. Single HTML page, no build step.
- Monthly rescan; the page shows the latest run (model version, as-of date).
- Leadership questions: Does it work? How big is the pipeline (propensity × capacity)? Who is on top and why? What happens without signal X?
- After the Nov 17 review leadership said they understood it only partly. They asked for a page that explains itself (what this is, what happened, how the model was chosen, which signals, what it predicts), every candidate rather than the top 100, and an export carrying each person's signals and weights to word outreach. The DAA winner-patterns explorer (tabs, finding sentences, sources pop-up, "what the model rewards" charts) was the reference.

## Capabilities and Constraints
- Models (v2): history model = logistic regression and shallow LightGBM averaged, trained on stacked yearly cohorts in one of five pre-built windows (default chosen on two held-out years); current model = logistic regression or trees on today's sources; the two blended 50/50 on log-odds. Major-gift (₹1L / ₹10L) scores = logistic regression.
- Backtest facts (v2.0, 3-year window): 53% of first-time donors in the held-out year (Nov 2025 to Nov 2026) were in the top 10%; reunion/legacy 75%, other causes 32%; 59% averaged over two test years. v1.0 facts: 53% of 2024–26 first-time donors were in the top 10% (5.3× random); reunion/legacy 71%, other causes 35%; 37% of the 70 May–Nov 2026 first-time donors in the blend's top 10%.
- Unticking a signal removes its push; it is not a retrain.
- Personal data (DPDP Act 2023): local only, a name-mask toggle for projection/screenshots. The Excel export is built in memory and downloaded by the user; it honours Hide names, warns before exporting names, and carries a confidentiality line. Never publish the page or data.
- Talking points in the list and export come only from signals that raise that alum's chance and are sayable (`explain.PITCHABLE`); pay is never a talking point.

## Brand Commitments
IIT Bombay / DRF identity (user decision, Nov 4 2026): institute navy (#0D2B4E, #002060) and the IITB single-line logo (assets from the iitb-brand-pptx skill). The leadership decks use Aptos.

## Evidence on Hand
Real backtest metrics in `analytics.backtest_metrics`; real scores, contributions and connections. No testimonials or outcome stories yet; do not invent them.

## Product Principles
1. Show the proof before the list: trust comes from the backtest.
2. Every number has a plain-word reason beside it.
3. Honest about limits: reunion vs other split, undated signals, "not a retrain".
4. Privacy is visible: the masking switch is always one click away.

## Accessibility & Inclusion
Must read on a projector: high contrast, large numerals. Both light and dark themes.
