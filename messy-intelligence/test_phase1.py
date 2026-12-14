"""Phase 1 tests: provenance, heuristic confidence, discrepancy rules,
KPI admission/registry, quality index, CSV-header port.
Run: python3 test_phase1.py  (stdlib only, no pytest needed)"""
import math
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import messy_intel as mi

REF = date(2026, 4, 15)
checks = []


def check(label, cond):
    checks.append((label, bool(cond)))


# --- provenance classes + rule ids + span round-trip
text = ("Customer: Rahim Uddin, 12/03/2026 paid 4.5k for three "
        "Wireless Mouse, phone 01712-345678")
row, conf, meta = mi._parse_entry_full(text, reference_date=REF)
check("declared: labelled customer", meta["person_name"]
      ["provenance_class"] == "declared")
check("declared rule_id", meta["person_name"]["rule_id"]
      == "person_name.labelled")
check("inferred: 4.5k amount", meta["amount"]["provenance_class"]
      == "inferred" and row["amount"] == 4500)
check("inferred: number-word qty", meta["quantity"]
      ["provenance_class"] == "inferred" and row["quantity"] == 3)
check("normalized: date ISO", meta["date"]["provenance_class"]
      == "normalized" and row["date"] == "2026-03-12")
check("normalized: phone digits", meta["phone"]["provenance_class"]
      == "normalized" and row["phone"] == "01712345678")
for f, m in meta.items():
    if m["span_start"] is not None:
        check(f"span round-trip {f}",
              text[m["span_start"]:m["span_end"]] == m["provenance"])
df, confs, metas = mi.parse_text_detailed(text, reference_date=REF)
cells = mi.cell_provenance(df, metas)
check("unknown class for absent field",
      any(c["field"] == "email" and c["provenance_class"] == "unknown"
          for c in cells))
check("all classes valid", all(
    c["provenance_class"] in mi.PROVENANCE_CLASSES for c in cells))

# --- heuristic confidence: features, tiers, invalid cap, mismatch penalty
check("confidence features present",
      "match_strength_prior" in meta["amount"]["confidence_features"])
check("confidence tier valid", meta["amount"]["confidence_tier"]
      in ("high", "medium", "low"))
bad_row, _c, bad_meta = mi._parse_entry_full(
    "Sadia Khan paid 5,200tk for 1x Portable Fan, phone 01712-345",
    reference_date=REF)
check("invalid phone confidence capped low",
      bad_meta["phone"]["confidence"] <= 0.55
      and bad_meta["phone"]["confidence_tier"] == "low")
mm_row, _c, mm_meta = mi._parse_entry_full(
    "Arif Hasan, 2x Backpack @ 500tk = 2,000tk, phone 01712345678",
    reference_date=REF)
ok_row, _c, ok_meta = mi._parse_entry_full(
    "Arif Hasan, 2x Backpack @ 500tk = 1,000tk, phone 01712345678",
    reference_date=REF)
check("contextual mismatch lowers amount confidence",
      mm_meta["amount"]["confidence"] < ok_meta["amount"]["confidence"])

# --- inferred excluded from KPIs + cannot confirm discrepancy (injection)
inj = ("Rahim Uddin paid 4.5k for 2x Backpack @ 2,000tk, "
       "phone 01712345678\n"
       "Karim Islam paid 1,000tk for 1x Yoga Mat, phone 01812345678")
idf, _ic, imetas = mi.parse_text_detailed(inj, reference_date=REF)
kpis = mi.compute_kpis(idf, imetas)
check("inferred amount excluded from KPI total",
      kpis["total_amount"] == 1000.0)
check("KPI coverage reports exclusion",
      kpis["amount_coverage"]["excluded_inferred"] == 1)
check("KPI registry documents formula/denominator",
      "denominator" in mi.KPI_REGISTRY["total_amount"])
issues, _s = mi.find_discrepancies(idf, metas=imetas)
mm = [i for i in issues if i["type"] == "amount_mismatch"]
check("mismatch on inferred amount is potential, not confirmed",
      mm and all(i["state"] == "potential" for i in mm))
check("issues carry rule_id + state",
      all(i["rule_id"].startswith("DISC-") and i["state"] in
          ("confirmed", "potential") for i in issues))
# same mismatch with admitted amount stays confirmed
adm = "Rahim Uddin paid 4,500tk for 2x Backpack @ 2,000tk, phone 01712345678"
adf, _ac, ametas = mi.parse_text_detailed(adm, reference_date=REF)
aiss, _s = mi.find_discrepancies(adf, metas=ametas)
check("mismatch on admitted amount is confirmed",
      any(i["type"] == "amount_mismatch" and i["state"] == "confirmed"
          and i["rule_id"] == "DISC-06" for i in aiss))

# --- quality index: hand-verified geometric mean on the sample
sample = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "sample_messy.txt")).read()
sdf, _sc, smetas = mi.parse_text_detailed(sample)
siss, ssumm = mi.find_discrepancies(sdf, metas=smetas)
q = mi.quality_score(sdf, smetas, siss)
# capture: required cells 90, missing amount 2 + phone 2 -> 86/90
check("sample capture hand-verified", q["capture"] == 95.6)
check("sample evidence 100 (all spans, none inferred)",
      q["evidence"] == 100.0 and q["inferred_cells"] == 0)
expected = round(math.exp(sum(math.log(c) for c in
                              (95.6, 100.0, 99.6, 86.7)) / 4), 1)
check("sample index = geometric mean", q["index"] == expected == 95.3)
check("legacy DQ overall unchanged for UI", mi.dq_dimensions(
    sdf, siss)["overall"] == 81.7)
check("sample regression: 30 records / 266200 / 12 discrepancies",
      len(sdf) == 30 and mi.compute_kpis(sdf, smetas, siss)
      ["total_amount"] == 266200.0 and ssumm["total"] == 12)
krange = mi.compute_kpis(sdf, smetas, siss)["total_amount_range"]
check("KPI range brackets base total",
      krange[0] <= 266200.0 <= krange[1])

# --- CSV header handling ported from NiceGUI copy
csv_bytes = (b"customer,date,amount,phone\n"
             b"Rahim Uddin,12/03/2026,1500,01712345678\n")
entries = mi.entries_from_upload("x.csv", csv_bytes)
check("CSV header becomes labelled pairs",
      "customer: Rahim Uddin" in entries and "amount: 1500" in entries)

failed = [label for label, ok in checks if not ok]
for label, ok in checks:
    print(("PASS " if ok else "FAIL ") + label)
print(f"\n{len(checks) - len(failed)}/{len(checks)} phase-1 checks passed")
raise SystemExit(1 if failed else 0)
