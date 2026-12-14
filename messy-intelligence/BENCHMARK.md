# Messy Intelligence — extraction benchmark (v2)

Deterministic SYNTHETIC labelled data. Main set: 252 records x 5 seeds (42-46) with ground-truth fields, planted format variations and hard cases. Plus held-out template families (120 records, shapes never used in the main generator), 160 negative snippets (no transaction fields), and 32 hand-written adversarial cases (developer-authored synthetic, NOT blind held-out data). Generated and scored by `benchmark_extraction.py`; re-run to reproduce. Synthetic data measures the extractor against its own format family — not accuracy on arbitrary real-world text.

## Headline (main set, 5 seeds, mean ± std)

- Record-level exact accuracy: 83.4% ± 2.0% (seed 42: 218/252; 252 recovered end-to-end as lines)
- Precision on asserted values: 99.06% ± 0.24% (correct / claimed; seed 42: 2090/2103 claimed)
- Mean heuristic confidence (seed 42): 0.90 — heuristic, uncalibrated; see ECE/Brier below
- False inference: 0/271 inferred values wrong across 5 seeds; Wilson 95% upper bound 1.4%
- Unknown detection (seed 42): 1152/1165 absent fields left absent (98.9%)
- Record boundaries: precision 0.845, recall 0.667, F1 0.745 (60 correct, 11 spurious, 30 missed, 60 blobs)

## Per-field precision / recall / F1 (pooled 5 seeds)

| Field | TP | FP | FN | Wrong | Precision [Wilson 95%] | Recall [Wilson 95%] | F1 |
|---|---|---|---|---|---|---|---|
| date | 1168 | 0 | 0 | 0 | 1.000 [0.997-1.000] | 1.000 [0.997-1.000] | 1.000 |
| person_name | 1183 | 0 | 77 | 0 | 1.000 [0.997-1.000] | 0.939 [0.924-0.951] | 0.968 |
| phone | 1079 | 92 | 0 | 0 | 0.921 [0.905-0.936] | 1.000 [0.996-1.000] | 0.959 |
| email | 311 | 0 | 0 | 0 | 1.000 [0.988-1.000] | 1.000 [0.988-1.000] | 1.000 |
| order_id | 696 | 0 | 0 | 0 | 1.000 [0.995-1.000] | 1.000 [0.995-1.000] | 1.000 |
| product | 1220 | 0 | 40 | 0 | 1.000 [0.997-1.000] | 0.968 [0.957-0.977] | 0.984 |
| category | 362 | 7 | 0 | 0 | 0.981 [0.961-0.991] | 1.000 [0.989-1.000] | 0.990 |
| quantity | 1260 | 0 | 0 | 0 | 1.000 [0.997-1.000] | 1.000 [0.997-1.000] | 1.000 |
| unit_price | 233 | 0 | 0 | 0 | 1.000 [0.984-1.000] | 1.000 [0.984-1.000] | 1.000 |
| amount | 1084 | 0 | 0 | 0 | 1.000 [0.996-1.000] | 1.000 [0.996-1.000] | 1.000 |
| city | 794 | 0 | 0 | 0 | 1.000 [0.995-1.000] | 1.000 [0.995-1.000] | 1.000 |
| payment_method | 218 | 0 | 0 | 0 | 1.000 [0.983-1.000] | 1.000 [0.983-1.000] | 1.000 |
| paid_status | 837 | 0 | 0 | 0 | 1.000 [0.995-1.000] | 1.000 [0.995-1.000] | 1.000 |

Macro (mean of fields): P 0.992 R 0.993 F1 0.992. Micro (pooled counts): P 0.991 R 0.989 F1 0.990.

## Confidence calibration (heuristic score, pooled)

ECE 0.0992, Brier 0.0176 over 10544 asserted values. The score is a feature-derived heuristic (match prior, validation, contextual agreement, provenance class, ambiguity), not a calibrated probability.

| Bin | n | Mean confidence | Accuracy |
|---|---|---|---|
| 0.5-0.6 | 92 | 0.550 | 0.000 |
| 0.6-0.7 | 205 | 0.630 | 1.000 |
| 0.7-0.8 | 483 | 0.752 | 0.986 |
| 0.8-0.9 | 3505 | 0.847 | 1.000 |
| 0.9-1.0 | 6259 | 0.957 | 1.000 |

Selective prediction (assert only at/above threshold):

| Threshold | Coverage | Precision on asserted | n |
|---|---|---|---|
| 0.00 | 100.0% | 0.9906 | 10544 |
| 0.60 | 99.1% | 0.9993 | 10452 |
| 0.75 | 95.2% | 1.0 | 10036 |
| 0.85 | 90.8% | 1.0 | 9576 |
| 0.90 | 59.4% | 1.0 | 6259 |
| 0.95 | 44.2% | 1.0 | 4664 |

## Held-out template families (120 records)

Record exact 0/120 (0.0%); precision on asserted 99.23% (515/519). Shapes: WhatsApp-style, invoice lines, dash-ledger, 'Tk. X/-' notation — none in the main generator, so this is the honest generalisation probe.
- missing · person_name: 90
- missing · quantity: 90
- missing · amount: 60
- missing · product: 55
- missing · paid_status: 30
- false_positive · category: 4

## Negatives (160 snippets, no transaction fields)

False claims: 43 asserted values over 160 snippets (0.27 per snippet); unknown detection 97.9% of 2080 absent fields.
- false_positive · date: 25
- false_positive · product: 13
- false_positive · quantity: 5

