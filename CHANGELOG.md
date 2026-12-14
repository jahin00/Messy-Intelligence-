# Changelog

## 2.0.0 — 14 Dec 2026
Phase 1 measurement & semantics: provenance classes with admission
rules and span round-trip; feature-derived heuristic confidence
tiers (ECE/Brier/selective prediction); benchmark v2 (5 seeds,
per-field P/R/F1 + Wilson, held-out templates, negatives,
adversarial, error taxonomy); discrepancy rule ids; KPI registry
with coverage/range; Capture-Evidence Quality Index (geometric,
renamed — not comparable to legacy 81.7). Engine copies unified:
one canonical messy_intel.py + sync_engine.py drift check.
Phase 2 teach/correct: failure-lane shape clusters; teach preview
with priority/conflict rules; replay gate; pattern versioning/undo/
rollback; correction promotion + fixtures; product catalogue/alias;
teach ROI ablation (+17.86pp coverage, caveated).
Phase 3 UI/first-run: NiceGUI primary (review queue, KPI drill to
span, quality index, export pack), Streamlit frozen fallback;
Sample A one-click + Sample B teach demo; icon+text status.
Phase 4 packaging: README/CLAIMS/case study/demo/CV bullets,
IntegrityIQ bridge fixture, CI, MIT licence, this changelog.
Sample regression unchanged throughout: 30 / 266,200 / 12.

## 1.9 and earlier
Labelled benchmark (seed 42), templates, traceability spans,
IntegrityIQ-ready export; multi-record splitting, shorthand,
triple confidence, corrections log, discrepancy investigations,
deterministic Ask Assistant. See messy-intelligence/README.md
(Streamlit-era history) — its pre-v2 numbers are superseded by
BENCHMARK.md/CLAIMS.md.
