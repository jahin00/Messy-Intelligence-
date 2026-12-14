# Phase 2 — Teach / Correct (14 Dec 2026)

Engine (canonical `messy_intel.py`, synced byte-identical to NiceGUI):

1. **Failure lane** — `shape_signature()` (digit-runs→9, letter-runs→a) +
   `failure_lane()` clusters records with missing required/product/quantity
   fields, low-confidence fields, or pattern conflicts, biggest cluster first.
   Sample: 22/30 records in 20 clusters (top cluster = 2, the duplicated
   dash-ledger shape).
2. **Teach preview** — `preview_pattern()` dry-runs a candidate: matches,
   near-misses (target still missing, shape resembles matched records),
   conflicts (previously-filled admitted fields that would change), new
   fills, same-priority conflicts. Nothing commits during preview.
   Priority: `user_explicit` (regex/format) > `taught_example` (example) >
   `built_in`. Same-priority disagreement → neither applied, conflict
   recorded on row/meta, field falls through.
3. **Replay gate** — `replay_gate()` replays candidate over golden sample +
   prior corrections; blocked if any previously-filled golden cell changes
   or a satisfied correction regresses. Tested with a deliberately bad
   rule (`paid (\d+)` truncating 4,500→4): blocked.
4. **Versioning/undo** — `PatternStore`: gated commit, same-name version
   bump, snapshot undo, rollback to labelled snapshot, JSON round-trip.
   Force-commit exists but is flagged `forced`.
5. **Correction promotion** — `correction_promotion()` proposes a
   span-grounded pattern (contiguous context words + generalised value),
   with preview + replay packet; never auto-commits. Ungrounded corrected
   values get no proposal. `corrections_to_fixtures()` /
   `verify_fixtures()` export corrections as replayable tests (skipped
   ones listed with reasons).
6. **Product catalogue** — `ProductCatalogue`: exact catalogue
   (extracted) → confirmed alias (declared) → fingerprint/edit-distance
   suggestion only (inferred, cell unchanged) → unknown bucket.
   `confirm_alias()` is the human step. Sample: 30/30 catalogue-exact.
7. **Teach ROI ablation** — `teach_roi_ablation()` on Phase 1 held-out
   shapes (120 synthetic records, seed 777, 840 gt-known cells), teaching
   4 patterns (`Tk. X/-`, `X/-` amounts; `N ta`, `(N)` quantities):
   coverage 0.6131 → 0.7917 (**+17.86pp**, +150 correct cells),
   precision-on-asserted 0.9923 → 0.9940 (+0.17pp),
   record-exact 0/120 → 15/120. Invoice-lines style was flat (no taught
   pattern addressed it). Caveat: patterns were authored knowing the
   held-out shapes — this simulates a user teaching after seeing failures,
   it is not blind generalisation.

UI wiring: NiceGUI Patterns page = preview + replay gate before add,
undo button, failure-lane card. Streamlit Patterns page = preview counts
+ gate blocks add (minimal, fallback).

Tests: `test_phase2.py` 38/38 in both dirs; Phase 1 32/32 and
`test_engine.py` ALL PASS in both; NiceGUI smoke 2 passed. Sample
regression unchanged: 30 records / 266,200 / 12 discrepancies.

Untested: visual UI in browser/Windows, Streamlit AppTest run, real
(non-synthetic) teach ROI, pattern persistence across sessions in UIs
(store JSON exists at engine level; UI keeps patterns in session state).
