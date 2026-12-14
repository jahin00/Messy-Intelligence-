# Messy Intelligence — NiceGUI edition

**Working title only** (no final product name picked yet).

The same product as the Streamlit edition in `../messy-intelligence/`,
with the **same engine** (`messy_intel.py`, copied unchanged) and a new
UI built on [NiceGUI](https://nicegui.io) (Quasar). The Streamlit
edition remains as a fallback and is not modified by this edition.

## Why NiceGUI

The Streamlit edition's last straw was the two-tier sidebar (slim icon
rail + menu panel, like the data-catalog products Jahin referenced):
Streamlit could only fake it with fragile CSS — transparent-text
buttons overlapped onto icons, `:has()` gradient painting — and it
broke in a real browser (labels wrapping letter-by-letter, icons
invisible), while automated tests could not see the failure.

NiceGUI/Quasar has a **real left drawer with a supported mini mode**, so
here the sidebar is the genuine article:

- **Expanded:** purple-gradient drawer head with the "M" mark, grouped
  menu (INPUT / DATA / INSIGHTS / EXPORT) using `ui.expansion` groups,
  icons + labels, active page highlighted, "J" avatar row.
- **Mini (icon rail):** "Collapse to icon rail" switches the Quasar
  drawer to `mini` mode (76px) — icon-only buttons with tooltips on a
  purple gradient rail. Supported component behaviour, no CSS hacks.

Themes are **CSS variables end to end** (`theming.py`): `--bg`,
`--surface`, `--surface-alt`, `--text`, `--muted`, `--border`,
`--accent` and per-theme hues drive every card, chip, pill, table and
Plotly figure (figure colours are set from the theme in Python when
built). Muted text is `#3F4A5A` on light themes and `#CBD5E1` on the
dark theme — the grey-text saga does not repeat. Themes: **Off-White**,
**Snow**, **Sand** (light) and **Midnight** (dark, also enables Quasar
dark mode). Plotly charts recolour on page reload/navigation after a
theme change.

Animations: cards fade up on load with a hover lift, the hero total
uses an animated gradient text — and the header **Animations** switch
turns all of it off (Full/Off).

## Pages (parity with the Streamlit edition)

1. **Messy Input** — paste free text, upload `.txt`/`.csv`/`.xlsx`
   (multiple files), bundled-sample loader, reference date for
   "yesterday"/"today", Organise button.
2. **Patterns** — built-in pattern table; custom pattern builder
   (format tokens / by example / raw regex) with test; single-value
   type detector.
3. **Organised Data** — clean table (click a row), confidence summary,
   low-confidence list, per-entry field detail (triple confidence +
   reason + provenance), corrections via an edit dialog saved to a
   downloadable corrections log (no rule ever changes itself), clean
   CSV download.
4. **Dataset Quality** — catalog-style layout: breadcrumb, tabs
   (Overview / Profile / Data Quality / Data Preview / Provenance),
   four top cards (Data Quality % with confidence sparkline, Anomaly
   Detection with an Open Investigations button, Records, Attributes),
   attribute search, per-field quality table (type pill, quality bar,
   validity / completeness / uniqueness chips).
5. **KPI Dashboard** — tinted stat cards, gradient hero total,
   amount-by-category/product donut (switchable), amount over time,
   by person, by month.
6. **Quality Overview** — Overall + Completeness / Consistency /
   Uniqueness / Validity donuts, checks summary, incidents by
   severity, top affected fields, completeness by field.
7. **Quality Rules** — dark-green hero band with totals, rules table
   with search + severity / dimension filters and status badges.
8. **Investigations** — one expansion panel per discrepancy: recorded
   vs calculated + difference, evidence, suggested checks,
   Confirmed error vs Potential anomaly label; expand/collapse all.
9. **Ask Assistant** — chat UI with suggestion chips; answers are
   computed deterministically from the organised data by the engine
   (no LLM, nothing invented), with supporting records under answers.
10. **Reports** — summary cards + downloads (clean CSV, markdown
    business report, corrections log) and a report preview.

## How to run

