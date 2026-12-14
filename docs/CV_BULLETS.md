# CV bullets — Messy Intelligence (verified numbers only)

All figures synthetic; keep the word "synthetic" and denominators.
Do NOT use the 12/12 sample discrepancy count as an accuracy claim
(it is a regression fixture), and do not call the system AI-powered
(it is rule-based).

- Built a deterministic, rule-based extraction engine that turns
  chat-style operational notes into a clean table with per-cell
  provenance (extracted/normalized/declared/inferred/unknown), rule
  ids and source spans; inferred values are excluded from KPIs by
  design (injection-tested).
- Measured extraction quality on a 252-record synthetic benchmark x
  5 seeds: 83.4% ± 2.0% record-exact, 99.06% precision on asserted
  values, 0/271 false inferences (Wilson 95% upper bound 1.4%);
  held-out template shapes scored 0/120 exact at 99.23% precision,
  evidencing a miss-rather-than-guess failure mode.
- Implemented teach-by-example patterns with dry-run preview,
  replay gate, versioning and undo; ablation on held-out shapes
  lifted field coverage 61.3% -> 79.2% after teaching 4 patterns.
- Delivered dual-UI product (NiceGUI primary, Streamlit fallback)
  over one canonical engine with drift-check sync; export pack
  (clean CSV + data dictionary + provenance) verified through
  IntegrityIQ's quality gate (93.42, PASS WITH WARNINGS).
