# Demo script — 90 seconds (NiceGUI, port 8505)

Prep: stop any old copy fully, launch NiceGUI, open localhost:8505.
No LLM claims anywhere in this demo.

- **0:00-0:10 — The promise.** Empty state: paste messy notes, get a
  traceable table; it never guesses. Point at the refuses list.
- **0:10-0:35 — Extract with evidence.** Click *Sample A — organise
  now* (1 click): 30 records organised. Open a field detail:
  provenance class, rule id, confidence tier, highlighted source
  span. Show one unknown field left unknown.
- **0:35-0:55 — Investigate.** Review Queue (risk-ordered) -> a
  discrepancy investigation: rule id, confirmed vs potential,
  evidence spans. KPI dashboard: total 266,200 with coverage 28/30,
  range 260,700-267,300 over open discrepancies, drill to rows.
- **0:55-1:15 — Teach.** Load Sample B (unrecognised `::` shorthand,
  amounts unknown — not guessed). One-click teach: preview shows
  5 matches / 5 new fills / 0 conflicts, replay gate passes, total
  4,050 -> 26,400. Undo it live.
- **1:15-1:30 — Limits, plainly.** Rule-based; held-out shapes
  0/120 exact at 99.23% precision (misses, doesn't fabricate);
  confidence heuristic/uncalibrated; synthetic benchmark. Export
  clean CSV + dictionary + provenance as the closing shot.
