# Claims ledger — Messy Intelligence v2.0.0 (14 Dec 2026)

Every number in README/docs traces to a row here. All benchmark data is
SYNTHETIC. Reproduce with `python benchmark_extraction.py` in
`messy-intelligence/` (regenerates BENCHMARK.md) and the test suite.

| Claim | Value | Source |
|---|---|---|
| Record-exact, main set | 83.4% ± 2.0% | BENCHMARK.md headline; 252 records x 5 seeds 42-46 |
| Precision on asserted | 99.06% ± 0.24% | BENCHMARK.md; correct/claimed (seed 42: 2090/2103) |
| False inference | 0/271, Wilson 95% upper 1.4% | BENCHMARK.md headline, pooled 5 seeds |
| Held-out templates | exact 0/120; precision 99.23% (515/519) | BENCHMARK.md held-out section |
| ECE / Brier | 0.099 / 0.018 over 10,544 asserted | BENCHMARK.md calibration section |
| Adversarial | 23/32 exact; 94.98% precision (208/219) | BENCHMARK.md; developer-authored, not blind |
| Negatives | 43 false claims / 160 snippets | BENCHMARK.md negatives section |
| Teach ROI | coverage 61.3% -> 79.2% (+17.86pp, +150 cells); precision 99.23% -> 99.40%; exact 0/120 -> 15/120 | test_phase2.py ablation (seed 777, 840 gt-known cells, 4 patterns authored knowing shapes) |
| Sample regression | 30 records / total 266,200 / 12 discrepancies (10 confirmed, 2 potential) | test_phase1/2/3.py on sample_messy.txt — regression fixture, NOT accuracy |
| Capture-Evidence Quality Index (sample) | 95.3 = geometric mean of 95.6/100/99.6/86.7 | test_phase1.py hand-verified; runtime measure, not accuracy; not comparable to legacy 81.7 |
| KPI amount coverage/range (sample) | 28/30 contributing; range 260,700-267,300 over open discrepancies | test_phase3.py drill-down |
| Sample B teach demo | 5 records, total 4,050 -> 26,400 after one taught pattern, undo verified | test_phase3.py + NiceGUI smoke |
| IntegrityIQ bridge | 30x18, score 93.42, PASS WITH WARNINGS, 169 issues (0 Critical, 74 High, 95 Medium), rules 9/15 | bridge_fixture/report.json + bridge_result.json, run 14 Dec 2026 vs IntegrityIQ v8.0.0 CLI --no-record |
| Ports | NiceGUI 8505 primary; Streamlit 8504 fallback | main.py PORT; Streamlit launcher |

Not claimed: real-world accuracy, calibrated confidence, OCR, LLM
quality (rephrase untested), blind generalisation, WCAG conformance.
