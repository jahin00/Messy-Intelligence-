# Case study — Messy Intelligence

## Problem
Operational data in small businesses arrives as chat messages and
notebook shorthand, not tidy spreadsheets. Generic cleaners assume
columns already exist; document-AI assumes scanned forms. The gap:
inconsistent operational *text* that a human can read but no table
yet contains.

## Constraint that shaped everything
A wrong-but-confident extraction is worse than a missing one: it
poisons totals silently. So the product rule is **never guess**:
unsupported fields stay unknown, inferred values are labelled and
excluded from KPIs and confirmed discrepancies, and every asserted
cell carries its provenance class, rule id and source span.

## Decisions
- Deterministic rule engine, no ML/LLM extraction — auditable,
  replayable, and honest about being rule-based.
- Teach-by-example as coverage-earning, not magic: dry-run preview,
  replay gate over golden sample + prior corrections, versioning,
  undo. A pattern that would change a previously correct field is
  blocked.
- Measurement before features (v2.0.0): provenance classes,
  feature-derived heuristic confidence with ECE/Brier, per-field
  precision/recall with Wilson intervals, multi-seed benchmark,
  held-out template families, adversarial and negative sets.
- One canonical engine, two UIs (NiceGUI primary, Streamlit frozen
  fallback), byte-identical copies enforced by a sync check.

## Evidence (synthetic, denominators in CLAIMS.md)
83.4% ± 2.0% record-exact and 99.06% precision on asserted values
over 252 records x 5 seeds; 0/271 false inferences (Wilson upper
1.4%). On held-out shapes never in the generator: 0/120 exact but
99.23% precision — it misses rather than fabricates, which is the
designed failure mode. Teaching 4 patterns for those shapes lifted
coverage 61.3% -> 79.2% in ablation (patterns authored knowing the
shapes; not blind generalisation).

## What went wrong / honest limits
Confidence was originally flat (mean 0.89) — a constant dressed as a
score; v2 replaces it with a feature-derived heuristic (ECE 0.099 on
synthetic data) and labels it uncalibrated. The benchmark generator
shares the author's mental model, so headline numbers flatter; the
held-out set exists to say so in numbers. Negatives still produce
43 false claims / 160 snippets (relative-date words, product
guesses). Lowercase names and unknown products are the weakest
fields. No labelled real-world set exists yet, so real accuracy is
unknown — stated, not estimated.

## Handoff
Clean CSV + data dictionary + provenance export runs through
IntegrityIQ's gate (measured: 93.42, PASS WITH WARNINGS, warnings
mostly the optional fields left honestly blank). Messy text ->
traceable table -> independently gated.
