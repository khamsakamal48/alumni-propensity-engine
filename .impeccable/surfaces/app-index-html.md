---
version: 1
slug: "app-index-html"
primary_target: "app/index.html"
related_targets: []
---

# Signals explorer (app/index.html)

Scope: the one-page leadership view of the propensity engine. Mode: Operate (presented by Kamal on his laptop now; possibly self-serve on a hosted server in 3-4 months).
Audience: CEO, CFO, COO of IITB DRF. Job: decide whether to trust and fund outreach to the shortlist. Questions in order: does it work, how big is the pipeline, who, why this person, what if a signal is removed.
Constraints: local only, DPDP; a name-mask toggle (M); keyboard walk-through; light and dark; no build step.

## Direction contract
THESIS: The explorer is an investment-committee paper you can interrogate: numbered exhibits, each headed by its finding in one sentence, each owning one chart. It refuses the KPI-tile row + three equal columns of the category default.
OWN-WORLD: IIT Bombay navy shell band (#0D2B4E) carrying the IITB single-line logo; cool paper ground, white exhibit sheets with hairline navy rules; Source Serif 4 for findings and big figures, Schibsted Grotesk for the interface; blue (#1565C0) = raises the chance, brand orange = lowers it; capacity tiers as a navy sequential ramp; source lines under every chart in small muted grotesk.
STORY: Leadership sees the proof first (53% of 2024-26 first-time donors were in the top 10%, 5.3x random, with the reunion/other split), then the pipeline matrix (propensity band x capacity tier), then the shortlist, then one alum's reasons. They believe it because every number shows its reason and its source; they act by agreeing to fund outreach and enrichment of the Tier U cells.
FIRST VIEWPORT: Navy band (logo, title "Who might give next", run meta, Mask names, Signals, theme). Below, Exhibit 1 full width: the run-in serif finding headline ("Exhibit 1 · Half of …", ~30px) and its dek across the top; under it the capture chart (bars vs a dashed 10% random line) takes the left three quarters and the "How a score is built" note column the right. Amended after the finish review: the chart sits under the headline, not beside it, because at 1440px a side-by-side squeezes the bar tracks to ~600px and the six labelled rows need their full width to read on a projector. Exhibit 2 (pipeline) starts above the fold edge. Primary action: click a pipeline cell or a shortlist row.
FORM: Board pack, my top-ranked grounded candidate (1 of 7), chosen by the user over the assigned railway reservation chart; seed:969dccaf2538f384. Raises: switched-off signals stay visible, struck through (ticket wallet); every waterfall uses one fixed scale across alumni (botanical folio); one chart owns each exhibit (catalog sleeve).
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

REDESIGN (Nov 20 2026): four tabs in the band (What this is · How it was built and tested · The signals · Who to approach; keys 1–4). FIRST VIEWPORT is now the question as a 38px serif headline, its plain-English dek, and three headline numbers in a ruled row (expected first gifts, held-out capture, number of signals), followed by a four-card reading guide. Exhibits 1–12 run across the tabs. New: data-to-outreach flow diagram, timeline, source coverage, model comparison, training-window radio rows that re-rank everything, hostel × year lift heatmap with campaign-driven rows outlined amber, a step-through of one score, signal effects charts, paged full list with search and filters, Excel export dialog with a DPDP warning.

