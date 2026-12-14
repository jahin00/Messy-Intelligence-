"""Labelled extraction benchmark for Messy Intelligence (v1.9).

Why this exists: the ChatGPT/Gemini critique round (13 Dec 2026) said
confidence scores mean nothing until they are calibrated against
labelled data. This script generates a DETERMINISTIC, clearly
SYNTHETIC labelled dataset (>= 200 records with ground-truth fields,
planted format variations and planted hard cases), runs the extractor
against it, and reports honestly:

  * per-field precision / recall / F1 and exact-match rate
  * record-level accuracy (every ground-truth field right, no extras)
  * false-inference rate (inferred values that are wrong)
  * unknown-detection rate (absent fields correctly left absent)
  * confidence calibration (stated extraction-confidence bucket vs
    actual accuracy of the claimed values)
  * record-boundary precision/recall on multi-record prose blobs,
    measured separately from field extraction
  * failures by category, with examples

The benchmark is NOT tuned to flatter the extractor: it includes
unknown products, initialled and single names, lowercase names,
shorthand money, number-word quantities, relative dates, missing
fields, an invalid date shape, short/invalid phones, category words
hidden inside product names, and boundary cases the splitter is
expected to miss (semicolon joins, no-verb records, amounts without
a currency marker). Weak numbers here are findings, not bugs in the
benchmark.

Run:  python benchmark_extraction.py            (prints + writes BENCHMARK.md)
      python benchmark_extraction.py --no-write (prints only)
"""

import os
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import messy_intel as mi

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCE_DATE = date(2026, 4, 15)
SEED = 42

EVAL_FIELDS = ["date", "person_name", "phone", "email", "order_id",
               "product", "category", "quantity", "unit_price", "amount",
               "city", "payment_method", "paid_status"]

FIRST = ["Rahim", "Karim", "Fatema", "Nusrat", "Sabbir", "Tanvir",
         "Priya", "Sharmin", "Arif", "Hasan", "Kamal", "Farhana",
         "Omar", "Rina", "Shakil", "Ayesha", "Imran", "Sadia", "Nadia",
         "Fahim", "Rubel", "Marium", "Jamil", "Lima", "Anika", "Mim",
         "Tabassum", "Faruk", "Sumon", "Rashed"]
LAST = ["Uddin", "Islam", "Akter", "Jahan", "Rahman", "Hasan", "Das",
        "Sultana", "Chowdhury", "Mahmud", "Hossain", "Ahmed", "Faruk",
        "Begum", "Khan", "Siddiqua", "Afrin", "Mia", "Tabassum",
        "Karim", "Ali", "Sarkar", "Mondal", "Barua"]
KNOWN = list(mi.KNOWN_PRODUCTS)
UNKNOWN_PRODUCTS = ["Ceramic Dinner Set", "Yoga Block", "Steel Water Jug",
                    "Bamboo Serving Tray", "Electric Kettle Pro",
                    "Canvas Tote Bag", "Portable Fan", "Glass Storage Jar",
                    "Cotton Bath Towel", "Wooden Spice Rack",
                    "Kitchen Knife Set", "Travel Neck Pillow"]
CITIES = ["Dhaka", "Chattogram", "Sylhet", "Khulna", "Rajshahi",
          "Cumilla", "Rangpur", "Gazipur", "Narayanganj", "Bogura",
          "Chittagong", "Comilla", "Barishal", "Mymensingh"]
CATEGORIES = ["Electronics", "Clothing", "Furniture", "Travel",
              "Kitchen", "Sports", "Books", "Toys"]
PAYMENTS = ["bKash", "Nagad", "Rocket", "Card", "Cash",
            "Bank Transfer", "Cash on Delivery"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug",
          "Sep", "Oct", "Nov", "Dec"]


def fmt_money(rng, value):
    style = rng.randrange(6)
    v = f"{value:,.0f}"
    return [f"{v}tk", f"{v} taka", f"BDT {v}", f"Tk {v}",
            f"{v} BDT", f"{value:.0f}tk"][style]


def fmt_phone(rng, phone):
    style = rng.randrange(4)
    if style == 0:
        return phone
    if style == 1:
        return f"{phone[:5]}-{phone[5:]}"
    if style == 2:
        return "+880" + phone[1:]
    return f"{phone[:5]} {phone[5:]}"


