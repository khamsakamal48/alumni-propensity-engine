---
name: Who Might Give Next
description: The IIT Bombay DRF signals explorer, an investment-committee board pack you can interrogate.
colors:
  band-navy: "#0D2B4E"
  band-ink: "#FFFFFF"
  band-ink-soft: "#B9CBE0"
  ground: "#EEF2F7"
  sheet: "#FFFFFF"
  raise: "#F3F6FA"
  raise-strong: "#E7EDF5"
  ink: "#13233A"
  ink-soft: "#44546B"
  muted: "#66758B"
  line: "rgba(13,43,78,.12)"
  line-strong: "rgba(13,43,78,.24)"
  accent-blue: "#1565C0"
  accent-ink: "#FFFFFF"
  accent-soft: "#E3EDF9"
  raises-blue: "#1565C0"
  lowers-orange: "#D9622B"
  neutral-bar: "#8FA3BC"
  sequential-high: "#0D2B4E"
  tier-a: "#0D2B4E"
  tier-a-ink: "#FFFFFF"
  tier-b: "#2B6CB0"
  tier-b-ink: "#FFFFFF"
  tier-c: "#A9C3DE"
  tier-c-ink: "#13233A"
  tier-u-ink: "#66758B"
  notice: "#FFF6E6"
  notice-ink: "#6B4A12"
  notice-line: "rgba(160,110,20,.25)"
  ground-dark: "#08111D"
  sheet-dark: "#0F1A2B"
  raise-dark: "#15233A"
  raise-strong-dark: "#1C2D47"
  ink-dark: "#E8EDF5"
  ink-soft-dark: "#AAB6C8"
  muted-dark: "#8796AD"
  accent-blue-dark: "#3D86E0"
  accent-soft-dark: "#16294A"
  lowers-orange-dark: "#E07040"
  neutral-bar-dark: "#4D6283"
  sequential-high-dark: "#6FA6EC"
  tier-a-dark: "#DCE8F7"
  tier-b-dark: "#6FA6EC"
  tier-c-dark: "#2E4C76"
  notice-dark: "#2A2110"
  notice-ink-dark: "#F0D49A"
typography:
  display:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "30px"
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "26px"
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  figure:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "22px"
    fontWeight: 500
    lineHeight: 1
    fontFeature: "tnum"
  title:
    fontFamily: "Source Serif 4, Georgia, serif"
    fontSize: "17px"
    fontWeight: 500
    lineHeight: 1.3
  body:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  control:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.35
  source:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Schibsted Grotesk, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "12.5px"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  sheet: "4px"
  cell: "6px"
  control: "8px"
  pill: "10px"
spacing:
  xxs: "4px"
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  xxl: "48px"
  page-bottom: "64px"
components:
  exhibit-sheet:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sheet}"
    padding: "32px"
  band-tool:
    backgroundColor: "{colors.band-navy}"
    textColor: "{colors.band-ink}"
    typography: "{typography.control}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "36px"
  band-tool-pressed:
    backgroundColor: "{colors.band-ink}"
    textColor: "{colors.band-navy}"
    rounded: "{rounded.control}"
    height: "36px"
  button:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.control}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "32px"
  button-hover:
    backgroundColor: "{colors.raise}"
  segmented:
    backgroundColor: "{colors.raise}"
    textColor: "{colors.ink-soft}"
    rounded: "{rounded.control}"
    padding: "2px"
  segmented-selected:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.cell}"
    height: "32px"
  select:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.control}"
    rounded: "{rounded.control}"
    padding: "0 32px 0 12px"
    height: "36px"
  filter-chip:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 8px 0 12px"
    height: "32px"
  matrix-cell:
    typography: "{typography.figure}"
    rounded: "{rounded.cell}"
    padding: "0 12px"
    height: "56px"
  tier-a:
    backgroundColor: "{colors.tier-a}"
    textColor: "{colors.tier-a-ink}"
    rounded: "{rounded.cell}"
    size: "24px"
  tier-b:
    backgroundColor: "{colors.tier-b}"
    textColor: "{colors.tier-b-ink}"
    rounded: "{rounded.cell}"
    size: "24px"
  tier-c:
    backgroundColor: "{colors.tier-c}"
    textColor: "{colors.tier-c-ink}"
    rounded: "{rounded.cell}"
    size: "24px"
  tier-u:
    textColor: "{colors.tier-u-ink}"
    rounded: "{rounded.cell}"
    size: "24px"
  icon-button:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink-soft}"
    rounded: "{rounded.control}"
    size: "32px"
  what-if-bar:
    backgroundColor: "{colors.notice}"
    textColor: "{colors.notice-ink}"
    padding: "10px 32px"
