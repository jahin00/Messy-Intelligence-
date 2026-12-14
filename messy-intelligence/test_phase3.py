"""Phase 3 checks: review queue, KPI drill-down, dictionary/provenance
export, Sample B teach demo. Run: python3 test_phase3.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import messy_intel as mi

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


text = open(os.path.join(HERE, "sample_messy.txt"),
            encoding="utf-8").read()
df, confs, metas = mi.parse_text_detailed(text)
issues, summary = mi.find_discrepancies(df, metas=metas)
check("sample regression 30/266200/12",
      len(df) == 30 and summary["total"] == 12
      and mi.compute_kpis(df, metas, issues)["total_amount"] == 266200)

q = mi.review_queue(df, metas, issues)
cats = {}
for i in q:
    cats[i["category"]] = cats.get(i["category"], 0) + 1
check("queue has unknown/low/discrepancy items",
      cats.get("unknown", 0) == 4 and cats.get("low_confidence", 0) > 0
      and cats.get("discrepancy", 0) == 12)
check("queue risk-ordered descending",
      all(q[i]["risk"] >= q[i + 1]["risk"] for i in range(len(q) - 1)))
check("risk = severity x (1-confidence)",
      all(abs(i["risk"] - round(i["severity"] * (1 - i["confidence"]), 4))
          < 1e-9 for i in q))
check("every item icon+text label (never colour-only)",
      all(i["icon"] and "—" in i["label"] for i in q))
check("unknown required tops queue (risk 3.0)",
      q[0]["category"] == "unknown" and q[0]["risk"] == 3.0)
only_unknown = mi.review_queue(df, metas, issues, include=["unknown"])
check("filter include=['unknown']", len(only_unknown) == 4
      and all(i["category"] == "unknown" for i in only_unknown))
check("dataset-level totals issue in queue (entry 0)",
      any(i["entry_no"] == 0 and i["field"] == "totals_mismatch"
          for i in q))

# inferred: synthetic meta injection
metas2 = [dict(m) for m in metas]
metas2[0] = dict(metas2[0])
metas2[0]["amount"] = dict(metas2[0]["amount"],
                           provenance_class="inferred", confidence=0.6)
q2 = mi.review_queue(df, metas2, issues)
inf = [i for i in q2 if i["category"] == "inferred"]
check("inferred listed once, not also low-confidence",
      len(inf) == 1 and not any(
          i["entry_no"] == 1 and i["field"] == "amount"
          and i["category"] == "low_confidence" for i in q2))
check("inferred excluded from KPI total",
      mi.compute_kpis(df, metas2, issues)["total_amount"] == 266200 - 4500)

drill = mi.kpi_drilldown(df, metas, "amount")
check("drill-down contributing total = KPI total",
      drill["total"] == 266200 and len(drill["contributing"]) == 28
      and drill["excluded"] == [])
check("drill-down rows carry span+rule+class",
      all(r["source_span"] and r["rule_id"] and r["provenance_class"]
          in mi.ADMITTED_CLASSES for r in drill["contributing"]))
check("drill-down span slices raw text",
      all(r["raw_text"][r["span_start"]:r["span_end"]] == r["source_span"]
          for r in drill["contributing"]
          if r["span_start"] is not None))
drill2 = mi.kpi_drilldown(df, metas2, "amount")
check("drill-down excluded inferred with reason",
      len(drill2["excluded"]) == 1
      and "inferred" in drill2["excluded"][0]["excluded_reason"]
      and drill2["total"] == 266200 - 4500)

dd = mi.data_dictionary(df, metas)
check("dictionary one row per field with coverage",
      len(dd) == len(mi.FIELD_COLUMNS)
      and all(r["records"] == 30 for r in dd))
amt = [r for r in dd if r["field"] == "amount"][0]
check("dictionary amount filled 28 required",
      amt["filled"] == 28 and amt["required"] is True)
check("dictionary CSV header", mi.data_dictionary_csv(df, metas)
      .splitlines()[0].startswith("field,definition,type,required"))
prov = mi.provenance_csv(df, metas).splitlines()
check("provenance CSV rows = records x fields",
      len(prov) == 1 + 30 * len(mi.FIELD_COLUMNS)
      and "provenance_class" in prov[0] and "rule_id" in prov[0])

# Sample B: unrecognised shorthand cluster demos teaching
b = open(os.path.join(HERE, "sample_b_teach.txt"),
         encoding="utf-8").read()
bdf, _bc, _bm = mi.parse_text_detailed(b)
check("sample B 7 records, shorthand amounts unknown (not guessed)",
      len(bdf) == 7 and bdf["amount"].notna().sum() == 2)
lane = mi.failure_lane(b)
check("sample B failure lane clusters shorthand shape x5",
      lane and lane[0]["count"] == 5
      and lane[0]["missing_fields"].get("amount") == 5)
cp = mi.make_custom_pattern("colon-amount", "amount", "regex",
                            r"::\s*([\d,]+)\s*::")
prev = mi.preview_pattern(cp, b)
check("sample B teach preview 5 matches/5 new fills/0 conflicts",
      prev["counts"]["matches"] == 5
      and prev["counts"]["new_fills"] == 5
      and prev["counts"]["accepted_conflicts"] == 0)
check("sample B replay gate passes",
      mi.replay_gate(cp, b)["verdict"] == "pass")
adf, _ac, _am = mi.parse_text_detailed(b, custom_patterns=[cp])
check("after teaching, all 7 amounts filled",
      adf["amount"].notna().sum() == 7
      and float(adf["amount"].sum()) == 750 + 4500 + 3200 + 7800
      + 1250 + 5600 + 3300)

print(f"\n{22 - len(fails)}/22 phase-3 checks passed"
      if not fails else f"\nFAILURES: {fails}")
raise SystemExit(1 if fails else 0)