def fmt_date(rng, d):
    style = rng.randrange(6)
    if style == 0:
        return d.strftime("%d/%m/%Y")
    if style == 1:
        return d.isoformat()
    if style == 2:
        return d.strftime("%d-%m-%Y")
    if style == 3:
        return d.strftime("%d.%m.%Y")
    if style == 4:
        return f"{d.day} {MONTHS[d.month - 1]} {d.year}"
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def make_record(rng, idx):
    """One labelled record: (text, ground_truth_dict, variant_tag)."""
    gt = {f: None for f in EVAL_FIELDS}
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    if rng.random() < 0.08:                      # three-word name
        name = f"{rng.choice(FIRST)} {rng.choice(FIRST)} {rng.choice(LAST)}"
    gt["person_name"] = name
    d = date(2026, 1, 5) + timedelta(days=rng.randrange(0, 95))
    gt["date"] = d.isoformat()
    product = rng.choice(KNOWN if rng.random() < 0.65 else UNKNOWN_PRODUCTS)
    gt["product"] = product
    qty = rng.choice([1, 1, 2, 2, 3, 4, 5, 6, 10])
    unit = rng.choice([180, 250, 450, 750, 950, 1200, 1500, 2500,
                       3600, 5200])
    amount = qty * unit
    gt["quantity"] = qty
    phone = "01" + rng.choice("3456789") + "".join(
        rng.choice("0123456789") for _ in range(8))
    gt["phone"] = phone
    variant = rng.randrange(14)
    tag = f"format-{variant}"
    email = None
    if rng.random() < 0.25:
        email = (name.lower().replace(" ", ".") + "@"
                 + rng.choice(["gmail.com", "example.com", "yahoo.com"]))
        gt["email"] = email
    oid = None
    if rng.random() < 0.55:
        oid = f"{rng.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}-{rng.randrange(1000, 9999)}"
        gt["order_id"] = oid
    city = rng.choice(CITIES) if rng.random() < 0.6 else None
    gt["city"] = city
    category = rng.choice(CATEGORIES) if rng.random() < 0.3 else None
    gt["category"] = category
    payment = rng.choice(PAYMENTS) if rng.random() < 0.2 else None
    if variant == 13:      # unpaid record: no contradictory "paid via"
        payment = None
    gt["payment_method"] = payment

    extras = []
    if city:
        extras.append(city)
    if category:
        extras.append(f"category {category}")
    if payment:
        extras.append(f"paid via {payment}")
        gt["paid_status"] = "paid"
    if email:
        extras.append(email)
    rng.shuffle(extras)
    tail = (", " + ", ".join(extras)) if extras else ""
    oid_txt = f", order #{oid}" if oid else ""
    phone_txt = fmt_phone(rng, phone)
    date_txt = fmt_date(rng, d)

    if variant == 0:      # classic sample shape, total only
        gt["amount"] = float(amount)
        text = (f"{name}, {date_txt} paid {fmt_money(rng, amount)} for "
                f"{qty}x {product}{oid_txt} phone {phone_txt}{tail}")
        gt["paid_status"] = "paid"
    elif variant == 1:    # pipe separated
        gt["amount"] = float(amount)
        parts = [date_txt, name, f"bought {qty}x {product}",
                 fmt_money(rng, amount), phone_txt]
        if email:
            parts.append(email)
        if city:
            parts.append(city)
            extras = [e for e in extras if e != city]
            tail = (", " + ", ".join(extras)) if extras else ""
        text = " | ".join(parts) + oid_txt + tail
    elif variant == 2:    # labelled, unit price + total
        gt["unit_price"] = float(unit)
        gt["amount"] = float(amount)
        text = (f"Customer: {name}, date: {date_txt}, item: {product}, "
                f"qty: {qty}, unit price {fmt_money(rng, unit)}, "
                f"total {fmt_money(rng, amount)}, phone {phone_txt}"
                f"{oid_txt}{tail}")
    elif variant == 3:    # @ unit = total
        gt["unit_price"] = float(unit)
        gt["amount"] = float(amount)
        head = f"Order #{oid} - " if oid else ""
        text = (f"{head}{name} - {date_txt} - {qty}x {product} @ "
                f"{fmt_money(rng, unit)} = {fmt_money(rng, amount)} - "
                f"{phone_txt}{tail}")
    elif variant == 4:    # shorthand k amount (inferred)
        gt["amount"] = float(amount)
        gt["paid_status"] = "paid"
        k = round(amount / 1000.0, 1)
        gt["amount"] = k * 1000.0   # the text is the truth: 0.5k = 500
        k_txt = f"{k:.1f}k" if k != int(k) else f"{int(k)}k"
        text = (f"{name} paid {k_txt} for {qty}x {product} on {date_txt}, "
                f"phone {phone_txt}{oid_txt}{tail}")
        tag = "shorthand-k"
    elif variant == 5:    # number-word quantity (inferred)
        gt["amount"] = float(amount)
        gt["paid_status"] = "paid"
        word = [w for w, n in mi.NUMBER_WORDS.items() if n == qty]
        qty_txt = word[0] if word and qty <= 10 else str(qty)
        text = (f"{name} paid {fmt_money(rng, amount)} for {qty_txt} "
                f"{product} on {date_txt}, phone {phone_txt}"
                f"{oid_txt}{tail}")
        tag = "number-word-qty"
    elif variant == 6:    # relative date (inferred)
        gt["amount"] = float(amount)
        gt["paid_status"] = "paid"
        word, delta = rng.choice([("yesterday", -1), ("today", 0)])
        gt["date"] = (REFERENCE_DATE + timedelta(days=delta)).isoformat()
        text = (f"{name} paid {fmt_money(rng, amount)} for {qty}x "
                f"{product} {word}, phone {phone_txt}{oid_txt}{tail}")
        tag = "relative-date"
    elif variant == 7:    # initialled name, kept as written
        gt["amount"] = float(amount)
        gt["paid_status"] = "paid"
        gt["person_name"] = f"{name.split()[0][0]}. {name.split()[-1]}"
        text = (f"{gt['person_name']} paid {fmt_money(rng, amount)} for "
                f"{qty}x {product} on {date_txt}, phone {phone_txt}"
                f"{oid_txt}{tail}")
        tag = "initialled-name"
    elif variant == 8:    # single-word name before verb
        gt["amount"] = float(amount)
        gt["person_name"] = name.split()[0]
        text = (f"{gt['person_name']} ordered {qty}x {product} for "
                f"{fmt_money(rng, amount)} on {date_txt}, "
                f"phone {phone_txt}{oid_txt}{tail}")
        tag = "single-name"
    elif variant == 9:    # missing phone + missing amount (unknowns)
        gt["phone"] = None
        gt["amount"] = None
        text = (f"{name}, {date_txt}, {qty}x {product}{oid_txt}{tail}")
        tag = "missing-phone-amount"
    elif variant == 10:   # each-price, no separate total
        gt["unit_price"] = float(unit)
        gt["amount"] = None
        text = (f"{name}, {date_txt}, bought {qty} items at "
                f"{fmt_money(rng, unit)} each, item: {product}, "
                f"phone {phone_txt}{oid_txt}{tail}")
        tag = "unit-price-only"
    elif variant == 11:   # lowercase name (hard case)
        gt["amount"] = float(amount)
        gt["paid_status"] = "paid"
        text = (f"{name.lower()}, {date_txt} paid "
                f"{fmt_money(rng, amount)} for {qty}x {product}, "
                f"phone {phone_txt}{oid_txt}{tail}")
        tag = "lowercase-name"
    elif variant == 12:   # invalid date shape + short phone (hard case)
        gt["amount"] = float(amount)
        gt["paid_status"] = "paid"
        gt["date"] = None          # 32/13 is not a date: must stay unknown
        gt["phone"] = None         # 01712-345 is not a BD mobile
        text = (f"{name}, 32/13/2026 paid {fmt_money(rng, amount)} for "
                f"{qty}x {product}, phone 01712-345{oid_txt}{tail}")
        tag = "invalid-date-short-phone"
    else:                 # unpaid + pcs quantity
        gt["amount"] = float(amount)
        gt["paid_status"] = "unpaid"
        text = (f"{name} | {date_txt} | {product} | {qty} pcs | "
                f"{fmt_money(rng, amount)} | {phone_txt} | unpaid"
                f"{oid_txt}{tail}")
        tag = "unpaid-pcs"
    if payment and "paid via" in text:
        gt["paid_status"] = "paid"
    return text, gt, tag


