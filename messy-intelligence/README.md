# Messy Intelligence — Messy Data to Business Answers

**Working title only** (no final product name picked yet).

## The concept

Every other tool Jahin built — IntegrityIQ included — starts *after* someone
has already forced data into a tidy spreadsheet with the right columns.
Real business data does not arrive like that. It arrives as notebook lines,
chat messages, receipt scraps and half-remembered notes:

```
Rahim Uddin, 12/03/2026 paid 4,500tk for 3x Wireless Mouse order #A-1023 phone 01712-345678
```

Messy Intelligence flips the flow:

1. **Enter data messily.** Paste a free-text block, upload one or more
   files (`.txt` / `.csv` / `.xlsx` — every Excel sheet is read), or type
   entries line by line. No pre-categorising, no column headers, no
   template. A single paragraph can contain several transactions — they
   are split into separate records automatically.
2. **Teach it your patterns.** Every category of data has a format — a date
   format, a name format, a phone format, a money format. Use the built-in
   patterns, define your own **by format tokens** (`DD/MM/YYYY`,
   `First Last`, `+880 99999-999999`, `9999 Tk`), **by example** (type one
   real value and the engine generalises it), or with **raw regex**.
   Every compiled pattern is shown and can be tested on a sample string
   before you trust it.
3. **It organises the mess.** A pattern + rules engine (honestly labelled —
   no AI/ML) detects the type of every value — date, person name, phone,
   email, money, quantity, percent, order/product ID, product, category,
   city/address, URL, boolean, plain number, text — extracts the fields
   into a clean table, and attaches **three confidence scores** to every
   field (see v1.1 below). Anything under 0.80 extraction confidence is
   flagged for you to confirm or correct in an editable grid.
4. **Then it asks what you want to do.** A sidebar organises the
   answers: **KPI Dashboard**, **Quality Overview** (DQ dimension
   scores), **Quality Rules** (every check with its pass rate),
   **Investigations** (every discrepancy explained), **Ask Assistant**
   (chat Q&A over the data) and **Reports & Downloads**.
   KPIs and checks are computed only from the fields that actually exist
   and degrade gracefully when they don't.

## What's new in v1.9 — labelled benchmark, templates, traceability, IntegrityIQ handoff

From the ChatGPT/Gemini critique round (13 Dec 2026): confidence scores
mean nothing until calibrated against labelled data, extraction should
be schema-first with reusable templates, every field should trace back
to its exact source span, and the clean output should hand off
downstream. All deterministic; extraction behaviour changes only where
the benchmark proved a bug (below).

- **Labelled extraction benchmark** (`benchmark_extraction.py` →
  `BENCHMARK.md`). Deterministic synthetic dataset, seed 42: **252
  records** with ground-truth fields, planted format variations and
  planted hard cases (unknown products, initialled/single/lowercase
  names, shorthand money, number-word quantities, relative dates,
  missing fields, invalid date shape, short phone). Headline results:
  record-level exact accuracy **218/252 (86.5%)**; claimed-value
  accuracy **99.4%** of 2,103 claimed values against a mean stated
  confidence of 0.89 (stated confidence is conservative in every
  bucket except 0.5–0.6, where the only claims are invalid short
  phones and none is correct — the low score works as a distrust
  signal); false-inference rate **0/53**; unknown-detection rate
  **98.9%**. Weakest fields by F1: person_name 0.967 (lowercase names
  are missed — detectors require capitalisation), product 0.990
  (unknown products in pipe-separated entries), phone 0.971 (short
  numbers claimed at 0.55 by the labelled fallback). Synthetic and
  format-family-bound: real chat/notebook text will score lower. The
  benchmark found and fixed three real extractor bugs: product names
  swallowing a trailing "on" before a date (`Yoga Mat On`), on both
  the `Nx` and number-word paths, and `at Tk 950 each` being claimed
  as the amount instead of the unit price.
- **Record-boundary evaluation**, measured separately: 60 prose blobs
  with known boundaries — precision **0.845**, recall **0.667**, F1
  **0.745**. Prose sentences and one-record-per-line split perfectly;
  semicolon-joined records, records with no transaction verb/currency
  marker, and lowercase record starts are the measured weak spots.
  Paste those as separate lines.
