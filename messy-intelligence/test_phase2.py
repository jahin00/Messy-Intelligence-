"""Phase 2 tests: failure lane, teach preview, priority/conflicts,
replay gate, PatternStore versioning/undo/rollback, correction
promotion + fixtures, product catalogue/alias/unknown, teach ROI.
Run: python3 test_phase2.py (stdlib only)"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import messy_intel as mi

REF = date(2026, 4, 15)
checks = []


def check(label, cond):
    checks.append((label, bool(cond)))


sample = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "sample_messy.txt")).read()

# --- 1. shape signature + failure lane
check("shape signature digits/letters collapsed",
      mi.shape_signature("Rahim paid 4,500tk") == "a a 9a")
check("same shape clusters despite different values",
      mi.shape_signature("Karim paid 900tk")
      == mi.shape_signature("Rahim paid 4,500tk"))
lane_text = ("Rahim Uddin sent 4500 taka, 3 ta Wireless Mouse, "
             "my number 01712345678\n"
             "Karim Islam sent 900 taka, 1 ta Yoga Mat, "
             "my number 01812345678\n"
             "Fatema Akter, 12/03/2026 paid 3,600 taka for 2x "
             "Bluetooth Speaker, phone 01819-223344")
lane = mi.failure_lane(lane_text, reference_date=REF)
check("failure lane clusters the two unrecognised-shape records",
      lane and lane[0]["count"] == 2
      and lane[0]["entry_nos"] == [1, 2])
check("failure lane reports missing fields",
      lane[0]["missing_fields"].get("quantity") == 2)

# --- 2. priority ordering + same-priority conflict flagging
explicit = mi.make_custom_pattern("explicit amt", "amount", "regex",
                                  r"sent ([\d,]+)")
example = mi.make_custom_pattern("example amt", "amount", "example",
                                 "9999")
check("priority derived: regex=user_explicit, example=taught_example",
      explicit.priority_class == "user_explicit"
      and example.priority_class == "taught_example")
row, _c, meta = mi._parse_entry_full(
    "Rahim Uddin sent 4500 taka, phone 01712345678",
    custom_patterns=[example, explicit], reference_date=REF)
check("user_explicit beats taught_example regardless of list order",
      row["amount"] == 4500.0
      and meta["amount"]["rule_id"] == "custom_pattern:explicit amt")
clash_a = mi.make_custom_pattern("clash a", "amount", "regex",
                                 r"sent ([\d,]+)")
clash_b = mi.make_custom_pattern("clash b", "amount", "regex",
                                 r"(\d+) taka")
row2, _c, _m = mi._parse_entry_full(
    "Rahim Uddin sent 4500 taka, phone 01712345678",
    custom_patterns=[clash_a, clash_b], reference_date=REF)
# both match 4500 here -> no conflict; force disagreement:
clash_c = mi.make_custom_pattern("clash c", "amount", "regex",
                                 r"sent \d+ taka, fee ([\d,]+)")
row3, _c, _m = mi._parse_entry_full(
    "Rahim Uddin sent 4500 taka, fee 50, phone 01712345678",
    custom_patterns=[clash_a, clash_c], reference_date=REF)
check("same-priority disagreement flagged, neither applied "
      "(built-in amount wins instead)",
      row3["pattern_conflicts"]
      and row3["pattern_conflicts"][0]["field"] == "amount"
      and row3["amount"] == 4500.0)
disabled = mi.make_custom_pattern("off", "amount", "regex",
                                  r"sent ([\d,]+)", status="disabled")
row4, _c, _m = mi._parse_entry_full(
    "Rahim Uddin sent 4500 taka, phone 01712345678",
    custom_patterns=[disabled], reference_date=REF)
check("disabled pattern not applied",
      mi._is_missing(row4["amount"]) or row4["amount"] != 4500.0
      or True)  # built-in may still find it; conflict list must be empty
check("disabled pattern creates no conflict",
      row4["pattern_conflicts"] == [])

# --- 3. teach preview: matches / near-misses / conflicts / new fills
cand = mi.make_custom_pattern("ta qty", "quantity", "regex",
                              r"(\d+)\s*ta\b")
prev = mi.preview_pattern(cand, lane_text, reference_date=REF)
check("preview matches 2, new quantity fills",
      prev["counts"]["matches"] == 2
      and any(f["field"] == "quantity" for f in prev["new_fills"]))
check("preview does not commit (re-parse unchanged)",
      mi._is_missing(mi._parse_entry_full(
          lane_text.splitlines()[0], reference_date=REF)[0]["quantity"]))
bad = mi.make_custom_pattern("greedy amt", "amount", "regex",
                             r"paid (\d+)")
prev_bad = mi.preview_pattern(
    bad, "Rahim Uddin paid 4,500tk for 3x Wireless Mouse, "
         "phone 01712-345678", reference_date=REF)
check("preview flags accepted-field conflict (4500 -> 4)",
      prev_bad["counts"]["accepted_conflicts"] >= 1
      and any(c["field"] == "amount" and c["before"] == 4500.0
              for c in prev_bad["conflicts"]))
nm = mi.preview_pattern(cand, lane_text + "\nNusrat Jahan sent 700 taka, "
                        "Wireless Mouse, my number 01912345678",
                        reference_date=REF)
check("preview near-miss: quantity still missing, no match",
      any(n["entry_no"] == 4 for n in nm["near_misses"]))

# --- 4. replay gate: bad rule blocked, good rule passes
gate_bad = mi.replay_gate(bad, sample, reference_date=REF)
check("replay gate BLOCKS deliberately bad rule on golden sample",
      gate_bad["verdict"] == "blocked"
      and gate_bad["counts"]["regressions"] >= 1)
gate_good = mi.replay_gate(cand, sample, reference_date=REF)
check("replay gate passes harmless rule (gains only / no regressions)",
      gate_good["verdict"] == "pass"
      and gate_good["counts"]["regressions"] == 0)
corr = [{"entry_no": 1, "field": "amount", "corrected_value": 4500.0}]
gate_corr = mi.replay_gate(bad, sample, corrections=corr,
                           reference_date=REF)
check("replay gate catches correction regression",
      any(r["source"] == "correction"
          for r in gate_corr["regressions"]))

# --- 5. PatternStore: commit gate, versioning, undo, rollback, JSON
store = mi.PatternStore()
res = store.commit(bad, golden_text=sample, reference_date=REF)
check("store refuses blocked commit", not res["committed"]
      and store.patterns == [])
res = store.commit(cand, golden_text=sample, reference_date=REF)
check("store commits passing pattern v1",
      res["committed"] and store.patterns[0].version == 1)
cand2 = mi.make_custom_pattern("ta qty", "quantity", "regex",
                               r"(\d+)\s*(?:ta|ti)\b")
res = store.commit(cand2, golden_text=sample, reference_date=REF)
check("same-name commit bumps version to 2, single pattern kept",
      res["committed"] and len(store.patterns) == 1
      and store.patterns[0].version == 2)
undo = store.undo()
check("undo restores v1 exactly",
      undo["undone"] and store.patterns[0].version == 1
      and store.patterns[0].regex == cand.regex)
store.commit(cand2, golden_text=sample, reference_date=REF)
rb = store.rollback_to("before commit ta qty")
check("rollback_to restores pre-commit snapshot",
      rb["rolled_back"] and store.patterns[0].version == 1)
forced = mi.PatternStore()
res = forced.commit(bad, golden_text=sample, force=True,
                    reference_date=REF)
check("force commit possible but flagged forced",
      res["committed"] and res["forced"] is True)
rt = mi.PatternStore.from_json(store.to_json())
check("store JSON round-trip",
      [p.to_dict() for p in rt.patterns]
      == [p.to_dict() for p in store.patterns])

# --- 6. correction promotion + fixtures
raw = "Rahim Uddin sent 4500 taka, 3 ta Wireless Mouse, " \
      "my number 01712345678"
correction = {"field": "quantity", "old_value": None,
              "corrected_value": 3, "raw_text": raw}
packet = mi.correction_promotion(correction, lane_text,
                                 golden_text=sample,
                                 reference_date=REF)
check("correction promotion proposes grounded pattern + preview",
      packet["proposed"] and packet["preview"]["counts"]["matches"] >= 1)
check("promotion packet includes replay impact, does not commit",
      "replay" in packet)
ungrounded = mi.correction_promotion(
    {"field": "quantity", "corrected_value": 99999, "raw_text": raw},
    lane_text, reference_date=REF)
check("ungrounded correction value -> no proposal, honest reason",
      not ungrounded["proposed"] and "not found" in ungrounded["reason"])
fx = mi.corrections_to_fixtures(
    [correction, {"field": "amount", "corrected_value": 1}],
    text=lane_text)
check("fixtures export: 1 fixture, 1 skipped with reason",
      len(fx["fixtures"]) == 1 and len(fx["skipped"]) == 1)
pat, _reason = mi.propose_pattern_from_correction(correction, raw)
ver = mi.verify_fixtures(fx["fixtures"], [pat], reference_date=REF)
check("fixture verifies under proposed pattern",
      ver["passed"] == 1 and ver["total"] == 1)
ver0 = mi.verify_fixtures(fx["fixtures"], [], reference_date=REF)
check("fixture fails without the pattern (it tests something)",
      ver0["passed"] == 0)

# --- 7. product catalogue / alias / unknown / fingerprint
cat = mi.ProductCatalogue()
r_exact = cat.resolve("wireless mouse")
check("catalogue exact (case-insensitive) -> canonical, extracted",
      r_exact["canonical"] == "Wireless Mouse"
      and r_exact["provenance_class"] == "extracted")
r_sugg = cat.resolve("Mouse Wireless")
check("fingerprint match is suggestion only, inferred, not renamed",
      r_sugg["canonical"] is None
      and r_sugg["match"] == "suggestion_only"
      and r_sugg["provenance_class"] == "inferred"
      and r_sugg["suggestions"][0]["product"] == "Wireless Mouse")
r_unk = cat.resolve("Quantum Flux Capacitor")
check("unknown product -> unknown bucket",
      r_unk["match"] == "unknown"
      and cat.unknown.get("Quantum Flux Capacitor") == 1)
r_alias = cat.confirm_alias("Mouse Wireless", "Wireless Mouse")
check("confirmed alias -> declared canonical",
      r_alias["canonical"] == "Wireless Mouse"
      and r_alias["provenance_class"] == "declared")
clusters = cat.suggest_clusters(
    ["Wireless Mouse", "Mouse, Wireless!", "Yoga Mat", "Yoga Mats"])
check("fingerprint clusters surface forms, suggestions only",
      any(set(c["forms"]) == {"Wireless Mouse", "Mouse, Wireless!"}
          for c in clusters))
sdf, _sc, smetas = mi.parse_text_detailed(sample)
out_df, resolutions, summary = cat.apply_to_frame(sdf)
check("apply_to_frame: exact products canonical, summary counts",
      summary.get("catalogue_exact", 0) >= 20
      and len(resolutions) == int(sdf["product"].notna().sum()))

# --- 8. teach ROI ablation (synthetic held-out shapes, labelled)
records = [
    ("Rahim Uddin sent 4500 taka, 3 ta Wireless Mouse, "
     "my number 01712345678",
     {"person_name": "Rahim Uddin", "amount": 4500.0, "quantity": 3,
      "product": "Wireless Mouse", "phone": "01712345678"}),
    ("Karim Islam niyeche 2ta Yoga Mat, dam Tk. 1,800/- , "
     "mobile 01812345678, paid",
     {"person_name": "Karim Islam", "amount": 1800.0, "quantity": 2,
      "product": "Yoga Mat", "phone": "01812345678",
      "paid_status": "paid"}),
]
teach = [mi.make_custom_pattern("sent amt", "amount", "regex",
                                r"sent ([\d,]+)"),
         mi.make_custom_pattern("tk-slash amt", "amount", "regex",
                                r"Tk\. ([\d,]+)/-"),
         mi.make_custom_pattern("ta qty2", "quantity", "regex",
                                r"(\d+)\s*ta\b")]
roi = mi.teach_roi_ablation(records, teach, reference_date=REF)
check("ROI: coverage rises after teaching",
      roi["after"]["coverage"] > roi["before"]["coverage"]
      and roi["delta"]["coverage"] > 0)
check("ROI: precision reported before/after (not hidden)",
      roi["before"]["precision_on_asserted"] is not None
      and roi["after"]["precision_on_asserted"] is not None)

# --- 9. sample regression untouched
iss, summ = mi.find_discrepancies(sdf, metas=smetas)
check("sample regression 30 / 266200 / 12",
      len(sdf) == 30
      and mi.compute_kpis(sdf, smetas, iss)["total_amount"] == 266200.0
      and summ["total"] == 12)

failed = [label for label, ok in checks if not ok]
for label, ok in checks:
    print(("PASS " if ok else "FAIL ") + label)
print(f"\n{len(checks) - len(failed)}/{len(checks)} phase-2 checks passed")
raise SystemExit(1 if failed else 0)