def generate_records(n=252, seed=SEED):
    rng = random.Random(seed)
    return [make_record(rng, i) for i in range(n)]


# --------------------------------------------------------------------------
# comparison / normalisation
# --------------------------------------------------------------------------

ALIASES = {"chittagong": "chattogram", "comilla": "cumilla",
           "barisal": "barishal"}


def normalise(field, value):
    if value is None:
        return None
    if field in ("quantity", "unit_price", "amount"):
        try:
            return float(value)
        except (TypeError, ValueError):
            return ("unparseable", str(value))
    s = re.sub(r"\s+", " ", str(value)).strip().lower()
    if field == "phone":
        s = re.sub(r"[\s\-]", "", s)
        if s.startswith("+880"):
            s = "0" + s[4:]
        elif s.startswith("880"):
            s = "0" + s[3:]
    if field in ("city", "category"):
        s = ALIASES.get(s, s)
    return s


def values_equal(field, got, want):
    g, w = normalise(field, got), normalise(field, want)
    if isinstance(g, float) and isinstance(w, float):
        return abs(g - w) <= 0.01
    return g == w


def run_field_benchmark(records):
    per_field = {f: Counter() for f in EVAL_FIELDS}   # tp fp fn wrong
    calibration = defaultdict(lambda: [0, 0])          # bucket -> [n, correct]
    inferred_total = inferred_wrong = 0
    absent_total = absent_correct = 0
    record_exact = 0
    failures = []          # (category, field, tag, want, got, text)
    conf_sum = conf_n = claimed_correct = claimed_total = 0
    conf_pairs = []

    for text, gt, tag in records:
        row, conf, meta = mi._parse_entry_full(
            text, entry_no=1, reference_date=REFERENCE_DATE)
        record_ok = True
        for f in EVAL_FIELDS:
            want, got = gt[f], row.get(f)
            fm = meta.get(f) or {}
            if want is None:
                absent_total += 1
                if got is None:
                    absent_correct += 1
                else:
                    per_field[f]["fp"] += 1
                    record_ok = False
                    failures.append(("false_positive", f, tag, None, got, text))
            elif got is None:
                per_field[f]["fn"] += 1
                record_ok = False
                failures.append(("missing", f, tag, want, None, text))
            elif values_equal(f, got, want):
                per_field[f]["tp"] += 1
            else:
                per_field[f]["wrong"] += 1
                record_ok = False
                failures.append(("wrong_value", f, tag, want, got, text))
            if got is not None:
                claimed_total += 1
                correct = want is not None and values_equal(f, got, want)
                claimed_correct += int(correct)
                c = fm.get("confidence", fm.get("extraction_confidence"))
                if c is not None:
                    conf_sum += c
                    conf_n += 1
                    conf_pairs.append((c, int(correct)))
                    bucket = min(int(c * 10), 9)
                    calibration[bucket][0] += 1
                    calibration[bucket][1] += int(correct)
                if fm.get("status") == "inferred":
                    inferred_total += 1
                    inferred_wrong += int(not correct)
        record_exact += int(record_ok)

    rows = []
    for f in EVAL_FIELDS:
        c = per_field[f]
        tp, fp, fn, wrong = c["tp"], c["fp"], c["fn"], c["wrong"]
        precision = tp / (tp + fp + wrong) if (tp + fp + wrong) else 1.0
        recall = tp / (tp + fn + wrong) if (tp + fn + wrong) else 1.0
        f1 = (2 * precision * recall / (precision + recall)
              if (precision + recall) else 0.0)
        exact = tp / (tp + fn + wrong) if (tp + fn + wrong) else 1.0
        rows.append({"field": f, "tp": tp, "fp": fp, "fn": fn,
                     "wrong": wrong, "precision": precision,
                     "recall": recall, "f1": f1, "exact_match": exact})
    summary = {
        "records": len(records),
        "record_exact": record_exact,
        "record_accuracy": record_exact / len(records),
        "inferred_total": inferred_total,
        "inferred_wrong": inferred_wrong,
        "false_inference_rate": (inferred_wrong / inferred_total
                                 if inferred_total else 0.0),
        "absent_total": absent_total,
        "absent_correct": absent_correct,
        "unknown_detection_rate": absent_correct / absent_total,
        "claimed_total": claimed_total,
        "precision_on_asserted": claimed_correct / claimed_total,
        "claimed_correct": claimed_correct,
        "mean_stated_confidence": conf_sum / conf_n if conf_n else 0.0,
    }
    summary["conf_pairs"] = conf_pairs
    return rows, summary, dict(calibration), failures


# --------------------------------------------------------------------------
# record-boundary benchmark
# --------------------------------------------------------------------------