- **Reusable extraction templates/schemas** (Organised Data → "Check
  against an extraction template"): **Contacts**, **Supplier
  invoices**, **Service requests / referrals** — schema-first field
  lists (field, type, required, validation rule). Applying a template
  reports per-field presence, the entries missing each required
  field, values failing validation, and how many records carry every
  required field (sample: Contacts 28/30, Supplier invoices 16/30,
  Service requests 28/30). Template required fields can also drive
  the missing-field discrepancy checks. Read-only: nothing is filled
  in for you.
- **Source-to-output traceability.** Every extracted/inferred field
  now carries exact character offsets (`span_start`/`span_end`) into
  its raw entry, shown in the per-field detail and Provenance views
  and exportable as a full traceability CSV (one row per field, with
  status extracted/inferred/unknown, triple confidence, provenance
  text and span). Verified on the sample: all 241 spans reproduce
  their provenance text exactly.
- **IntegrityIQ-ready export.** "Download IntegrityIQ-ready CSV"
  (Organised Data and Reports & Downloads): one row per record with
  headers IntegrityIQ recognises directly (`record_id, order_date,
  customer_name, phone, email, order_id, product, category, quantity,
  unit_price, total_amount, city, payment_method, paid_status,
  source_type, extraction_confidence, low_confidence_fields,
  field_statuses`). Missing values are empty cells — nothing invented.
  Upload it to IntegrityIQ as-is for profiling, quality gating and
  the retail module.

Regression unchanged: sample still 30 records, 12 discrepancies,
total 266,200, DQ overall 81.7%. `test_engine.py` now runs **64
assertions** (49 existing + 15 v1.9), all passing. Streamlit UI not
run live on the build machine — first visual check of the template
expander and span columns is a local run; fully stop the running app
before replacing files, then relaunch.

## What's new in v1.1

All of this is deterministic rules/statistics — still **no ML and no LLM**
anywhere in the pipeline.

- **Multi-record detection.** A paragraph like
  *"Rahim purchased 3 mice for 4500 Tk. Karim ordered 2 keyboards for
  3000 Tk. Nadia paid 1500 Tk for a monitor."* becomes **3 records** with
  the right person, product, quantity and amount each. Continuation
  sentences (a phone number, an order ID) stay attached to their record.
- **Shorthand & natural values.** Number words (`three wireless mice` →
  quantity 3), `4.5k` → 4,500, and relative dates (`yesterday`, `today`)
  resolved against a **reference date you set in step 1**. Every value is
  tagged **extracted** (read directly), **inferred** (derived by one of
  these conversions) or **unknown**. A name written as initials
  (`R. Uddin`) is kept exactly as written — never expanded to a guess.
- **Excel + batch ingestion.** Upload several files at once, mixed
  `.txt` / `.csv` / `.xlsx`. Excel sheets with recognisable headers are
  emitted as labelled values the parser understands.
- **Source identification.** Each record is classified as `invoice`,
  `order`, `payment/transaction`, `customer record` or `unknown` from
  its keywords/content, shown as a `source_type` column.
- **Triple confidence + reasons + provenance.** For every field:
  *extraction* confidence (how surely was it identified?), *validation*
  confidence (does the value pass format/range checks?) and *contextual*
  confidence (does it fit the other fields — e.g. qty × price = amount?),
  plus a plain-language reason ("matched phone pattern (BD mobile…)",
  "second money value — assumed unit price") and the **exact source
  substring** it came from. Step 3 has a per-field detail viewer.
- **Human-in-the-loop corrections log.** Editing a cell in step 3 records
  entry, field, old → new in a log you can view and download as CSV.
  Corrections **never** change a rule automatically; the log only adds a
  written suggestion ("if this repeats, consider a custom pattern").
- **Discrepancy investigations.** Every issue in step 4 gets a panel:
  **Confirmed error** (arithmetic mismatch, invalid date, duplicate ID —
  the record proves it) vs **Potential anomaly — review** (outlier,
  future date — unusual, not automatically wrong), recorded vs calculated
  values with the difference, the record's evidence fields, and 2–3
  concrete checks to run. Investigations are also in the downloaded
  report.
- **Rule-based natural-language filter.** In step 4, type phrases like
  `above 5000`, `below 2000`, `in March`, `involving Rahim`,
  `product mouse` (they combine) and see the matching records + count.
  It is a fixed phrase parser, not AI — anything it doesn't understand
  gets a clear "couldn't understand" message and **nothing is filtered**,
  rather than a guess.

## What's new in v1.2

The interface is restructured around a **sidebar navigation** (grouped:
Input → Data → Insights → Export) instead of the old 4-step radio, and
three new insight pages plus a chat assistant are added. The guided flow
is unchanged — Messy Input is the landing page and every page ends with
a "next step" hint. Style references for the layout came from generic
SaaS data-quality dashboards; no branding, text or numbers from any
reference were copied (verified by grep).

- **Quality Overview page.** A data-quality score **gauge**, four
  dimension **donut cards** — Completeness, Consistency, Uniqueness,
  Validity — plus checks run/passing/failing, incidents by severity,
  an extraction-confidence-by-date trend (or a completeness bar when
  there are too few dates), a **top affected fields** table and a
  **per-field quality table** (field · completeness % · validity % ·
  uniqueness %). Definitions, all computed from the current data:
  *Completeness* = filled cells / all tracked-field cells;
  *Consistency* = records with no cross-field failure (arithmetic
  mismatch, invalid/out-of-range date, invalid value);
  *Uniqueness* = records not in any duplicate group;
  *Validity* = extracted values passing format/range validation;
  *Overall* = mean of the four. On the bundled sample: completeness
  53.6%, consistency 86.7%, uniqueness 86.7%, validity 99.6%, overall
  81.7%; 307 checks run, 295 passing, 12 failing — the failing count is
  exactly the discrepancy count.
- **Quality Rules page.** Every engine check as a rule row — severity,
  dimension, records checked/failed, pass rate %, status — under a
  summary hero strip, with **search** and **severity + dimension
  filters**. 13 rules on the sample; every failed count equals the
  matching discrepancy count (duplicates 2, amount mismatches 2, …).
- **Investigations page.** The former "Find Discrepancies" goal plus
  the duplicate & missing check, as its own page.
- **Ask Assistant page (chat).** Suggested-question chips ("Summarize
  key takeaways", "What is the total amount?", "Which product
  generated the most sales?", "Which customers have not purchased
  recently?", "Are there suspicious transactions?", "What are the
  biggest data quality problems?") plus free-text chat. Answers come
  from a **deterministic Q&A engine** over the organised table — every
  number is computed live and supporting records are shown under the
  answer. Takeaways are structured Strengths / Concerns from real
  computed facts. A question it cannot answer gets an honest
  "can't answer that yet" with a list of what it can do. It also
  understands the filter language ("show transactions above 5000").
- **Optional API key (sidebar).** Paste an OpenAI-compatible key and,
  when present, a computed answer may be **rephrased** by the API —
  the facts are passed as ground truth and any API failure falls back
  to the computed answer unchanged. The chat never depends on the key.
  ⚠️ **This LLM rephrase path is UNTESTED** — it was implemented
  defensively (try/except, 20s timeout, fallback) but has never been
  run against a real API key. The deterministic answers are the tested
  product.
- **KPI cards with honest change chips.** When the data spans at least
  two months, the Total Amount card shows the latest month vs the
  previous month as a green/red % chip computed from the monthly
  totals. When it cannot be computed, the card shows a context line
  instead — a percentage is never invented.
- **Reports & Downloads page.** Clean CSV, the business report (now
  including the dimension scores and the full quality-rules table) and
  the corrections log, in one place.

## What's new in v1.3 — visual redesign

A pure **visual** redesign release: no engine changes, no new features,
and the regression is byte-identical (30 records, the same 12
discrepancies, total 266,200, confidence 0.89, DQ dimensions
53.6 / 86.7 / 86.7 / 99.6 / 81.7, 307 / 295 / 12 checks, 13 rules).
The layouts follow four generic data-quality / analytics dashboard
references Jahin supplied (style and layout only — no branding, text or
numbers copied; verified by grep). What each page looks like now:

- **Quality Rules & Quality Overview** open with a **dark-green hero
  band**: page title + one-line description on the left, big totals on
  the right separated by thin dividers (Total Rules · Failing Rules ·
  Total Checks · Failed Checks — this app's own labels and numbers).
  Directly below, a row of **circular donut score cards** — Overall
  (larger, amber accent) and Completeness (blue), Consistency (amber),
  Uniqueness (purple), Validity (green), each with the % in the centre
  and its rule count underneath — ending in a wide card with
  **Checked / Failed / Fail Rate** in three columns (failed in red).
- **Quality Rules** adds a filter bar (search, rule-count and failing
  chips, severity pill chips All / Critical / High / Medium / Low, and
  a dimension segmented control) driving a styled HTML rules table:
  severity badge, rule name, dimension pill, pass-rate bar with %,
  status.
- **KPI Dashboard** uses **pastel-tinted KPI cards** (soft blue, mint,
  teal and lavender tints rotating) with the % change chip where it is
  honestly computable, white chart cards with small titles and
  tab-style header labels, and a softer light-teal Total Amount hero
  panel (dark text for contrast).
- **Assistant side panel on the dashboard**: a right-hand column with a
  compact **Key Takeaways** panel (Strengths / Concerns, computed) and
  a mini chat box that answers through the same Q&A engine — short
  answer in-panel; the full Ask Assistant page remains for answers with
  supporting records.
- **Per-field quality tables** (Organised Data and Quality Overview)
  are styled HTML tables: field name, a term/type pill, a horizontal
  green quality bar with a red segment for the failing share, a change
  chip, and boxed Validity / Completeness / Uniqueness chips.
- **Global polish**: a breadcrumb header on every page
  ("Messy Intelligence / <Page>"), a sidebar wordmark with grouped
  navigation markers, consistent card radius and shadows throughout.
  All Plotly text stays dark-on-light; the only white text is on the
  dark hero band and on filled teal buttons/pills.

## What's new in v1.8 — sidebar repair (v1.7's sidebar broke in a real browser)

**What broke:** in Jahin's browser the v1.7 sidebar rendered as a
squeezed ~60–130px column: button labels wrapped character-by-character
down the page, the icons never appeared, and the wordmark was
truncated. AppTest had passed because AppTest cannot see CSS. The
cause was v1.7's fragile mechanisms: an `st.columns([0.23, 0.77])`
split *inside* the sidebar put full-label `use_container_width`
buttons into a ~60px rail column, and the CSS meant to hide those
labels, overlay the buttons onto the icons, and paint the gradient
via `:has()` did not hold in his browser.

**What was removed (all of it):** the in-sidebar two-tier columns
layout, `_rail_items()` and its `rail_*` label-buttons, the
button-over-icon overlay CSS, the transparent-text / `font-size: 0`
button hiding, the `COLLAPSED_CSS` solo-rail mode and the
`sidebar_collapsed` feature (Streamlit's own native sidebar collapse
arrow still works). The `.mi-rail*` entries in the
`check_colours.py` whitelist went with them.

**The new sidebar — single column, proven patterns only** (the
v1.4 nav family, which rendered correctly in a real browser):

- `initial_sidebar_state="expanded"` and CSS fixing the sidebar at
  **280px** (`width`/`min-width: 280px !important`), so nothing can
  squeeze it.
- A **purple-gradient header band** (`linear-gradient(135deg,
  #2E1065, #6D28D9, #C026D3)`, 16px radius) carrying the brand
  identity: a white **M** logo tile, **Messy Intelligence** in white
  bold on one line (`white-space: nowrap` — never truncated), and a
  white subtitle *"Messy data to business answers"*. The gradient is
  a named `check_colours.py` whitelist surface (`.mi-side-*`), like
  the dark hero band.
- Nav groups (INPUT / DATA / INSIGHTS / EXPORT, plus an Overview
  item): each group header is an icon + letterspaced name (0.78rem,
  theme muted) with a small ▾/▸ chevron button that hides/shows its
  items. The **active page** is a highlighted markdown row (icon +
  label, accent tint). Every other item is an 18px SVG icon in a
  ~30px column beside a **full-width readable text button** — no
  button ever sits in a column narrower than 200px, and all labels
  are ≥ 0.92rem in theme text/muted colours.
- Below the nav, as before: the status box, Appearance (theme
  picker, animation mode) and the optional API-key field — all full,
  readable labels.

**Guard against regression:** `check_sidebar.py` is a new static
audit that fails if any v1.7 mechanism returns — it greps for
`mi-rail`, `rail_` keys, `sidebar_collapsed`, zero-font-size text
hiding, `color: transparent` outside the gradient-text classes, and
any sidebar columns ratio with a first value < 0.12, and it requires
the 280px width CSS and `initial_sidebar_state="expanded"`.

**Verified:** `check_colours.py` PASS, `check_sidebar.py` PASS,
`test_engine.py` 49 PASS with the regression identical (30 records,
12 discrepancies, 266,200 total, DQ 53.6 / 86.7 / 86.7 / 99.6 /
81.7, checks 307 / 295 / 12, 13 rules), and an AppTest run that
navigates via sidebar buttons through all 10 pages, toggles groups
closed and open, and switches theme to Midnight (CSS variables
verified) — 57 checks, 0 failures.

**The honest Streamlit limit:** a true, separate, clickable icon
rail is *not* reliably possible in Streamlit — it needs a custom
frontend component. That is why the purple identity now lives in
the sidebar header band instead of a fake rail. **Fully STOP the
old app and relaunch from the new zip** — a refresh keeps the old
build in memory.

## What's new in v1.7 — two-tier left sidebar (icon rail + menu panel) — SUPERSEDED by v1.8

The sidebar is rebuilt to the two-tier structure of the catalog-style
reference Jahin supplied (layout only — no branding, names or terms
copied):

- **Tier 1 — brand icon rail.** A slim column with a dark
  purple-to-magenta gradient (`#2E1065 → #6D28D9 → #C026D3`) that is
  identical in every theme, a white **M** logo mark in a rounded tile
  at the top, white stroke icons that quick-jump to KPI Dashboard,
  Organised Data, Quality Rules, Investigations, Ask Assistant and
  Reports & Downloads (the current page's icon sits on a translucent
  white highlight), and a circular **J** avatar at the bottom.
- **Tier 2 — menu panel.** Fully theme-driven
  (`var(--mi-surface)` / `--mi-text` / `--mi-muted`): a bold
  **MESSY INTELLIGENCE** title, an **Overview** item (= KPI
  Dashboard), then expandable groups — **INPUT** (Messy Input,
  Patterns), **DATA** (Organised Data, Dataset Quality), **INSIGHTS**
  (Quality Overview, Quality Rules, Investigations, Ask Assistant),
  **EXPORT** (Reports & Downloads) — each with a grey icon, a chevron
  toggle that really hides/shows its items, and the **active page
  highlighted** with a pale accent-tint row and bold text. Navigating
  from anywhere (rail icons, quick-action buttons, donut "View
  rules") auto-opens the target's group so the highlight is visible.
  Appearance controls (theme, animations, collapse) and the optional
  API-key field sit below the nav, under a divider.
- **Collapse = rail only.** The v1.5 collapse toggle now hides the
  whole menu panel: the sidebar narrows to the gradient rail alone
  (the sidebar itself takes the gradient), and navigation from the
  rail icons keeps working. Expand restores both tiers.
- **Colour check:** `check_colours.py` still passes. The rail's
  white-on-gradient is a documented whitelist addition (`.mi-rail*`,
  4 occurrences) — a fixed brand element like the dark hero band.
  The menu panel is *not* whitelisted and stays token-driven.
- **Verified:** AppTest click-through — menu navigation to 5 pages,
  rail navigation (incl. from the collapsed rail), group
  expand/collapse hiding/showing items, theme switch to Midnight
  recolouring the menu panel, sample flow + quick-action
  "Investigate →" landing with the correct menu highlight; all 10
  pages × 5 themes exception-free; engine regression identical.
- **Streamlit limit, plainly:** the sidebar is one native column, so
  the two tiers are simulated *inside* it (a gradient column beside
  the menu column; the collapsed rail reuses the v1.5 width CSS).
  The rail gradient therefore sits in a rounded column rather than
  bleeding to the very edge of the screen, and its height follows
  the sidebar content. First visual check is on relaunch — **fully
  STOP the old app and relaunch from the new zip.**

## What's new in v1.6 — the box-text fix (root cause) + Dataset Quality page

**Root cause of the "text in boxes doesn't change with the theme"
bug:** v1.5 tokenised the page surfaces, but the *boxes themselves*
were the declared "intentional exceptions" — pastel KPI cards,
dimension/severity pills, delta/change chips, count/fail chips and
the hero-total panel all hardcoded light-theme hex (pale backgrounds
with grey text like `#475569` / `#64748B`). On a dark theme those
boxes kept their pale backgrounds and grey text: washed out, barely
visible, and visibly unchanged when the theme switched. Small font
sizes (0.72–0.78 rem) made it worse.

**The fix:**
- **Every box is token-driven now.** Tinted backgrounds are
  `color-mix(in srgb, <hue> N%, var(--mi-surface))` — a tint *of the
  current theme's surface* — and all text inside boxes is
  `var(--mi-text)` / `var(--mi-muted)`; the hue survives only as a
  coloured border, dot, or the bold % value. The hues themselves
  (`--mi-blue/--mi-purple/--mi-green/--mi-red/--mi-amber`) are now
  per-theme tokens: deeper on light themes, brighter on dark themes.
- **Contrast pass:** light-theme muted darkened to `#3F4A5A`
  (Sand `#44403C`); minimum box/chip/table font size is 0.82 rem with
  label weight ≥ 600. Animated gradient text now has an `@supports`
  fallback to the plain theme text colour, so it can never render
  invisible.
- **Self-check:** `python check_colours.py` scans the stylesheet and
  every inline style in `app.py` and **fails** on any hardcoded hex
  colour outside the theme token definitions and a named whitelist
  (white/mint text on the dark hero band and the legacy teal hero —
  surfaces that are dark in every theme). It currently passes with
  exactly those 11 whitelisted lines.
- **Organised Data** also renders a **theme-driven HTML records
  table** under the editable grid, so tabular text visibly follows
  the theme (the native grid is drawn by Streamlit itself and only
  partly recolours — see Limitations).

**New page — Dataset Quality** (sidebar → Data), laid out after a
data-catalog quality screen: breadcrumb *Home › Datasets › Organised
Records*, an icon-tile page title, and a functional tab row —
**Overview · Profile · Data Quality · Data Preview · Provenance**.
The Data Quality tab has four top cards (Data Quality with a
confidence sparkline + overall %, Anomaly Detection with the issue
count and an *Open Investigations →* button, Records, Attributes), a
**Search attributes** filter, and the attribute table: field name
(link style) · type pill + Required/Optional pill · quality bar with
red failing segment + change chip · boxed `<Field> Valid xx%` chip ·
boxed Completeness / Uniqueness chips — all computed per field, all
colours theme tokens. Other tabs show summary cards (Overview),
per-field statistics (Profile), the themed records table (Data
Preview) and the per-field provenance viewer (Provenance).

Regression identical (engine untouched): 30 records, the same 12
discrepancies, total 266,200, confidence 0.89, DQ 53.6 / 86.7 / 86.7
/ 99.6 / 81.7, checks 307 / 295 / 12, 13 rules; 49 engine assertions
pass and every page renders without errors in all five themes.
**Fully stop the old app and relaunch** — a refresh keeps the old
build in memory.

## What's new in v1.5 — themes, animation modes, collapsible sidebar

A **theming** release: the engine (`messy_intel.py`) is untouched and
the regression is identical (30 records, the same 12 discrepancies,
total 266,200, confidence 0.89, DQ dimensions 53.6 / 86.7 / 86.7 / 99.6 /
81.7, 307 / 295 / 12 checks, 13 rules; 49 engine assertions pass).

- **Text colour is driven by the theme — the grey-text fix.** In v1.4
  the stylesheet hardcoded a light palette, so muted text stayed grey
  whatever sat behind it. Now every surface/text colour is a theme
  token that flows into CSS variables (`--mi-bg`, `--mi-surface`,
  `--mi-surface-alt`, `--mi-text`, `--mi-muted`, `--mi-border`,
  `--mi-accent`) and into the Plotly helpers (paper/plot background,
  font, axis, tick, legend and gridline colours all follow the theme).
  **Contrast rule:** on light themes muted text is a dark slate
  (#475569 or darker — never light grey); on dark themes muted text is
  light (#CBD5E1 or lighter). Body and headings always use the theme
  text colour, so a dark theme renders white text and a light theme
  dark text, everywhere — cards, tables, sidebar, inputs included.
- **Five themes** (sidebar → Appearance → Theme): **Off-White**
  (light, the original cream look, default), **Snow** (light,
  blue-grey white), **Sand** (light warm beige), **Midnight** (dark
  navy, white text), **Forest Dark** (dark deep-green charcoal, white
  text). The choice persists for the session. The only hardcoded
  colours left are intentional accent surfaces whose text is correct
  in every theme: the dark-green hero band and teal hero (white text),
  the light-teal hero-total panel (dark teal text), pastel KPI cards
  (dark text), semantic badges/pills/chips (dark text on tinted
  chips), and chart slice palettes.
- **Animation options** (sidebar → Appearance → Animations):
  **Full** = the v1.4 behaviour (gradient motion, pulses, count-up
  counters). **Reduced** = hover transitions only — gradient
  animation, pulses and counters are off. **Off** = every CSS
  animation and transition disabled and counters skipped. The static
  values remain the source of truth in all modes.
- **Collapsible icon sidebar.** *« Collapse sidebar* (in Appearance)
  shrinks the left rail to ~76 px: the wordmark becomes just the teal
  mark, navigation shows **icons only** (the page name is the tooltip),
  and the theme/animation/API-key controls are hidden. The **»**
  toggle at the top expands it back to icons + full labels. This is
  the app's own toggle, in addition to Streamlit's native sidebar
  arrow.
- **Static-base limitation (honest note):** `.streamlit/config.toml`
  can hold only one static theme, so it now carries a neutral light
  base and the in-app picker does the real work via injected CSS.
  Native elements that CSS can reach (inputs, selects, text areas,
  chat input, alerts, expanders, metrics) follow the theme; the
  data-grid/data-editor **canvas** and parts of the selectbox dropdown
  are rendered by Streamlit itself and only partly recolour — on dark
  themes the grid may still render light. First visual contrast check
  is yours on relaunch: **fully stop the old app and relaunch** — a
  refresh keeps the old build in memory.

## What's new in v1.4 — visual polish + interactivity

A **presentation and interactivity** release: the engine
(`messy_intel.py`) is untouched and the regression is identical
(30 records, the same 12 discrepancies, total 266,200, confidence 0.89,
DQ dimensions 53.6 / 86.7 / 86.7 / 99.6 / 81.7, 307 / 295 / 12 checks,
13 rules; 49 engine assertions pass).

- **Icon system**: hand-written inline SVG stroke icons (Lucide-style,
  24×24 grid) in the app's accent colours — sidebar navigation, page
  titles, KPI cards, section headers, the assistant panel and export
  areas. No emoji icons, and no external CDN: the app stays fully
  offline-capable.
- **Colour system**: one documented token palette at the top of the CSS
  (teal primary, blue, amber, purple, green, red, slate) reused by
  cards, badges, chips, bars and donuts. Value colour-coding is
  consistent everywhere: positive green, failing red, warning amber,
  neutral slate; severity colours match across badges, chips and bars.
- **Animation (pure CSS)**: cards fade up on load with staggered delays;
  cards lift on hover with a deeper shadow; buttons shift on hover;
  the dark-green hero band runs a slow animated gradient and its totals
  glow softly; **page titles and the hero Total Amount use animated
  gradient text** (`background-clip: text`); pass-rate and per-field
  quality bars animate their width from 0 to the real value on load;
  "Failing" status dots (and the Discrepancies card, when issues exist)
  pulse gently. Donut charts pull their largest slice slightly.
- **Animated counters**: the five dashboard KPI values and the hero
  total count up (ease-out, ~0.9 s) via a tiny inline script.
  **The static rendered values are the source of truth** — the script
  only rewrites the same element's text towards the exact computed
  target, and if JavaScript/components are unavailable the correct
  static number simply stays. The counters are cosmetic.
- **Interactivity**:
  - **Quick actions** under the dashboard KPI cards — *Investigate →*,
    *See rules →*, *Ask assistant →* — jump straight to the page behind
    each number (the sidebar selection moves with you).
  - Every donut score card has a **View rules** button that opens
    Quality Rules pre-filtered to that dimension.
  - **Investigations** gains **Expand all / Collapse all**.
  - Dashboard charts have **real view switchers**: the donut toggles
    *By category / By product*, and Amount over time toggles
    *Daily / Monthly* — both are genuine alternative aggregations of
    the same engine outputs.
  - The dashboard assistant panel has **three clickable
    suggested-question chips** that answer immediately in-panel.
- **Organisation**: every page opens with an icon page-title block
  (gradient icon tile + gradient title), and major sections use a
  standard section header — icon + title + thin gradient rule.

> **Upgrading?** Fully **stop** the running app (Stop bat / Ctrl+C) and
> relaunch from the new zip — a browser refresh alone keeps the old
> build in memory and shows no change.

## Look & dashboard

The app uses an **off-white theme**: cream background (`#F7F5F0`), white
rounded cards (18px radius, soft shadow), dark slate text, teal/emerald
accents with warm amber for warnings. All chart text (titles, axes,
legends) is explicitly set dark-on-light.

The **KPI Dashboard** page is the showcase view:

- A top row of pastel-tinted stats cards — Total Amount, Entries, Avg
  Amount, Total Quantity, Discrepancies — each with a label, big value
  and a small context line, all computed live from the organised data,
  beside the assistant side panel (see the v1.3 notes above).
- A big central **Total Amount** hero panel (soft light-teal since
  v1.3), with the top product / category / person / city underneath.
- Charts in white cards, each rendered only when its field exists:
  amount-by-category/product **donut**, **amount over time** area chart,
  **amount by person** bar chart (or by payment channel when person is
  absent), an **entry-completeness funnel**, amount by month, and a
  clean **recent-entries table**.

> **Upgrading from the old dark build?** Fully **stop** the running app
> (Stop bat / Ctrl+C) and relaunch it — a browser refresh alone keeps
> the old build in memory and shows no change.

### Discrepancy checks included

- Duplicate entries (same order ID, or same person/date/amount/product)
- Missing required fields (name, amount, phone by default)
- `quantity × unit price ≠ amount` mismatches
- Invalid dates (`32/13/2026`) and implausible dates (future dates,
  pre-2000)
- Outlier amounts (IQR method)
- Totals that don't reconcile across fully-priced entries
- Invalid emails, zero/negative amounts and quantities

### KPIs included

Total amount / revenue, record count, average amount, total quantity,
top product / category / person / city, amount by date and by month,
amount by category / product / person — each only when the relevant
fields were detected.

## How to run

**Windows:** double-click `Launch Messy Intelligence.bat`
(first run creates a private `.venv` and installs requirements — internet
needed once; later runs are fully offline). The app opens on
**port 8504**. Stop it with `Stop Messy Intelligence.bat`.

**Any OS, manually:**

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8504
```

Then open http://localhost:8504

## Demo script (5 steps)

1. **Step 1 · Messy Input** — click **Load the bundled sample**, then
   **Organise this data**. The sample is 30 messy entries in ~10 different
   handwriting styles, with planted problems.
2. **Step 2 · Patterns** — open the built-ins, then add one of your own:
   field `date`, Format tokens, `DD/MM/YYYY`; test it on the sample string
   and watch it extract `12/03/2026`. Try the single-value detector at the
   bottom (`01712-345678` → phone, 0.97).
3. **Step 3 · Organised Data** — see 30 clean rows, average confidence
   ≈ 0.89, and the low-confidence list (mostly product and category
   guesses — exactly the fields a human should confirm). Open the
   per-field detail to see the three confidence scores, the reason and
   the source text behind any value. Edit a cell and watch step 4 use
   your corrected value — the edit lands in the corrections log.
4. **KPI Dashboard** (sidebar) — off-white dashboard: stats cards on top,
   big central Total Amount panel, donut, amount-over-time, by-person
   bar, completeness funnel and recent-entries table. Try the filter box:
   `above 5000` → 5 records; `in March involving Rahim` → 2 records.
   Then open **Quality Overview** (overall score 82%, four dimension
   donuts) and **Quality Rules** (13 rules, search "duplicate").
   Finally **Ask Assistant**: tap "Summarize key takeaways" and ask
   "What is the total amount?" — every answer shows its records.
5. **Investigations** (sidebar) — the planted problems, all found:
   **2 duplicates** (entries 6 and 7), **2 amount mismatches** (entries 8
   and 9), **1 invalid date** (`32/13/2026`, entry 10), **1 future date**
   (entry 11), **4 missing-field issues** (entries 12–14: two missing
   phones, two missing amounts), **1 outlier amount** (185,000 Tk gaming
   laptop, entry 15) and **1 totals mismatch** — 12 issues in total, each
   with an investigation panel (the mismatches show recorded 3,000 vs
   calculated 3,600; the outlier and future date are labelled *Potential
   anomaly — review*, not errors). Download the clean CSV and the
   business report.
6. **Multi-record proof** — back in step 1, paste:
   `Rahim purchased 3 mice for 4500 Tk. Karim ordered 2 keyboards for 3000 Tk. Nadia paid 1500 Tk for a monitor.`
   → 3 separate records. And `R. Uddin paid 4.5k for three wireless mice yesterday.`
   → amount 4,500 (inferred), quantity 3 (inferred), date resolved from
   the reference date (inferred), name kept as `R. Uddin`.

## Files

| File | What it is |
|---|---|
| `messy_intel.py` | Core engine: detectors, pattern compiler, multi-record parser, triple-confidence + provenance metadata, source classification, KPI + discrepancy + investigation logic, NL filter, upload ingestion, DQ dimensions + quality rules, deterministic Q&A engine. Pure Python + pandas, testable without Streamlit. |
| `app.py` | Streamlit UI — sidebar navigation: Messy Input, Patterns, Organised Data, Dataset Quality, KPI Dashboard, Quality Overview, Quality Rules, Investigations, Ask Assistant, Reports & Downloads. |
| `check_colours.py` | v1.6 self-check: `python check_colours.py` fails if any CSS/inline colour in `app.py` is a hardcoded hex outside the theme token definitions and the named hero whitelist. |
| `check_sidebar.py` | v1.8 static audit: `python check_sidebar.py` fails if any of the v1.7 sidebar failure mechanisms (icon-rail columns, hidden-text buttons, overlay buttons, custom collapsed mode) return, or if the fixed 280px sidebar width CSS goes missing. |
| `sample_messy.txt` | 30 messy entries with planted issues (see demo step 5). |
| `benchmark_extraction.py` | v1.9 labelled benchmark: generates the deterministic synthetic ground-truth dataset, scores per-field precision/recall/F1, calibration, false-inference and unknown-detection rates, and record-boundary precision/recall; writes `BENCHMARK.md`. |
| `BENCHMARK.md` | v1.9 benchmark results with failure categories and honest limits (regenerated by `benchmark_extraction.py`). |
| `test_engine.py` | Verification script: `python test_engine.py` prints the extracted table, confidences, KPIs, discrepancies and PASS/FAIL assertions for every planted issue and every v1.1 + v1.2 feature. |
| `requirements.txt` | streamlit, pandas, plotly, openpyxl, requests. |

## Limitations (honest list)

- Rule/pattern-based: it only finds formats it has a pattern for. Truly
  novel formats need a custom pattern (that's what the Patterns page
  is for). There is **no ML** anywhere, and no LLM in the analysis
  pipeline — shorthand values, relative dates, the NL filter and the
  chat assistant are fixed deterministic rules, labelled as such. The
  only optional LLM touch is rephrasing an already-computed chat
  answer with a user-supplied API key, and that path is **untested**
  (see the v1.2 notes).
- The chat assistant answers a fixed set of question intents (totals,
  averages, counts, top product/customer, inactive customers,
  suspicious transactions, duplicates, data-quality problems,
  takeaways, and filter phrases). Anything else gets an honest
  refusal, not a generated guess.
- Completeness is measured against all 15 tracked fields, so data
  that legitimately lacks optional fields (percent, URL…) scores
  lower on completeness by construction — the per-field table shows
  exactly which fields are empty.
- Multi-record splitting is sentence-based: a new record starts when a
  sentence carries its own money value **and** its own actor + verb.
  Two transactions fused into one sentence without that shape may still
  come out as one record.
- Dates are read **day-first** (Bangladesh convention); a month-first date
  like `03/25/2026` still parses via the fallback, but `03/04/2026` is
  read as 3 April. Relative dates (`yesterday`) are only as good as the
  reference date set in step 1.
- Product extraction is the weakest detector: structural cues (`3x …`,
  `item: …`) score ~0.85–0.92, the fallback product vocabulary scores
  0.58–0.65 and is flagged for confirmation, by design.
- City and category detection use small built-in vocabularies
  (Bangladeshi cities; common retail categories).
- Excel ingestion reads cell *values* only — merged cells, formulas'
  cached results and scanned/image sheets are not interpreted, and PDF
  or email ingestion is not implemented.
- Multiline entries are joined when continuation lines are indented or
  are `label:` lines inside a block opened by a short header line
  (e.g. `Sale entry`, `Order #M-1404`).
- Corrections are logged for the current session only; nothing is
  persisted to a database, and no rule ever changes itself.
