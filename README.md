# Messy Intelligence v2.0.0

**Never guesses. Always shows its evidence.**

Messy Intelligence turns messy operational text — chat-style notes,
notebook lines, shorthand records — into a clean, traceable table.
It is a deterministic, rule-based extraction and investigation tool:
no ML model, no LLM extraction, no invented values. A field the text
does not support stays **unknown**, labelled as such, instead of being
filled with a plausible guess.

```
Rahim Uddin, 12/03/2026 paid 4,500tk for 3x Wireless Mouse order #A-1023
        ↓  extract (with per-cell provenance + source span)
date=2026-03-12 · person=Rahim Uddin · amount=4500 · qty=3 · product=Wireless Mouse
```

## What it refuses to do

- **Never invents a value.** Missing stays unknown; initials are never
  expanded; a missing date is never replaced with today.
- **Never silently infers.** Anything inferred is labelled `inferred`,
  shown to you, and excluded from KPI totals and confirmed
  discrepancies (injection-tested).
- **Never auto-confirms a discrepancy or auto-merges records.**
  Detection and confirmation are separate states; a human decides.
- **Never applies a taught pattern silently.** Every new pattern gets
  a dry-run preview (matches / near-misses / conflicts) and a replay
  gate over the golden sample and prior corrections before commit,
  with versioning and undo.
- **No OCR, no LLM-written numbers.** The optional LLM rephrase in the
  Streamlit fallback is untested and off the headline path; the rule
  engine owns every number.

## Quickstart

Two UIs, one canonical engine (`messy_intel.py`). **NiceGUI is the
primary UI**; Streamlit is a frozen minimal fallback.

NiceGUI (primary, port 8505):

```bash
cd messy-intelligence-nicegui
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python main.py        # http://localhost:8505
```

Windows: double-click `Launch Messy Intelligence (NiceGUI).bat`.

Streamlit (fallback, port 8504):

```bash
cd messy-intelligence
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py --server.port 8504
```

Windows: double-click `Launch Messy Intelligence.bat`.

First run: click **Sample A — organise now** (30 synthetic records,
one click to a clean table), then **Sample B** to see the teach loop
on an unrecognised shorthand cluster. Stop any old copy of the app
fully before replacing files with a new version.

## How it works

1. **Capture** — paste text or upload `.txt` / `.csv` / `.xlsx`;
   multi-record paragraphs are split into records.
2. **Extract** — built-in patterns plus patterns you teach by format
   tokens, by example, or by regex (priority: your explicit patterns
   > taught examples > built-in; same-priority conflicts are flagged,
   never silently resolved).
3. **Evidence** — every cell carries a provenance class, rule id and
   source character span:

   | Class | Meaning | Enters KPIs / confirmed discrepancies? |
   |---|---|---|
   | `extracted` | literal span in the source | yes |
   | `normalized` | deterministic transform of a literal (`5k` → 5000) | yes |
   | `declared` | a run-level setting you chose (e.g. day-first dates) | yes, tagged |
   | `inferred` | system guess | **no — shown, excluded, counted** |
   | `unknown` | nothing supports a value | no |

   Confidence is a feature-derived **heuristic score with tiers**,
   labelled uncalibrated until labelled real data exists.
4. **Investigate** — risk-ordered review queue, discrepancy
   investigations with rule ids (`DISC-01`…`DISC-09`) and
   confirmed/potential states, KPIs with coverage, excluded-inferred
   counts and a range over open discrepancies, drill-down from any
   KPI to its contributing rows and source spans.
5. **Teach & correct** — failure-lane shape clusters, teach preview,
   replay gate, correction promotion (never auto-commits), product
   catalogue with alias table (fuzzy matches are suggestions only).
6. **Export** — clean CSV + data dictionary CSV + per-cell provenance
   CSV + report + corrections log.

Quality is reported as a decomposed **Capture–Evidence Quality
Index** (Capture / Evidence / Validity / Consistency, geometric
mean) — a runtime measure, explicitly **not accuracy**. On the
bundled sample: 95.3 (Capture 95.6, Evidence 100, Validity 99.6,
Consistency 86.7), hand-verified in tests.

## Measured results (all synthetic — read the denominators)

From `messy-intelligence/BENCHMARK.md`, reproducible with
`python benchmark_extraction.py`. Synthetic data measures the
extractor against its own format family, **not** accuracy on
arbitrary real-world text.