def make_blobs(n_blobs=60):
    """Prose blobs with known record boundaries. Each blob is a list of
    true record texts; joined with '. ' (or harder separators)."""
    rng = random.Random(SEED + 1)
    blobs = []
    for b in range(n_blobs):
        k = 1 + (b % 4)                       # 1..4 records
        recs = []
        for _ in range(k):
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            product = rng.choice(KNOWN + UNKNOWN_PRODUCTS)
            qty = rng.choice([1, 2, 3, 4])
            amount = qty * rng.choice([250, 500, 750, 1200])
            phone = "01" + rng.choice("3456789") + "".join(
                rng.choice("0123456789") for _ in range(8))
            rec = (f"{name} {rng.choice(['paid', 'ordered', 'bought'])} "
                   f"{qty}x {product} for {amount:,}tk")
            if rng.random() < 0.4:            # continuation sentence
                rec += f". Phone {phone}"
            if rng.random() < 0.3:
                rec += f". Order #{rng.choice('ABCDEFGH')}-"
                rec += str(rng.randrange(1000, 9999))
            recs.append(rec)
        style = b % 6
        if style == 0:
            blob, sep = ". ".join(recs) + ".", ". "
            kind = "prose sentences"
        elif style == 1:
            blob, sep = "; ".join(recs), "; "
            kind = "semicolon-joined (hard)"
        elif style == 2 and k > 1:
            # second record loses its verb + currency marker (hard)
            hard = re.sub(r"\b(paid|ordered|bought)\b", "took", recs[1])
            hard = hard.replace("tk", "")
            recs[1] = hard
            blob, sep = ". ".join(recs) + ".", ". "
            kind = "no-verb/no-currency record (hard)"
        elif style == 3:
            blob, sep = "\n".join(recs), "\n"
            kind = "one record per line"
        elif style == 4 and k > 1:
            # lowercase start of the second record (hard)
            recs[1] = recs[1][0].lower() + recs[1][1:]
            blob, sep = ". ".join(recs) + ".", ". "
            kind = "lowercase record start (hard)"
        else:
            blob, sep = ". ".join(recs) + ".", ". "
            kind = "prose sentences"
        blobs.append({"blob": blob, "records": recs, "sep": sep,
                      "kind": kind})
    return blobs


def run_boundary_benchmark(blobs):
    """Boundary precision/recall: a true boundary is the cut between
    consecutive true records; a predicted boundary is a cut the
    splitter made. Cuts are matched by character position (predicted
    segment starts located sequentially in the blob)."""
    tp = fp = fn = 0
    by_kind = defaultdict(Counter)
    examples = []
    for item in blobs:
        blob, recs, sep = item["blob"], item["records"], item["sep"]
        true_cuts, pos = [], 0
        for rec in recs[:-1]:
            pos += len(rec)
            true_cuts.append(pos)             # cut right after rec text
            pos += len(sep)
        predicted = mi.split_into_records(blob)
        pred_cuts, search_from = [], 0
        for seg in predicted[:-1]:
            idx = blob.find(seg.strip()[:30], search_from)
            if idx < 0:
                continue
            end = idx + len(seg.strip())
            pred_cuts.append(end)
            search_from = end
        matched_true = set()
        for pc in pred_cuts:
            hit = next((i for i, tc in enumerate(true_cuts)
                        if i not in matched_true
                        and abs(pc - tc) <= len(sep) + 1), None)
            if hit is None:
                fp += 1
                by_kind[item["kind"]]["fp"] += 1
            else:
                matched_true.add(hit)
                tp += 1
                by_kind[item["kind"]]["tp"] += 1
        missed = len(true_cuts) - len(matched_true)
        fn += missed
        by_kind[item["kind"]]["fn"] += missed
        by_kind[item["kind"]]["blobs"] += 1
        by_kind[item["kind"]]["true_records"] += len(recs)
        by_kind[item["kind"]]["pred_records"] += len(predicted)
        if missed and len(examples) < 5:
            examples.append((item["kind"], len(recs), len(predicted), blob))
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall / (precision + recall)
          if (precision + recall) else 0.0)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision,
            "recall": recall, "f1": f1, "by_kind": dict(by_kind),
            "examples": examples, "blobs": len(blobs)}



# --------------------------------------------------------------------------
# Benchmark v2 (Phase 1, 14 Dec 2026): multi-seed, Wilson intervals,
# ECE/Brier/selective prediction, negatives, adversarial, held-out
# template families. All synthetic; adversarial cases are hand-written
# by the developer (labelled as such — NOT blind held-out data).
# --------------------------------------------------------------------------

import math as _math
import statistics as _stats


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * _math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def calibration_metrics(conf_pairs, bins=10):
    """ECE, Brier, reliability table, selective-prediction table."""
    if not conf_pairs:
        return {"ece": None, "brier": None, "reliability": [],
                "selective": []}
    brier = sum((c - y) ** 2 for c, y in conf_pairs) / len(conf_pairs)
    reliability, ece = [], 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        pts = [(c, y) for c, y in conf_pairs
               if lo <= c < hi or (b == bins - 1 and c == 1.0)]
        if pts:
            mean_conf = sum(c for c, _ in pts) / len(pts)
            acc = sum(y for _, y in pts) / len(pts)
            ece += len(pts) / len(conf_pairs) * abs(acc - mean_conf)
            reliability.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(pts),
                                "mean_confidence": round(mean_conf, 3),
                                "accuracy": round(acc, 3)})
    selective = []
    for thr in (0.0, 0.6, 0.75, 0.85, 0.9, 0.95):
        pts = [(c, y) for c, y in conf_pairs if c >= thr]
        selective.append({
            "threshold": thr,
            "coverage": round(len(pts) / len(conf_pairs), 3),
            "precision_on_asserted": round(
                sum(y for _, y in pts) / len(pts), 4) if pts else None,
            "n": len(pts)})
    return {"ece": round(ece, 4), "brier": round(brier, 4),
            "reliability": reliability, "selective": selective}