**Windows:** double-click `Launch Messy Intelligence (NiceGUI).bat`
(first run creates `.venv` and installs requirements — internet needed
once). The app opens on **port 8505**. Stop it with the Stop bat or
Ctrl+C.

**Any OS, manually:**

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
.venv/bin/python main.py                    # http://localhost:8505
```

(Equivalently `uvicorn main:app` style hosting works if you expose the
NiceGUI app, but `python main.py` is the supported local route.)

## Verification (what was actually run)

- `python test_engine.py` — **49 PASS, "ALL CHECKS PASSED"**: sample →
  30 records, discrepancies exactly {duplicate 2, amount_mismatch 2,
  invalid_date 1, date_out_of_range 1, missing_field 4,
  outlier_amount 1, totals_mismatch 1} = 12, total amount **266,200**,
  avg confidence **0.89**, DQ dimensions **53.6 / 86.7 / 86.7 / 99.6 /
  81.7**, checks **307 / 295 / 12**, **13 quality rules** — identical
  to the Streamlit edition.
- `python -m pytest test_smoke.py` — **2 passed** with NiceGUI's
  simulated User (no browser): the full flow (load sample → organise →
  30 records → dashboard shows 266,200 → rules → dataset quality →
  12 investigations → assistant answers 266,200 → reports) plus a
  mini-rail test that clicks "Collapse to icon rail" and confirms the
  rail renders and group labels disappear.
- Live server: started on port 8505, `curl` returned **HTTP 200** with
  the app HTML shell (`<title>Messy Intelligence</title>`), then
  stopped.
- Colour audit: `grep` for hex colours — `main.py` contains only white
  text on the purple drawer gradient (3 lines); `theming.py` only the
  THEMES definitions and the two documented brand constants (drawer
  gradient, rules hero band). Everything else is `var(--*)`.

## Honest limitations

- **No screenshot verification exists** — the simulated-User tests and
  the live curl check are the strongest available headless checks;
  the first true visual check is on launch.
- State is per-browser-session, held in server memory (keyed by a
  session id in `app.storage.user`) — right for a local single-user
  demo; a multi-user deployment would need a database and per-user
  isolation review.
- The editable grid is a dialog (row click → edit fields → save to
  the corrections log), not in-cell editing — Quasar table in-cell
  editing was deliberately not faked.
- Per-field quality bar shows the valid share in green with the
  remainder in red (a two-segment approximation of the catalog
  reference's bar).
- The drawer mini mode is Quasar's supported behaviour; on narrow
  phone-width screens Quasar switches the drawer to overlay mode by
  design.
- Dates are read day-first (Bangladesh convention), product detection
  is the weakest detector and is flagged for confirmation — same
  engine limits as the Streamlit edition, stated there in full.

## Files

| File | What it is |
|---|---|
| `main.py` | The NiceGUI app: shell (header + two-tier drawer), all 10 pages. |
| `theming.py` | Theme tokens (4 themes), CSS variables, component classes. |
| `messy_intel.py` | Core engine — copied unchanged from the Streamlit edition. |
| `sample_messy.txt` | 30 messy entries with planted issues. |
| `test_engine.py` | Engine verification (49 assertions). |
| `test_smoke.py` + `conftest.py` + `pytest.ini` | Simulated-User UI smoke tests (need `pytest`, `pytest-asyncio`, `selenium` installed in the venv — test-only, not in requirements.txt). |
| `requirements.txt` | nicegui, pandas, plotly, openpyxl. |

## Run as a desktop app (no browser)

NiceGUI has a native mode: the same app opens in its own desktop window
(via pywebview) instead of a browser tab.

- **Windows:** double-click `Launch Messy Intelligence (Desktop).bat`
  (first run also installs `requirements-native.txt` = pywebview; on
  Windows it renders through the Edge WebView2 runtime, built into
  Windows 11 and present on most Windows 10 machines).
- **Any OS:** `pip install pywebview` once, then `python main.py --native`
  (or set `MI_NATIVE=1`). Window opens at 1400x900.
- Browser mode is unchanged: `python main.py` -> http://localhost:8505

Note: native mode was verified here by import + the documented NiceGUI
API; the window itself can only be visually checked on a real desktop.