## Adversarial hand-written (32 cases, synthetic, developer-authored — not blind)

Record exact 23/32 (71.9%); precision on asserted 94.98% (208/219).
- [false_positive · unit_price] want=None got=2000.0 — Rahim Uddin paid 500tk advance, total bill 2,000tk for 2x Backpack, phone 01712345678
- [wrong_value · amount] want=2000.0 got=500.0 — Rahim Uddin paid 500tk advance, total bill 2,000tk for 2x Backpack, phone 01712345678
- [false_positive · unit_price] want=None got=750.0 — Fatema Jahan has 5k followers and paid 750tk for 1x Yoga Mat, phone 01812345678
- [wrong_value · amount] want=750.0 got=5000.0 — Fatema Jahan has 5k followers and paid 750tk for 1x Yoga Mat, phone 01812345678
- [false_positive · unit_price] want=None got=700.0 — Tanvir Hasan paid 300tk, unpaid balance 700tk, 1x USB Cable, phone 01512345678
- [false_positive · amount] want=None got=300.0 — Tanvir Hasan paid 300tk, unpaid balance 700tk, 1x USB Cable, phone 01512345678
- [false_positive · paid_status] want=None got='unpaid' — Tanvir Hasan paid 300tk, unpaid balance 700tk, 1x USB Cable, phone 01512345678
- [wrong_value · product] want='LED Bulb' got='Led Bulb At' — Sumon Sarkar bought 10 pcs LED Bulb at 180tk each, total 1,800tk, phone 01711112222
- [missing · product] want='Canvas Tote Bag' got=None — Sharmin Akter | 15/03/2026 | Canvas Tote Bag | 3 pcs | 1,350tk | 01722223333 | unpaid
- [false_positive · unit_price] want=None got=60.0 — Kamal Hossain paid 250tk for 1x Phone Case, delivery charge 60tk extra, phone 01822223333
- [wrong_value · product] want='Running Shoes' got='Running Shoes Size 42' — Lima Rahman paid 2,200tk for 2x Running Shoes size 42, phone 01922223333
- [wrong_value · product] want='Notebook Pack' got='Notebook Pack Each' — Sadia Khan paid 1,250tk for 5x Notebook Pack @ 250tk each, phone 01933334444
- [missing · person_name] want='R. Uddin' got=None — Customer: R. Uddin, item: Leather Wallet, qty: 2, total 1,900tk, phone 01544445555

## Error taxonomy (main set, pooled 5 seeds)

- false_positive · phone: 92
- missing · person_name: 77
- missing · product: 40
- false_positive · category: 7

Examples (seed 42, first 8):

- [missing · product · unpaid-pcs] want='Bamboo Serving Tray' got=None — Mim Mondal | 09/01/2026 | Bamboo Serving Tray | 2 pcs | BDT 5,000 | 01543303654 | unpaid, order #S-7548, mim.mondal@example.com
- [missing · person_name · lowercase-name] want='Rina Mia' got=None — rina mia, 25.01.2026 paid BDT 5,700 for 6x Glass Storage Jar, phone 01934 873471, order #L-9849, category Furniture, Sylhet
- [false_positive · phone · invalid-date-short-phone] want=None got='01712-345' — Sadia Khan, 32/13/2026 paid 5,200 taka for 1x Portable Fan, phone 01712-345, order #H-5471, Dhaka
- [false_positive · phone · invalid-date-short-phone] want=None got='01712-345' — Lima Afrin, 32/13/2026 paid BDT 15,000 for 6x Saree Blouse, phone 01712-345, Dhaka
- [missing · person_name · lowercase-name] want='Tabassum Tabassum' got=None — tabassum tabassum, Mar 2, 2026 paid BDT 4,500 for 3x LED Bulb, phone 01588771906, order #C-4750
- [false_positive · phone · invalid-date-short-phone] want=None got='01712-345' — Faruk Siddiqua, 32/13/2026 paid 2850tk for 3x Water Bottle, phone 01712-345, category Kitchen, Chittagong
- [missing · person_name · lowercase-name] want='Anika Ahmed' got=None — anika ahmed, 18.01.2026 paid 3,600 BDT for 1x Hand Bag, phone +8801570076617, order #C-6277, category Kitchen
- [false_positive · phone · invalid-date-short-phone] want=None got='01712-345' — Imran Begum, 32/13/2026 paid Tk 540 for 3x Steel Water Jug, phone 01712-345, imran.begum@example.com, Rangpur, category Travel

## Record-boundary evaluation (separate from fields)

| Blob kind | Blobs | True | Predicted | Correct | Spurious | Missed |
|---|---|---|---|---|---|---|
| lowercase record start (hard) | 5 | 15 | 12 | 5 | 2 | 5 |
| no-verb/no-currency record (hard) | 5 | 15 | 10 | 5 | 0 | 5 |
| one record per line | 10 | 30 | 30 | 20 | 0 | 0 |
| prose sentences | 30 | 60 | 60 | 30 | 0 | 0 |
| semicolon-joined (hard) | 10 | 30 | 19 | 0 | 9 | 20 |

## Honest limits

- Synthetic and format-family-bound; held-out shapes score lower by design and are the better guide.
- Adversarial cases were written by the developer knowing the engine; they probe traps, they do not estimate field accuracy.
- Confidence is a heuristic until calibrated on labelled real data; ECE/Brier above measure it only on this synthetic family.
- paid_status ground truth follows wording; percent and URL fields are not benchmarked.