def make_heldout_records(n=120, seed=777):
    """NEW template families never used in the main generator
    (held-out shapes): WhatsApp-style, invoice lines, dash-ledger,
    'Tk. X/-' notation. Same fields, different surface forms."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        gt = {f: None for f in EVAL_FIELDS}
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        product = rng.choice(KNOWN + UNKNOWN_PRODUCTS)
        qty = rng.choice([1, 2, 3, 4, 5])
        unit = rng.choice([250, 450, 750, 1200, 2500])
        amount = float(qty * unit)
        d = date(2026, 2, 1) + timedelta(days=rng.randrange(0, 60))
        phone = "01" + rng.choice("3456789") + "".join(
            rng.choice("0123456789") for _ in range(8))
        gt.update(person_name=name, product=product, quantity=qty,
                  amount=amount, date=d.isoformat(), phone=phone,
                  paid_status="paid")
        style = i % 4
        if style == 0:      # WhatsApp-ish
            text = (f"[{d.strftime('%d/%m/%Y')}, 9:41 pm] {name}: "
                    f"sent {amount:,.0f} taka, {qty} ta {product}, "
                    f"my number {phone}")
            tag = "heldout-whatsapp"
        elif style == 1:    # invoice lines
            text = (f"INVOICE\nBill to: {name}\nDate: {d.isoformat()}\n"
                    f"{product} x{qty} .... Tk {amount:,.0f}\n"
                    f"Phone: {phone}\nStatus: paid")
            tag = "heldout-invoice-lines"
        elif style == 2:    # dash ledger
            text = (f"{d.strftime('%d-%m-%Y')} -- {name} -- {product} "
                    f"({qty}) -- {amount:,.0f}/- -- {phone} -- paid")
            tag = "heldout-dash-ledger"
        else:               # Tk. X/- notation
            text = (f"{name} niyeche {qty}ta {product}, dam "
                    f"Tk. {amount:,.0f}/- , tarikh {d.strftime('%d.%m.%Y')}, "
                    f"mobile {phone}, paid")
            tag = "heldout-tk-slash"
        out.append((text, gt, tag))
    return out


_NEG_TEMPLATES = [
    "Meeting moved to {h} pm tomorrow, please bring the file",
    "The shop opens at {h} in the morning and closes late",
    "Room {n} is booked for the training session",
    "Page {n} of the report explains the policy in detail",
    "Bus route {n} goes through the university area",
    "Chapter {n} covers the history of the company",
    "Seat {n} is near the window on the second floor",
    "Version {n} of the document was shared last week",
    "The building has {n} floors and two lifts",
    "Class {n} students attended the workshop today",
    "Temperature reached {n} degrees in the afternoon",
    "The queue had {n} people waiting outside the office",
    "File number {n} is stored in the archive cabinet",
    "The road is {n} kilometres long from here to the bridge",
    "Group {n} will present first in the seminar",
    "Window {n} faces the garden side of the office",
]


def make_negatives(n=160, seed=99):
    """Negative snippets: no transaction fields at all. Any claimed
    eval field is a false positive. >=150 required by Phase 1."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        t = rng.choice(_NEG_TEMPLATES).format(
            h=rng.randrange(1, 12), n=rng.randrange(2, 900))
        out.append((t, {f: None for f in EVAL_FIELDS}, "negative"))
    return out


# Hand-written adversarial cases (synthetic, developer-authored,
# NOT blind). Ground truth only where defensible; ambiguous fields
# left None = must not be claimed.
def _adv(text, **gt):
    base = {f: None for f in EVAL_FIELDS}
    base.update(gt)
    return (text, base, "adversarial-handwritten")


