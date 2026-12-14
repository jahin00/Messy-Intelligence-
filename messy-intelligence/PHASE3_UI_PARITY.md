# Messy Intelligence Phase 3 — UI parity gate (14 Dec 2026)

Decision: **NiceGUI is primary; Streamlit is a frozen minimal fallback**
(compile-checked only this phase; no new features there). One canonical
engine (`messy_intel.py` in this folder) syncs byte-identical to the
NiceGUI copy via `sync_engine.py` (now also syncs `test_phase3.py` and
both sample files; `--check` exits 1 on drift).

## Parity checklist — NiceGUI (verified how)

| Capability | Status | Verified |
|---|---|---|
| Load/paste + upload .txt/.csv/.xlsx, reference date | ✅ | smoke test_sample_flow |
| Extract/organise, clean table, row field detail (provenance class, rule id, tier, source span) | ✅ | smoke + field_detail |
| Review queue risk-ordered (severity × (1−heuristic confidence)), filters unknown/low-confidence/inferred/discrepancy, icon+text labels, span highlighted in raw text | ✅ new `/review` | smoke + test_phase3 (40 items on Sample A: 4 unknown, 25 low, 0 inferred, 12 discrepancy incl. dataset-level totals; unknown required tops at risk 3.0) |
| Teach preview + replay gate + undo, failure lane | ✅ + one-click Sample B teach demo | smoke test_sample_b_teach_flow (preview 5 matches/5 new fills, total 4,050 → 26,400, undo works) |
| Discrepancies + investigations with rule id + confirmed/potential state | ✅ | smoke (12 investigations) |
| KPI coverage/range/excluded + registry definition + drill-down to contributing rows/source spans | ✅ wired (state now passes metas+issues) | smoke: coverage 28/30, range 260,700–267,300; test_phase3 drill total = 266,200, spans slice raw text |
| Capture-Evidence Quality Index headline (geometric, components, inferred excluded) | ✅ Quality page + Reports | smoke: 95.3 on Sample A |
| Export clean CSV + data dictionary CSV + per-cell provenance CSV + report + corrections log | ✅ Reports page | smoke buttons; test_phase3 dictionary/provenance row counts |
| Ask Assistant deterministic | ✅ | smoke total 266,200 |

## First run
- Empty state on Messy Input states what it refuses (never guesses;
  inferred labelled/excluded; no OCR/LLM extraction).
- **Sample A — organise now**: 1 click to organised data (first value
  ≤3 clicks). Bundled-sample load + Organise also remains (2 clicks).
- **Sample B** (`sample_b_teach.txt`, 7 records): 2 normal + 5
  `Name :: amount :: bksh :: pd` shorthand records whose amounts stay
  unknown (not guessed), clustering as one failure-lane shape ×5.
  Patterns page one-click teach runs preview + replay gate, fills all
  5 amounts (total 4,050 → 26,400), Undo removes it.

## Accessibility
- Status always icon + text (review labels, rule badges carry text,
  required/optional pills); span highlight is bold + underline + mark,
  not colour-only.
- Visible `:focus-visible` outline; aria-label on drawer toggle;
  labelled inputs/selects/checkboxes throughout.
- Desktop-first note on Patterns (teaching); Review Queue/KPI cards
  wrap and tables scroll horizontally ≤640px. Not a full WCAG audit —
  contrast ratios per theme not instrument-measured this phase.

## Tests
- Engine both dirs: test_engine ALL PASS, phase1 32/32, phase2 38/38,
  phase3 22/22. NiceGUI simulated-user smoke: 3 passed.
- Sample A regression unchanged: 30 records / 266,200 / 12 discrepancies.
- Streamlit `app.py` compile-check only (frozen fallback).

## Untested
Visual/browser rendering and Windows launchers (Jahin's check),
real-screen contrast measurement, mobile device layout, Streamlit
runtime behaviour.
