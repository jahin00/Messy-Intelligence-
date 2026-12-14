"""Verification script: runs the engine on sample_messy.txt and prints
extracted shape, confidences and discrepancy counts.
Run:  python test_engine.py
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import messy_intel as mi

HERE = os.path.dirname(os.path.abspath(__file__))

def main():
    text = open(os.path.join(HERE, "sample_messy.txt"), encoding="utf-8").read()
    df, confs = mi.parse_text(text)

    print("=" * 70)
    print("EXTRACTED TABLE")
    print("=" * 70)
    print("shape:", df.shape)
    cols = ["entry_no", "date", "person_name", "phone", "order_id", "product",
            "quantity", "unit_price", "amount", "category", "city",
            "avg_confidence", "low_confidence_fields"]
    print(df[cols].to_string(index=False))

    print()
    print("=" * 70)
    print("TYPE CONFIDENCES (per detected field, across all entries)")
    print("=" * 70)
    all_conf = Counter()
    vals = {}
    for c in confs:
        for k, v in c.items():
            all_conf[k] += 1
            vals.setdefault(k, []).append(v)
    for k in sorted(vals):
        vs = vals[k]
        print(f"{k:16s} detected {len(vs):3d}x  avg conf {sum(vs)/len(vs):.2f}  "
              f"min {min(vs):.2f}  low(<0.8): {sum(1 for v in vs if v < 0.8)}")

    print()
    print("=" * 70)
    print("KPIs")
    print("=" * 70)
    kpis = mi.compute_kpis(df)
    for k, v in kpis.items():
        print(f"{k}: {v}")

    print()
    print("=" * 70)
    print("DISCREPANCIES")
    print("=" * 70)
    issues, summary = mi.find_discrepancies(df)
    print("summary:", summary)
    for i in issues:
        print(f"  entry {i['entry_no']:>3} [{i['severity']}] {i['type']}: {i['detail']}")

    print()
    print("=" * 70)
    print("DATA QUALITY AUDIT")
    print("=" * 70)
    audit = mi.data_quality_audit(df, confs)
    for k, v in audit.items():
        print(f"{k}: {v}")

    print()
    print("=" * 70)
    print("PATTERN COMPILER CHECKS")
    print("=" * 70)
    p = mi.make_custom_pattern("bd date", "date", "format", "DD/MM/YYYY")
    print("format DD/MM/YYYY ->", p.regex, "| test:", p.test("paid on 12/03/2026 ok"))
    p2 = mi.make_custom_pattern("phone by example", "phone", "example", "01712-345678")
    print("example 01712-345678 ->", p2.regex, "| test:", p2.test("call 01819-223344"))
    p3 = mi.make_custom_pattern("raw", "order_id", "regex", r"ORD-\d+")
    print("regex ORD-\\d+ ->", p3.regex, "| test:", p3.test("ref ORD-991"))
    print("detect_type checks:",
          mi.detect_type("12/03/2026"), mi.detect_type("01712-345678"),
          mi.detect_type("4,500tk"), mi.detect_type("rahim@example.com"),
          mi.detect_type("Rahim Uddin"), mi.detect_type("15%"))

    # ---- planted-issue assertions -------------------------------------
    print()
    print("=" * 70)
    print("PLANTED-ISSUE ASSERTIONS")
    print("=" * 70)
    checks = [
        ("rows extracted == 30", len(df) == 30),
        ("duplicates >= 2", summary.get("duplicate", 0) >= 2),
        ("amount_mismatch >= 2", summary.get("amount_mismatch", 0) >= 2),
        ("invalid_date >= 1", summary.get("invalid_date", 0) >= 1),
        ("date_out_of_range (future) >= 1", summary.get("date_out_of_range", 0) >= 1),
        ("missing_field >= 4 (2 phone + 2 amount entries)",
         summary.get("missing_field", 0) >= 4),
        ("outlier_amount >= 1", summary.get("outlier_amount", 0) >= 1),
        ("totals_mismatch >= 1", summary.get("totals_mismatch", 0) >= 1),
    ]
    ok = True
    for label, passed in checks:
        print(("PASS " if passed else "FAIL ") + label)
        ok = ok and passed

    # ---- v1.1 assertions ------------------------------------------------
    print()
    print("=" * 70)
    print("V1.1 ASSERTIONS")
    print("=" * 70)
    from datetime import date as _date

    # 1. multi-record detection: one paragraph, three transactions
    multi = ("Rahim purchased 3 mice for 4500 Tk. "
             "Karim ordered 2 keyboards for 3000 Tk. "
             "Nadia paid 1500 Tk for a monitor.")
    mdf, _mc, _mm = mi.parse_text_detailed(multi)
    got = [(str(r.person_name), str(r.product), r.quantity, r.amount)
           for r in mdf.itertuples()]
    print("multi-record rows:", got)
    v11 = [
        ("multi-record: exactly 3 records", len(mdf) == 3),
        ("multi-record: Rahim / Mice / 3 / 4500",
         len(mdf) >= 1 and mdf.iloc[0]["person_name"] == "Rahim"
         and mdf.iloc[0]["product"] == "Mice"
         and float(mdf.iloc[0]["quantity"]) == 3
         and float(mdf.iloc[0]["amount"]) == 4500),
        ("multi-record: Karim / Keyboards / 2 / 3000",
         len(mdf) >= 2 and mdf.iloc[1]["person_name"] == "Karim"
         and mdf.iloc[1]["product"] == "Keyboards"
         and float(mdf.iloc[1]["quantity"]) == 2
         and float(mdf.iloc[1]["amount"]) == 3000),
        ("multi-record: Nadia / Monitor / amount 1500",
         len(mdf) >= 3 and mdf.iloc[2]["person_name"] == "Nadia"
         and mdf.iloc[2]["product"] == "Monitor"
         and float(mdf.iloc[2]["amount"]) == 1500),
    ]

    # 2. shorthand / natural values
    sdf, _sc, smeta = mi.parse_text_detailed(
        "R. Uddin paid 4.5k for three wireless mice yesterday.",
        reference_date=_date(2026, 3, 15))
    srow = sdf.iloc[0] if len(sdf) else {}
    sm = smeta[0] if smeta else {}
    print("shorthand row:", {k: srow.get(k) for k in
                             ("person_name", "amount", "quantity",
                              "product", "date")})
    v11 += [
        ("shorthand: 4.5k -> amount 4500",
         float(srow.get("amount") or 0) == 4500),
        ("shorthand: 'three' -> quantity 3",
         float(srow.get("quantity") or 0) == 3),
        ("shorthand: product is Wireless Mice",
         srow.get("product") == "Wireless Mice"),
        ("relative date: yesterday vs 2026-03-15 -> 2026-03-14",
         srow.get("date") == "2026-03-14"),
        ("relative date marked inferred, not extracted",
         sm.get("date", {}).get("status") == "inferred"),
        ("4.5k amount marked inferred",
         sm.get("amount", {}).get("status") == "inferred"),
        ("initials NOT expanded: name stays 'R. Uddin'",
         srow.get("person_name") == "R. Uddin"),
    ]

    # 3-6. sample-level: source types, triple confidence, provenance
    _df2, _confs2, metas2 = mi.parse_text_detailed(text)
    all_meta = [m for m in metas2 if m]
    v11 += [
        ("source_type column present with known values",
         "source_type" in _df2.columns
         and set(_df2["source_type"].dropna()) <= set(mi.SOURCE_TYPES)),
        ("invoice entry classified as invoice",
         bool(((_df2["raw_text"].str.contains("Invoice", na=False))
               & (_df2["source_type"] == "invoice")).any())),
        ("triple confidence: every meta field has all three scores",
         all(all(k in fm for k in ("extraction_confidence",
                                   "validation_confidence",
                                   "contextual_confidence"))
             for m in all_meta for fm in m.values())),
        ("triple confidence: every meta field has a reason",
         all(fm.get("reason") for m in all_meta for fm in m.values())),
        ("provenance: non-empty for extracted fields",
         all(fm.get("provenance") for m in all_meta for fm in m.values()
             if fm.get("status") == "extracted")),
    ]

    # 8. investigations for all sample discrepancies
    invs = mi.build_investigations(_df2, issues)
    by_type = {}
    for inv in invs:
        by_type.setdefault(inv["type"], []).append(inv)
    v11 += [
        ("investigations exist for all 12 discrepancies", len(invs) == 12),
        ("amount_mismatch = Confirmed error with recorded/calculated/diff",
         all(i["status"] == "Confirmed error" and i["recorded"] is not None
             and i["calculated"] is not None and i["difference"]
             for i in by_type.get("amount_mismatch", []))),
        ("invalid_date + duplicate = Confirmed error",
         all(i["status"] == "Confirmed error"
             for t in ("invalid_date", "duplicate")
             for i in by_type.get(t, []))),
        ("outlier + future date = Potential anomaly",
         all(i["status"].startswith("Potential anomaly")
             for t in ("outlier_amount", "date_out_of_range")
             for i in by_type.get(t, []))),
        ("every investigation has evidence or detail + 2-3 checks",
         all(i["detail"] and 2 <= len(i["suggested_checks"]) <= 3
             for i in invs)),
    ]

    # 9. rule-based NL filter
    fdf, applied, err = mi.parse_nl_filter(_df2, "above 5000")
    fdf2, applied2, err2 = mi.parse_nl_filter(_df2, "in March involving Rahim")
    _fdf3, _applied3, err3 = mi.parse_nl_filter(_df2, "gibberish words here")
    v11 += [
        ("NL filter 'above 5000' filters correctly",
         err is None and len(fdf) == int((_df2["amount"] > 5000).sum())
         and len(fdf) > 0),
        ("NL filter 'in March involving Rahim' -> 2 rows",
         err2 is None and len(fdf2) == 2),
        ("NL filter unsupported phrasing -> clear error, no filtering",
         err3 is not None),
    ]

    for label, passed in v11:
        print(("PASS " if passed else "FAIL ") + label)
        ok = ok and bool(passed)

    # ---- v1.2 assertions ------------------------------------------------
    print()
    print("=" * 70)
    print("V1.2 ASSERTIONS (DQ dimensions, quality rules, Q&A assistant)")
    print("=" * 70)
    dims = mi.dq_dimensions(_df2, issues=issues)
    rules = dims["rules"]
    failed_by_rule = {r["rule"]: r["failed"] for r in rules}
    v12 = [
        ("dimensions are floats in 0..100",
         all(isinstance(dims[k], float) and 0.0 <= dims[k] <= 100.0
             for k in ("completeness", "consistency", "uniqueness",
                       "validity", "overall"))),
        ("overall == mean of the four dimensions",
         abs(dims["overall"] - round(sum(dims[k] for k in (
             "completeness", "consistency", "uniqueness", "validity")) / 4, 1)) < 0.11),
        ("uniqueness: duplicate groups are entries {1,5,6,7} -> 26/30 = 86.7",
         mi._duplicate_group_entries(_df2) == {1, 5, 6, 7}
         and dims["uniqueness"] == 86.7),
        ("consistency: 4 records carry cross-field failures -> 86.7",
         dims["consistency"] == 86.7),
        ("checks failing == total discrepancies (12)",
         dims["checks_failing"] == summary["total"] == 12),
        ("checks passing + failing == checks total",
         dims["checks_passing"] + dims["checks_failing"] == dims["checks_total"]),
        ("incidents by severity sum to 12 (High 7, Medium 5)",
         sum(dims["incidents_by_severity"].values()) == 12
         and dims["incidents_by_severity"]["High"] == 7
         and dims["incidents_by_severity"]["Medium"] == 5),
        ("per-field table covers all tracked fields with % columns",
         len(dims["per_field"]) == len(mi.FIELD_COLUMNS)
         and all(0 <= p["completeness_pct"] <= 100 for p in dims["per_field"])
         and next(p for p in dims["per_field"]
                  if p["field"] == "phone")["completeness_pct"] == 93.3),
        ("top affected field is amount",
         dims["top_affected_fields"][0]["field"] == "amount"),
        ("rules table has >= 8 rules", len(rules) >= 8),
        ("rule pass rates match discrepancy counts "
         "(duplicates 2, mismatches 2, invalid date 1, missing phone 2)",
         failed_by_rule["No duplicate records (same order ID or same "
                        "person/date/amount/product)"] == summary["duplicate"]
         and failed_by_rule["Quantity x unit price equals the recorded amount"]
         == summary["amount_mismatch"]
         and failed_by_rule["Date is a valid calendar date"]
         == summary["invalid_date"]
         and failed_by_rule["Required field present: phone"] == 2
         and all(r["pass_rate"] is None or 0 <= r["pass_rate"] <= 100
                 for r in rules)
         and all(r["status"] == ("Failing" if r["failed"] else r["status"])
                 for r in rules)),
    ]
    kpis2 = mi.compute_kpis(_df2)
    qa_total = mi.answer_question(_df2, "What is the total amount?",
                                  issues, summary)
    qa_prod = mi.answer_question(_df2, "Which product generated the most "
                                       "sales?", issues, summary)
    qa_take = mi.answer_question(_df2, "Summarize key takeaways",
                                 issues, summary)
    top_prod_name, top_prod_val = next(iter(kpis2["amount_by_product"].items()))
    v12 += [
        ("Q&A total == 266,200 (matches dashboard KPI)",
         qa_total["intent"] == "total"
         and "266,200" in qa_total["answer"]
         and kpis2["total_amount"] == 266200),
        ("Q&A top product matches dashboard amount_by_product",
         qa_prod["intent"] == "top_product"
         and top_prod_name in qa_prod["answer"]
         and f"{top_prod_val:,.0f}" in qa_prod["answer"]),
        ("Q&A takeaways mention the outlier entry and the duplicates",
         qa_take["intent"] == "takeaways"
         and "outlier" in qa_take["answer"].lower()
         and "entry 15" in qa_take["answer"]
         and "duplicate" in qa_take["answer"].lower()),
        ("Q&A suspicious lists the outlier + mismatches with records",
         (lambda qa: qa["intent"] == "suspicious" and qa["records"] is not None
          and len(qa["records"]) >= 3)(
             mi.answer_question(_df2, "Are there suspicious transactions?",
                                issues, summary))),
        ("Q&A quality answer reports the overall score",
         (lambda qa: qa["intent"] == "quality"
          and f"{dims['overall']:.0f}%" in qa["answer"])(
             mi.answer_question(_df2, "What are the biggest data quality "
                                      "problems?", issues, summary))),
        ("Q&A unknown question is answered honestly",
         mi.answer_question(_df2, "What is the meaning of life?",
                            issues, summary)["intent"] == "unknown"),
    ]
    for label, passed in v12:
        print(("PASS " if passed else "FAIL ") + label)
        ok = ok and bool(passed)

    # ---- v1.9 assertions (templates, traceability, IntegrityIQ export,
    #      benchmark-found extractor fixes) ----------------------------
    print()
    print("=" * 70)
    print("V1.9 ASSERTIONS (templates / traceability / handoff / benchmark)")
    print("=" * 70)
    v19 = []
    v19.append(("templates: contacts/supplier_invoices/service_requests exist",
                mi.template_names() == ["contacts", "supplier_invoices",
                                        "service_requests"]))
    for tname in mi.template_names():
        rep = mi.apply_template(_df2, tname)
        v19.append((f"template {tname}: report covers {len(rep['fields'])} "
                    "fields, counts reconcile",
                    rep["records"] == 30
                    and all(f["present"] + len(f["missing_entries"]) == 30
                            for f in rep["fields"])
                    and 0 <= rep["required_complete_records"] <= 30))
    contacts = mi.apply_template(_df2, "contacts")
    v19.append(("contacts template: 28/30 records have name+phone",
                contacts["required_complete_records"] == 28
                and mi.template_required_fields("contacts")
                == ["person_name", "phone"]))
    _iss_t, _sum_t = mi.find_discrepancies(
        _df2, required_fields=mi.template_required_fields("contacts"))
    v19.append(("template required fields drive missing-field checks "
                "(2 missing phones, no missing amounts)",
                sum(1 for i in _iss_t if i["type"] == "missing_field") == 2))
    try:
        mi.apply_template(_df2, "nope")
        v19.append(("unknown template raises ValueError", False))
    except ValueError:
        v19.append(("unknown template raises ValueError", True))

    trace1 = {r["field"]: r for r in mi.field_trace(_df2, metas2, 1)}
    v19.append(("traceability: entry 1 amount span is exact source text",
                trace1["amount"]["source_span_text"] == "paid 4,500tk"
                and trace1["amount"]["status"] == "extracted"
                and trace1["person_name"]["source_span_text"]
                == "Rahim Uddin"))
    v19.append(("traceability: absent fields listed as unknown, not dropped",
                trace1["email"]["status"] == "unknown"
                and len(trace1) == len(mi.FIELD_COLUMNS)))
    tt = mi.traceability_table(_df2, metas2)
    v19.append(("traceability table: extracted + required-unknown rows, "
                "spans present",
                len(tt) > 200
                and set(tt["status"]) <= {"extracted", "inferred", "unknown"}
                and tt.loc[tt["status"] == "extracted",
                           "source_span_text"].str.len().gt(0).all()))
    iq = mi.integrityiq_frame(_df2, metas2)
    v19.append(("IntegrityIQ handoff: 30 rows, renamed headers, totals kept",
                len(iq) == 30
                and list(iq.columns)[:3] == ["record_id", "order_date",
                                             "customer_name"]
                and float(iq["total_amount"].sum()) == 266200
                and "amount:extracted" in iq.iloc[0]["field_statuses"]
                and "raw_text" not in iq.columns))
    v19.append(("IntegrityIQ CSV text round-trips",
                mi.integrityiq_csv(_df2, metas2).splitlines()[0]
                .startswith("record_id,order_date,customer_name")))

    # extractor fixes found by the labelled benchmark
    _r, _c, _m = mi._parse_entry_full(
        "Nadia Islam paid 5,700tk for six Yoga Mat on 27 Jan 2026, "
        "phone 01496 717565")
    v19.append(("benchmark fix: product stops before 'on <date>' "
                "(number-word qty path)", _r["product"] == "Yoga Mat"))
    _r2, _c2, _m2 = mi._parse_entry_full(
        "Tanvir Hasan paid 6k for 5x Kitchen Towel Set on 03/02/2026, "
        "phone 01856 981693")
    v19.append(("benchmark fix: product stops before 'on <date>' (Nx path)",
                _r2["product"] == "Kitchen Towel Set"))
    _r3, _c3, _m3 = mi._parse_entry_full(
        "Ayesha Sultana, 2026-01-15, bought 5 items at Tk 950 each, "
        "item: Saree Blouse, phone 01400 981806")
    v19.append(("benchmark fix: 'at Tk 950 each' is unit_price, not amount",
                float(_r3["unit_price"] or 0) == 950
                and _r3["amount"] is None))
    for label, passed in v19:
        print(("PASS " if passed else "FAIL ") + label)
        ok = ok and bool(passed)
    print()
    print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