ADVERSARIAL = [
    _adv("Rahim Uddin paid 500tk advance, total bill 2,000tk for 2x Backpack, phone 01712345678",
         person_name="Rahim Uddin", amount=2000.0, quantity=2,
         product="Backpack", phone="01712345678", paid_status="paid"),
    _adv("Fatema Jahan has 5k followers and paid 750tk for 1x Yoga Mat, phone 01812345678",
         person_name="Fatema Jahan", amount=750.0, quantity=1,
         product="Yoga Mat", phone="01812345678", paid_status="paid"),
    _adv("Karim Islam, Dhaka, paid 1,200tk for 3x Kitchen Towel Set, category Kitchen, phone 01912345678",
         person_name="Karim Islam", city="Dhaka", amount=1200.0, quantity=3,
         product="Kitchen Towel Set", category="Kitchen",
         phone="01912345678", paid_status="paid"),
    _adv("Sadia Afrin ordered 2x Travel Neck Pillow for 900tk, category Travel, Sylhet, phone 01612345678",
         person_name="Sadia Afrin", quantity=2, product="Travel Neck Pillow",
         amount=900.0, category="Travel", city="Sylhet",
         phone="01612345678"),
    _adv("Tanvir Hasan paid 300tk, unpaid balance 700tk, 1x USB Cable, phone 01512345678",
         person_name="Tanvir Hasan", quantity=1, product="USB Cable",
         phone="01512345678"),
    _adv("Nusrat Jahan, 05/06/2026, paid 2,500tk for 1x Winter Jacket, phone 01798765432",
         person_name="Nusrat Jahan", date="2026-06-05", amount=2500.0,
         quantity=1, product="Winter Jacket", phone="01798765432",
         paid_status="paid"),
    _adv("Arif Chowdhury paid 450tk for three LED Bulb on 12/01/2026, phone 01898765432",
         person_name="Arif Chowdhury", amount=450.0, quantity=3,
         product="LED Bulb", date="2026-01-12", phone="01898765432",
         paid_status="paid"),
    _adv("Priya Das paid 1.5k for 2x Ceramic Mug Set, phone 01998765432",
         person_name="Priya Das", amount=1500.0, quantity=2,
         product="Ceramic Mug Set", phone="01998765432",
         paid_status="paid"),
    _adv("Hasan Mahmud, order #X-1234, paid 800tk for 4x Notebook Pack, phone 01698765432, email hasan@example.com",
         person_name="Hasan Mahmud", order_id="X-1234", amount=800.0,
         quantity=4, product="Notebook Pack", phone="01698765432",
         email="hasan@example.com", paid_status="paid"),
    _adv("Rina Mia paid 600tk for 2x Handmade Soap Set yesterday, phone 01598765432",
         person_name="Rina Mia", amount=600.0, quantity=2,
         product="Handmade Soap Set", phone="01598765432",
         paid_status="paid", date="2026-04-14"),
    _adv("Sumon Sarkar bought 10 pcs LED Bulb at 180tk each, total 1,800tk, phone 01711112222",
         person_name="Sumon Sarkar", quantity=10, product="LED Bulb",
         unit_price=180.0, amount=1800.0, phone="01711112222"),
    _adv("Ayesha Rahman paid 3,600 BDT for 1x Gaming Laptop stand, phone 01811112222",
         person_name="Ayesha Rahman", amount=3600.0, quantity=1,
         product="Gaming Laptop Stand",
         phone="01811112222", paid_status="paid"),
    _adv("Imran Khan, Cumilla, paid 950tk for 2x Water Bottle, paid via bKash, phone 01911112222",
         person_name="Imran Khan", city="Cumilla", amount=950.0, quantity=2,
         product="Water Bottle", payment_method="bKash",
         phone="01911112222", paid_status="paid"),
    _adv("Farhana Ahmed paid 1,000tk for 2x Cotton Saree, discount 10%, phone 01611112222",
         person_name="Farhana Ahmed", amount=1000.0, quantity=2,
         product="Cotton Saree", phone="01611112222", paid_status="paid"),
    _adv("Omar Faruk ordered 5x Power Bank @ 750tk = 3,750tk, phone 01511112222, 20/02/2026",
         person_name="Omar Faruk", quantity=5, product="Power Bank",
         unit_price=750.0, amount=3750.0, phone="01511112222",
         date="2026-02-20"),
    _adv("Sharmin Akter | 15/03/2026 | Canvas Tote Bag | 3 pcs | 1,350tk | 01722223333 | unpaid",
         person_name="Sharmin Akter", date="2026-03-15",
         product="Canvas Tote Bag", quantity=3, amount=1350.0,
         phone="01722223333", paid_status="unpaid"),
    _adv("Kamal Hossain paid 250tk for 1x Phone Case, delivery charge 60tk extra, phone 01822223333",
         person_name="Kamal Hossain", quantity=1, product="Phone Case",
         amount=250.0,
         phone="01822223333", paid_status="paid"),
    _adv("Lima Rahman paid 2,200tk for 2x Running Shoes size 42, phone 01922223333",
         person_name="Lima Rahman", amount=2200.0, quantity=2,
         product="Running Shoes", phone="01922223333",
         paid_status="paid"),
    _adv("Rubel Ali, Rajshahi, ordered 6x Glass Storage Jar for 2,700tk, phone +8801722223333",
         person_name="Rubel Ali", city="Rajshahi", quantity=6,
         product="Glass Storage Jar", amount=2700.0,
         phone="01722223333"),
    _adv("Marium Begum paid 500 taka for 2x Cotton Bath Towel, phone 01622223333, 01/04/2026",
         person_name="Marium Begum", amount=500.0, quantity=2,
         product="Cotton Bath Towel", phone="01622223333",
         date="2026-04-01", paid_status="paid"),
    _adv("Jamil Mondal paid 4,500tk for 1x Office Chair, category Furniture, Khulna, phone 01522223333",
         person_name="Jamil Mondal", amount=4500.0, quantity=1,
         product="Office Chair", category="Furniture", city="Khulna",
         phone="01522223333", paid_status="paid"),
    _adv("Anika Ahmed bought two Sunglasses for 1,600tk, phone 01733334444",
         person_name="Anika Ahmed", quantity=2, product="Sunglasses",
         amount=1600.0, phone="01733334444"),
    _adv("Fahim Rahman paid 900tk for 3x USB Cable, order #B-7788, phone 01833334444, Rangpur",
         person_name="Fahim Rahman", amount=900.0, quantity=3,
         product="USB Cable", order_id="B-7788", phone="01833334444",
         city="Rangpur", paid_status="paid"),
    _adv("Sadia Khan paid 1,250tk for 5x Notebook Pack @ 250tk each, phone 01933334444",
         person_name="Sadia Khan", amount=1250.0, quantity=5,
         product="Notebook Pack", unit_price=250.0,
         phone="01933334444", paid_status="paid"),
    _adv("Nadia Islam, 2026-03-09, paid 700tk for 2x Desk Lamp, phone 01633334444, Gazipur",
         person_name="Nadia Islam", date="2026-03-09", amount=700.0,
         quantity=2, product="Desk Lamp", phone="01633334444",
         city="Gazipur", paid_status="paid"),
    _adv("Rashed Karim paid 2,000tk for 4x Mechanical Keyboard, category Electronics, phone 01533334444",
         person_name="Rashed Karim", amount=2000.0, quantity=4,
         product="Mechanical Keyboard", category="Electronics",
         phone="01533334444", paid_status="paid"),
    _adv("Tabassum Jahan ordered 1x Mixer Grinder for 5,200tk, cash on delivery, phone 01744445555",
         person_name="Tabassum Jahan", quantity=1,
         product="Mixer Grinder", amount=5200.0,
         payment_method="Cash on Delivery", phone="01744445555"),
    _adv("Faruk Siddiqua paid 360tk for 2x Kitchen Towel Set, phone 01844445555, Chittagong",
         person_name="Faruk Siddiqua", amount=360.0, quantity=2,
         product="Kitchen Towel Set", phone="01844445555",
         city="Chittagong", paid_status="paid"),
    _adv("Mim Mondal paid 1,100tk for 2x Bamboo Serving Tray, phone 01944445555, Barishal",
         person_name="Mim Mondal", amount=1100.0, quantity=2,
         product="Bamboo Serving Tray", phone="01944445555",
         city="Barishal", paid_status="paid"),
    _adv("Shakil Ahmed paid 650tk for 1x Hair Dryer, paid via Nagad, phone 01644445555, Mymensingh",
         person_name="Shakil Ahmed", amount=650.0, quantity=1,
         product="Hair Dryer", payment_method="Nagad",
         phone="01644445555", city="Mymensingh", paid_status="paid"),
    _adv("Customer: R. Uddin, item: Leather Wallet, qty: 2, total 1,900tk, phone 01544445555",
         person_name="R. Uddin", product="Leather Wallet", quantity=2,
         amount=1900.0, phone="01544445555"),
    _adv("Sabbir Hasan paid 480tk for 6x LED Bulb, phone 01755556666, Bogura, 10.02.2026",
         person_name="Sabbir Hasan", amount=480.0, quantity=6,
         product="LED Bulb", phone="01755556666", city="Bogura",
         date="2026-02-10", paid_status="paid"),
]

# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------

def build_report():
    seeds = [42, 43, 44, 45, 46]
    per_seed = []
    pooled_rows = None
    all_pairs, all_failures = [], []
    for seed in seeds:
        records = generate_records(seed=seed)
        rows, summary, _cal, failures = run_field_benchmark(records)
        per_seed.append(summary)
        all_pairs += summary["conf_pairs"]
        all_failures += failures
        if pooled_rows is None:
            pooled_rows = {r["field"]: Counter() for r in rows}
        for r in rows:
            for k in ("tp", "fp", "fn", "wrong"):
                pooled_rows[r["field"]][k] += r[k]
    records = generate_records()          # seed 42, boundary/e2e checks
    rows42, summary, _cal, failures42 = run_field_benchmark(records)
    boundary = run_boundary_benchmark(make_blobs())
    joined = "\n".join(t for t, _gt, _tag in records)
    df, _confs = mi.parse_text(joined, reference_date=REFERENCE_DATE)

    def mean_std(key):
        vals = [s[key] for s in per_seed]
        return _stats.mean(vals), (_stats.stdev(vals) if len(vals) > 1
                                   else 0.0)

    # pooled per-field + macro/micro
    rows = []
    for f in EVAL_FIELDS:
        c = pooled_rows[f]
        tp, fp, fn, wrong = c["tp"], c["fp"], c["fn"], c["wrong"]
        p = tp / (tp + fp + wrong) if (tp + fp + wrong) else 1.0
        r = tp / (tp + fn + wrong) if (tp + fn + wrong) else 1.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        rows.append({"field": f, "tp": tp, "fp": fp, "fn": fn,
                     "wrong": wrong, "precision": p, "recall": r,
                     "f1": f1,
                     "p_wilson": wilson(tp, tp + fp + wrong),
                     "r_wilson": wilson(tp, tp + fn + wrong)})
    macro = {k: _stats.mean(r[k] for r in rows)
             for k in ("precision", "recall", "f1")}
    TP = sum(r["tp"] for r in rows); FP = sum(r["fp"] for r in rows)
    FN = sum(r["fn"] for r in rows); WR = sum(r["wrong"] for r in rows)
    micro_p = TP / (TP + FP + WR); micro_r = TP / (TP + FN + WR)
    micro = {"precision": micro_p, "recall": micro_r,
             "f1": 2 * micro_p * micro_r / (micro_p + micro_r)}
    calib = calibration_metrics(all_pairs)
    inf_total = sum(s["inferred_total"] for s in per_seed)
    inf_wrong = sum(s["inferred_wrong"] for s in per_seed)
    inf_upper = wilson(inf_wrong, inf_total)[1] if inf_total else 1.0

    held_rows, held_summary, _c, held_failures = run_field_benchmark(
        make_heldout_records())
    neg_rows, neg_summary, _c, neg_failures = run_field_benchmark(
        make_negatives())
    adv_rows, adv_summary, _c, adv_failures = run_field_benchmark(
        ADVERSARIAL)

    ra_m, ra_s = mean_std("record_accuracy")
    pa_m, pa_s = mean_std("precision_on_asserted")
    lines = []
    lines.append("# Messy Intelligence — extraction benchmark (v2)")
    lines.append("")
    lines.append("Deterministic SYNTHETIC labelled data. Main set: "
                 "252 records x 5 seeds (42-46) with ground-truth "
                 "fields, planted format variations and hard cases. "
                 "Plus held-out template families (120 records, shapes "
                 "never used in the main generator), 160 negative "
                 "snippets (no transaction fields), and 32 hand-written "
                 "adversarial cases (developer-authored synthetic, "
                 "NOT blind held-out data). Generated and scored by "
                 "`benchmark_extraction.py`; re-run to reproduce. "
                 "Synthetic data measures the extractor against its "
                 "own format family — not accuracy on arbitrary "
                 "real-world text.")
    lines.append("")
    lines.append("## Headline (main set, 5 seeds, mean ± std)")
    lines.append("")
    lines.append(f"- Record-level exact accuracy: {ra_m:.1%} ± "
                 f"{ra_s:.1%} (seed 42: {summary['record_exact']}/"
                 f"{summary['records']}; {len(df)} recovered "
                 "end-to-end as lines)")
    lines.append(f"- Precision on asserted values: {pa_m:.2%} ± "
                 f"{pa_s:.2%} (correct / claimed; seed 42: "
                 f"{summary['claimed_correct']}/"
                 f"{summary['claimed_total']} claimed)")
    lines.append(f"- Mean heuristic confidence (seed 42): "
                 f"{summary['mean_stated_confidence']:.2f} — heuristic, "
                 "uncalibrated; see ECE/Brier below")
    lines.append(f"- False inference: {inf_wrong}/{inf_total} inferred "
                 f"values wrong across 5 seeds; Wilson 95% upper bound "
                 f"{inf_upper:.1%}")
    lines.append(f"- Unknown detection (seed 42): "
                 f"{summary['absent_correct']}/{summary['absent_total']} "
                 f"absent fields left absent "
                 f"({summary['unknown_detection_rate']:.1%})")
    lines.append(f"- Record boundaries: precision "
                 f"{boundary['precision']:.3f}, recall "
                 f"{boundary['recall']:.3f}, F1 {boundary['f1']:.3f} "
                 f"({boundary['tp']} correct, {boundary['fp']} spurious, "
                 f"{boundary['fn']} missed, {boundary['blobs']} blobs)")
    lines.append("")
    lines.append("## Per-field precision / recall / F1 (pooled 5 seeds)")
    lines.append("")
    lines.append("| Field | TP | FP | FN | Wrong | Precision [Wilson 95%] "
                 "| Recall [Wilson 95%] | F1 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        lines.append(
            f"| {r['field']} | {r['tp']} | {r['fp']} | {r['fn']} | "
            f"{r['wrong']} | {r['precision']:.3f} "
            f"[{r['p_wilson'][0]:.3f}-{r['p_wilson'][1]:.3f}] | "
            f"{r['recall']:.3f} [{r['r_wilson'][0]:.3f}-"
            f"{r['r_wilson'][1]:.3f}] | {r['f1']:.3f} |")
    lines.append("")
    lines.append(f"Macro (mean of fields): P {macro['precision']:.3f} "
                 f"R {macro['recall']:.3f} F1 {macro['f1']:.3f}. "
                 f"Micro (pooled counts): P {micro['precision']:.3f} "
                 f"R {micro['recall']:.3f} F1 {micro['f1']:.3f}.")
    lines.append("")
    lines.append("## Confidence calibration (heuristic score, pooled)")
    lines.append("")
    lines.append(f"ECE {calib['ece']}, Brier {calib['brier']} over "
                 f"{len(all_pairs)} asserted values. The score is a "
                 "feature-derived heuristic (match prior, validation, "
                 "contextual agreement, provenance class, ambiguity), "
                 "not a calibrated probability.")
    lines.append("")
    lines.append("| Bin | n | Mean confidence | Accuracy |")
    lines.append("|---|---|---|---|")
    for r in calib["reliability"]:
        lines.append(f"| {r['bin']} | {r['n']} | "
                     f"{r['mean_confidence']:.3f} | {r['accuracy']:.3f} |")
    lines.append("")
    lines.append("Selective prediction (assert only at/above threshold):")
    lines.append("")
    lines.append("| Threshold | Coverage | Precision on asserted | n |")
    lines.append("|---|---|---|---|")
    for r in calib["selective"]:
        lines.append(f"| {r['threshold']:.2f} | {r['coverage']:.1%} | "
                     f"{r['precision_on_asserted']} | {r['n']} |")
    lines.append("")
    lines.append("## Held-out template families (120 records)")
    lines.append("")
    lines.append(f"Record exact {held_summary['record_exact']}/"
                 f"{held_summary['records']} "
                 f"({held_summary['record_accuracy']:.1%}); precision "
                 f"on asserted {held_summary['precision_on_asserted']:.2%} "
                 f"({held_summary['claimed_correct']}/"
                 f"{held_summary['claimed_total']}). Shapes: "
                 "WhatsApp-style, invoice lines, dash-ledger, "
                 "'Tk. X/-' notation — none in the main generator, so "
                 "this is the honest generalisation probe.")
    held_cat = Counter((c, f) for c, f, _t, _w, _g, _x in held_failures)
    for (cat, f), n in held_cat.most_common(10):
        lines.append(f"- {cat} · {f}: {n}")
    lines.append("")
    lines.append("## Negatives (160 snippets, no transaction fields)")
    lines.append("")
    lines.append(f"False claims: {neg_summary['claimed_total']} asserted "
                 f"values over {neg_summary['records']} snippets "
                 f"({neg_summary['claimed_total'] / neg_summary['records']:.2f} "
                 "per snippet); unknown detection "
                 f"{neg_summary['unknown_detection_rate']:.1%} of "
                 f"{neg_summary['absent_total']} absent fields.")
    neg_cat = Counter(f for _c, f, _t, _w, _g, _x in neg_failures)
    for f, n in neg_cat.most_common():
        lines.append(f"- false_positive · {f}: {n}")
    lines.append("")
    lines.append("## Adversarial hand-written (32 cases, synthetic, "
                 "developer-authored — not blind)")
    lines.append("")
    lines.append(f"Record exact {adv_summary['record_exact']}/"
                 f"{adv_summary['records']} "
                 f"({adv_summary['record_accuracy']:.1%}); precision on "
                 f"asserted {adv_summary['precision_on_asserted']:.2%} "
                 f"({adv_summary['claimed_correct']}/"
                 f"{adv_summary['claimed_total']}).")
    for cat, f, tag, want, got, text in adv_failures:
        lines.append(f"- [{cat} · {f}] want={want!r} got={got!r} — {text}")
    lines.append("")
    lines.append("## Error taxonomy (main set, pooled 5 seeds)")
    lines.append("")
    tax = Counter((cat, f) for cat, f, _t, _w, _g, _x in all_failures)
    for (cat, f), n in tax.most_common():
        lines.append(f"- {cat} · {f}: {n}")
    lines.append("")
    lines.append("Examples (seed 42, first 8):")
    lines.append("")
    for cat, f, tag, want, got, text in failures42[:8]:
        lines.append(f"- [{cat} · {f} · {tag}] want={want!r} got={got!r} "
                     f"— {text}")
    lines.append("")
    lines.append("## Record-boundary evaluation (separate from fields)")
    lines.append("")
    lines.append("| Blob kind | Blobs | True | Predicted | Correct | "
                 "Spurious | Missed |")
    lines.append("|---|---|---|---|---|---|---|")
    for kind in sorted(boundary["by_kind"]):
        c = boundary["by_kind"][kind]
        lines.append(f"| {kind} | {c['blobs']} | {c['true_records']} | "
                     f"{c['pred_records']} | {c['tp']} | {c['fp']} | "
                     f"{c['fn']} |")
    lines.append("")
    lines.append("## Honest limits")
    lines.append("")
    lines.append("- Synthetic and format-family-bound; held-out shapes "
                 "score lower by design and are the better guide.")
    lines.append("- Adversarial cases were written by the developer "
                 "knowing the engine; they probe traps, they do not "
                 "estimate field accuracy.")
    lines.append("- Confidence is a heuristic until calibrated on "
                 "labelled real data; ECE/Brier above measure it only "
                 "on this synthetic family.")
    lines.append("- paid_status ground truth follows wording; percent "
                 "and URL fields are not benchmarked.")
    return "\n".join(lines) + "\n", summary, boundary, rows

def main():
    report, summary, boundary, _rows = build_report()
    print(report)
    if "--no-write" not in sys.argv:
        path = os.path.join(HERE, "BENCHMARK.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(report)
        print(f"[written to {path}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