| Measure | Result | Denominator / note |
|---|---|---|
| Record-exact accuracy | **83.4% ± 2.0%** | 252 records × 5 seeds (42–46), synthetic |
| Precision on asserted values | **99.06% ± 0.24%** | correct / claimed values, same set |
| False inference | **0 / 271** | inferred values wrong; Wilson 95% upper bound **1.4%** |
| Held-out template families | record-exact **0/120**, precision on asserted **99.23%** (515/519) | shapes never in the main generator — it misses fields on new shapes rather than guessing wrong |
| Confidence calibration | ECE **0.099**, Brier 0.018 | 10,544 asserted values; heuristic score, not a probability |
| Teach-loop ablation | coverage **61.3% → 79.2%** (+17.86pp) | 120 held-out-shape records, 4 taught patterns; patterns authored knowing the shapes — simulates teaching after seeing failures, not blind generalisation |
| Adversarial hand-written | 23/32 exact, 94.98% precision on asserted | developer-authored synthetic, **not blind** |
| Negatives | 43 false claims / 160 snippets | no-transaction snippets; known weak spots listed in BENCHMARK.md |

Bundled sample regression: 30 records, total amount 266,200,
12 discrepancies (10 confirmed / 2 potential) — a regression fixture,
not an accuracy claim.

## IntegrityIQ bridge

`messy-intelligence/bridge_integrityiq.py` exports the sample as
clean CSV + data dictionary + provenance and, given an IntegrityIQ
checkout, runs its headless CLI over the export. Measured on
14 Dec 2026 (IntegrityIQ v8.0.0, `--no-record`): 30 × 18 table,
quality score **93.42/100**, gate **PASS WITH WARNINGS**, 169
non-critical issues (0 Critical; 159 are required-values-present
failures — the optional fields Messy Intelligence honestly left
blank). Fixture outputs ship in `messy-intelligence/bridge_fixture/`.
That is all the bridge claims: messy text → traceable table →
independently gated, warnings and all.

## Boundaries with sibling projects

- **Messy Intelligence** — *What information is in this messy text?*
  Text → structured records with evidence.
- **IntegrityIQ** — *Can I trust this dataset?* Profiles and gates an
  already-structured table. Messy Intelligence does not reimplement
  its profiling/outlier/drift rules; the bridge above is the handoff.
- **ScopeIQ** — *What should be built?* Client brief → scope/effort.
  Different input domain; shared discipline only (deterministic
  engine owns the numbers, nothing invented), no integration claimed.

## Limits / NOT list

- Rule-based: new shorthand shapes are missed (see held-out 0/120)
  until taught. Product detection and lowercase person names are the
  weakest fields; day-first dates are a declared assumption.
- Confidence is a heuristic until calibrated on labelled real data.
- No OCR/PDF/image ingestion, no LLM extraction or LLM-written
  claims, no forecasting, automation/scheduling, live integrations,
  RBAC or Business Profiles. No fuzzy matching as a decision-maker.
  No accuracy number without its denominator and the word "synthetic".
- Teach flow is desktop-first; review/KPI views wrap on narrow
  screens. Accessibility: icon+text status (never colour-only),
  visible focus — not a full WCAG audit.

## Package layout

```
messy-intelligence-v2.0.0/
├── README.md · CLAIMS.md · CHANGELOG.md · VERSION · LICENSE
├── docs/            case study, demo script, screenshots list, CV bullets
├── messy-intelligence/          canonical engine + Streamlit fallback (8504)
│   ├── messy_intel.py           ONE canonical engine — edit here
│   ├── sync_engine.py           copies engine/tests/samples to NiceGUI (--check = drift gate)
│   ├── benchmark_extraction.py · BENCHMARK.md
│   ├── bridge_integrityiq.py · bridge_fixture/
│   └── test_engine.py · test_phase1.py · test_phase2.py · test_phase3.py
└── messy-intelligence-nicegui/  primary UI (8505), byte-identical engine copy
```

After editing the canonical engine: `python sync_engine.py` from
`messy-intelligence/`, then `python sync_engine.py --check` must
print `in sync`.

## Tests

```bash
cd messy-intelligence
python test_engine.py && python test_phase1.py && \
python test_phase2.py && python test_phase3.py
python sync_engine.py --check
```

Same suite runs in the NiceGUI folder, plus its simulated-user
smoke tests (`pytest test_smoke.py`, needs NiceGUI installed).