---

# Design System: Who Might Give Next

## Overview

**Creative North Star: "The Board Pack"**

The system is an investment-committee paper you can interrogate. An IIT Bombay navy shell band carries the institute's single-line logo, the title and the run's metadata; below it, white exhibit sheets sit on a cool paper ground, each numbered, each headed by its finding written as one full sentence, each owning one chart, each closed by a small source line under a hairline rule. Since the v2 redesign (Nov 20 2026) the paper is split into four tabs in the navy band, so it reads without a presenter: **1 What this is** (the question, three headline numbers, a reading guide, the data-to-outreach flow, a timeline and the sources), **2 How it was built and tested** (held-out accuracy, model choice, training-window switch, hostel stability heatmap, a step-through of one score), **3 The signals** (ranked weights and what each signal rewards), **4 Who to approach** (pipeline matrix, the full paged list, one person's reasons and talking points, Excel export). Exhibit numbers run on across the tabs (1–12). Reading order within the paper is still the argument: what and why, then proof, then the signals, then the people.

Density is that of a well-set report, not a dashboard. Large serif figures with tabular numerals carry the numbers so they read on a projector; a quiet grotesk carries every control and label. Colour is almost entirely navy-and-paper. Only two hues carry meaning in the data: blue raises the chance, orange lowers it. Capacity is a single navy sequential ramp. Interaction is calm: short eased state changes, one authored motion (the Exhibit 1 bars drawing out from zero), and a side drawer for the signals.

The build works the same in light and dark. The band stays institute navy in both themes; ground and sheets go to deep navy-black and the ramps invert so the strongest tier stays the most prominent.

**Key Characteristics:**
- Institute navy shell band with a white masked IITB logo; cool paper ground; white sheets with hairline navy rules.
- Numbered exhibits whose headlines are findings, one chart each, a source line under every chart.
- Source Serif 4 for findings, names and figures; Schibsted Grotesk for interface, labels and sources.
- Blue = raises the chance, orange = lowers it; capacity tiers on one navy ramp.
- Flat sheets; only the floating drawer casts a shadow.

## Colors

A cool navy-and-paper palette with exactly one directional pair (blue and orange) and one warm notice tint.

### Primary
- **Institute Navy** (band-navy): the shell band in both themes, the top of the sequential ramp, and Tier A in light mode. It is a brand commitment from the institute identity, not a free choice.
- **Decision Blue** (accent-blue): focus rings, selected cells, the lead bar in Exhibit 1, switched-on toggles, text links in the drawer, text selection. The same value is the "raises the chance" colour (raises-blue), so blue always reads as "toward giving". Dark theme lifts it to accent-blue-dark.
- **Blue Wash** (accent-soft): selected list rows and active filter chips.

### Secondary
- **Lowers Orange** (lowers-orange): the negative half of every reason waterfall and lean bar, and the down-movement arrow in the list. Never decorative. Dark theme uses lowers-orange-dark.

### Tertiary
- **Ledger Amber** (notice, notice-ink, notice-line): the what-if bar shown while signals are switched off, the "switched-off" note in the detail sheet, and the dashed outline on pipeline cells that are enrichment asks. It means "this view is altered or incomplete".

### Neutral
- **Cool Paper** (ground): the page ground behind sheets.
- **Sheet White** (sheet): exhibit sheets, the drawer, inputs and buttons.
- **Raise** and **Raise Strong** (raise, raise-strong): hover fills, segmented-control track, toggle-off track, importance bars.
- **Ink** (ink): headlines, figures, names.
- **Ink Soft** (ink-soft): deks, notes, secondary table text.
- **Muted** (muted): exhibit numbers, labels, axis ticks, source lines on sheets.
- **Hairline** and **Hairline Strong** (line, line-strong): sheet borders, row rules, source rules; the strong rule separates header rows and groups.
- **Neutral Bar** (neutral-bar): non-lead bars in Exhibit 1 and the mix base for pipeline cells outside the focus band.
- **Capacity ramp** (tier-a, tier-b, tier-c, tier-u-ink): A darkest navy to C pale blue in light mode; inverted in dark (A palest). Tier U has no fill, only an inset hairline ring.

### Named Rules
**The Direction Rule.** Blue means a signal raises the chance of a gift; orange means it lowers it. Neither hue is used for anything else in the data, and orange never appears as decoration.

**The Navy Band Rule.** Full-strength institute navy is reserved for the shell band and the top of the capacity ramp. The IITB logo is always a white mask on the band, never recoloured or placed on a sheet.

**The One Ramp Rule.** Capacity and pipeline density are shown on one navy sequential ramp (pipeline cells mix sequential-high into the sheet at 62 to 92 percent; cells outside the focus band mix neutral-bar at 8 to 30 percent). Unknown capacity is an outline, never a colour.

**The Amber Means Altered Rule.** The amber notice tint appears only when the view differs from the model as run (signals off) or a cell is an enrichment ask.

## Typography

**Display Font:** Source Serif 4 (with Georgia, serif), self-hosted, weights 400 to 600
**Body Font:** Schibsted Grotesk (with system-ui, -apple-system, Segoe UI, sans-serif), self-hosted, weights 400 to 700

**Character:** A book serif that speaks the findings and the numbers, paired with a crisp newspaper grotesk that runs the machinery. The serif is the voice of the paper; the grotesk is the voice of the tool.

### Hierarchy
- **Display** (500, 30px, 1.2, -0.01em, balanced wrap, max 46ch): exhibit finding headlines. 26px in the paired Exhibits 3 and 4, 22px on phones.
- **Headline** (500, 24 to 28px, 1.2): the selected alum's name, the drawer title, big facts in the detail sheet.
- **Figure** (500, 18 to 22px, line-height 1, tabular numerals): capture percentages, pipeline cell counts, ranks, scores, waterfall values.
- **Title** (500, 17 to 18px, 1.3): sub-section heads inside a sheet ("How a score is built", detail sections).
- **Body** (400, 15px, 1.5; 14px on phones): running text; deks capped at 70ch.
- **Control** (400, 14px): buttons, segmented controls, selects, list text.
- **Source** (400, 13px): source lines, notes, list meta.
- **Label** (400, 12 to 12.5px): filter labels, axis ticks, column heads, figure sub-captions.

### Named Rules
**The Serif Speaks Rule.** Findings, names and every number are serif; every control, label and source line is grotesk. Every figure uses tabular numerals.

**The Finding Headline Rule.** An exhibit headline is a full-sentence finding, preceded inline by a muted "Exhibit N · " in the same size. The numbering is part of the headline, never a separate line above it.

## Layout

A single reading column at max 1504px, 32px side padding (16px on phones), 16px between sheets, 64px at the foot. Each exhibit sheet has 32px padding (20px 16px on phones); the head sits above a body offset by 32px; the source line closes it 24px below, with 12px padding above its hairline.

Full-width exhibits pair a main chart with a 340px note column (48px gutter, divided by a hairline). The signal list and its detail, and the ranked list and one alum's detail, pair at about 1.4fr : 1fr with a 16px gap; the detail sheet is sticky. The list pages 50 alumni at a time. Spacing steps on 4, 8, 12, 16, 24, 32, 48.

Breakpoints: at 1240px the note columns drop below their charts and the pair stacks; at 760px the band wraps (title on its own line, tool labels and key hints hidden), chart labels move above their bars, and the matrix and list shed secondary columns.

### Named Rules
**The One Chart Rule.** Each exhibit owns exactly one chart; supporting text sits in a note column or below, never a second chart.

**The Plain Words Rule.** No "AUC", "SHAP", "log-odds" or model-type jargon on screen. Say "share of real donors in the top 10%", "push", "weighted checklist", "shallow decision trees". Every chart mark carries a `data-tip` sentence.

**The Window Banner Rule.** Any view that is not the default (a different training window or switched-off signals) shows the amber banner with a one-click way back. Exports state the window, filters and signals used.

**The Source Line Rule.** Every exhibit ends with a muted grotesk source line under a hairline: what data, what date range, what model run.

**The Fixed Scale Rule.** Every reason waterfall uses one fixed scale across all alumni so two people can be compared by eye; bars that exceed it are clipped with a visible notch, never rescaled.

## Elevation & Depth

Flat by default. Depth comes from tone (sheet on paper ground) and hairline borders, not shadow. The only cast shadow is the floating signals drawer; selection and hover on pipeline cells use a box-shadow ring (sheet gap, then accent), which is a focus device rather than elevation.

### Shadow Vocabulary
- **Float** (`box-shadow: 0 12px 40px rgba(13,43,78,.18)`; dark `0 12px 40px rgba(0,0,0,.5)`): the signals drawer only.
- **Selected ring** (`box-shadow: 0 0 0 2px <sheet>, 0 0 0 4px <accent-blue>`): the selected pipeline cell.
- **Segment lift** (`box-shadow: 0 1px 2px rgba(13,43,78,.12), 0 0 0 1px <line>`): the selected option in a segmented control.

### Named Rules
**The Flat Sheet Rule.** Sheets never cast shadows. If something floats over the paper, it is a drawer or a tooltip.

## Shapes

Nearly square. Sheets have a 4px corner so they read as paper; controls take 8px, matrix cells and tier badges 6px, keys and tags 3 to 4px. Bars are square at the origin and rounded (3 to 4px) only at their free end. The toggle switch is the only pill. Rules are 1px hairlines in navy at 12 or 24 percent.

## Components

### Buttons
Quiet and paper-like.
- **Shape:** gently squared (8px).
- **Default:** sheet fill, strong hairline border, 32px tall, 12px side padding, control type.
- **Hover / Active:** fills to raise on hover (fine pointers only); presses to 0.97 scale over 120ms.
- **Band tools:** 36px, transparent on navy with a white hairline border; pressed state inverts to white with navy text. Each shows an inline icon, a label and its keyboard key.
- **Icon button:** 32px square, same border and hover.

### Chips
- **Filter chip:** blue wash fill, ink text, 8px corners, 32px tall, carries a clear (x) icon.

### Cards / Containers
- **Exhibit sheet:** sheet white, 4px corners, 1px hairline border, 32px padding, no shadow.
- **Notice tint:** amber fill, 8px corners, 10px 12px padding for the switched-off note.

### Inputs / Fields
- **Select:** sheet fill, strong hairline, 8px corners, 36px tall, a drawn chevron.
- **Segmented control:** raise track with 2px inset; the selected option becomes a sheet-white segment with the segment lift.
- **Toggle switch:** 32 x 20px pill; raise-strong when off, accent blue when on; 160ms knob travel.
- **Focus:** 2px accent-blue outline, 2px offset, everywhere.

### Navigation
The shell band is the only navigation: logo, a hairline divider, the serif title with run metadata, and the tools at the right. A sticky amber what-if bar appears under it while any signal is off, with a reset link.

### Pipeline Matrix (signature)
Propensity band in columns, capacity tier in rows, 4px cell spacing, 56px cells with right-aligned serif counts. Cells fill along the navy ramp; enrichment-ask cells carry a dashed amber outline inset 5px. Clicking a cell filters the list.

### Reason Waterfall (signature)
Label, a centred zero track and a value per row; raises extend right in blue, lowers left in orange, on the fixed scale. "Other" reasons are muted at half opacity.

### Signals List (signature)
Each signal is a switch, its name and an importance bar. A switched-off signal stays in place with its name muted and struck through.

## Do's and Don'ts

### Do:
- **Do** head every exhibit with its finding as one sentence, prefixed inline by a muted "Exhibit N · ".
- **Do** end every exhibit with a source line naming data, dates and model run.
- **Do** set every number in Source Serif 4 with tabular numerals.
- **Do** use blue for "raises the chance" and orange for "lowers it", and nothing else in the data.
- **Do** keep switched-off signals visible and struck through rather than hiding them.
- **Do** keep reason waterfalls on one fixed scale and clip overflow with a notch.
- **Do** define every colour as a token with a light and a dark value.

### Don't:
- **Don't** put the logo anywhere but the navy band, or recolour it.
- **Don't** use a KPI-tile row or three equal columns as the opening of a page.
- **Don't** give an exhibit a second chart.
- **Don't** add shadows to sheets; only the drawer floats.
- **Don't** use amber for anything but altered views and enrichment asks.
