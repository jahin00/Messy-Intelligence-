"""
Messy Intelligence — core engine
================================
Pattern + rules engine (NO machine learning, NO fake AI claims).

Pipeline:
  messy free text / files  ->  split into records (a paragraph can hold
  several transactions)  ->  pattern detectors claim fields (date, name,
  phone, money, ...) with triple confidence (extraction / validation /
  contextual) + reason + provenance  ->  clean structured table  ->
  KPIs / discrepancy investigations.

v1.1 additions (all deterministic rules/statistics — still NO ML, NO LLM):
  multi-record detection, number words + '4.5k' shorthand, relative dates
  resolved against a reference date and marked inferred, .xlsx + batch
  ingestion helpers, source-type classification, field provenance,
  discrepancy investigation panels, rule-based natural-language filter.

Everything here is pure Python + pandas so it can be unit-tested
without Streamlit:  `python test_engine.py`
"""

import io
import re
import math
from dataclasses import dataclass, field as dc_field
from datetime import date, datetime, timedelta

import pandas as pd

# --------------------------------------------------------------------------
# Reference vocabularies (small, explicit, editable)
# --------------------------------------------------------------------------

CITIES = [
    "Dhaka", "Chattogram", "Chittagong", "Sylhet", "Khulna", "Rajshahi",
    "Barisal", "Barishal", "Cumilla", "Comilla", "Rangpur", "Mymensingh",
    "Narayanganj", "Gazipur", "Cox's Bazar", "Jashore", "Bogura",
]

CATEGORIES = [
    "Electronics", "Clothing", "Groceries", "Grocery", "Furniture",
    "Pharmacy", "Cosmetics", "Footwear", "Travel", "Kitchen", "Home",
    "Sports", "Books", "Toys", "Health", "Beauty", "Accessories",
]

# Fallback product vocabulary: used only when no structural product
# pattern matched, and always at reduced confidence.
KNOWN_PRODUCTS = [
    "Wireless Mouse", "Bluetooth Speaker", "Laptop Stand", "Cotton Saree",
    "USB Cable", "Power Bank", "Leather Wallet", "Hand Bag", "Winter Jacket",
    "Office Chair", "Ceramic Mug Set", "Desk Lamp", "Gaming Laptop",
    "Notebook Pack", "Running Shoes", "Mixer Grinder", "Phone Case",
    "Saree Blouse", "Water Bottle", "Kitchen Towel Set", "Yoga Mat",
    "Mechanical Keyboard", "LED Bulb", "Handmade Soap Set", "Sunglasses",
    "Backpack", "Hair Dryer", "Cotton T-Shirt",
]

PAYMENT_METHODS = ["bKash", "Nagad", "Rocket", "Card", "Cash on Delivery",
                   "Cash", "Bank Transfer"]

FIELD_COLUMNS = [
    "date", "person_name", "phone", "email", "order_id", "product",
    "category", "quantity", "unit_price", "amount", "percent",
    "city", "payment_method", "paid_status", "url",
]

REQUIRED_FIELDS = ["person_name", "amount", "phone"]

# v1.1: number words one..twenty (deterministic word -> digit conversion)
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
}
_NUMWORD_RE = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))

# v1.1: source types a record can be classified as
SOURCE_TYPES = ["invoice", "order", "payment/transaction",
                "customer record", "unknown"]

# --------------------------------------------------------------------------
# Built-in patterns
# --------------------------------------------------------------------------

BUILTIN_PATTERNS = {
    "date": {
        "description": "Calendar date: DD/MM/YYYY, DD-MM-YYYY, YYYY-MM-DD, "
                       "DD.MM.YYYY, '12 Mar 2026' or 'Mar 12, 2026'",
        "example": "12/03/2026",
        "regex": r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
                 r"\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}|"
                 r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}",
    },
    "person_name": {
        "description": "Two or three capitalised words, e.g. 'Rahim Uddin'",
        "example": "Rahim Uddin",
        "regex": r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}",
    },
    "phone": {
        "description": "Bangladeshi mobile: 01XXXXXXXXX, 01712-345678 or +8801XXXXXXXXX",
        "example": "01712-345678",
        "regex": r"(?:\+?880|0)1[3-9]\d{2}[-\s]?\d{6}",
    },
    "email": {
        "description": "Standard email address",
        "example": "name@example.com",
        "regex": r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
    },
    "money": {
        "description": "Amount with a currency marker: 4,500tk, 3600 taka, BDT 2,800, Tk 950",
        "example": "4,500tk",
        "regex": r"(?:tk|taka|bdt|৳|\$)\s*[\d,]+(?:\.\d+)?|[\d,]+(?:\.\d+)?\s*(?:tk|taka|bdt|৳)",
    },
    "order_id": {
        "description": "Order / invoice id after #, 'order' or 'invoice', e.g. #A-1023",
        "example": "#A-1023",
        "regex": r"(?:order|invoice|inv|receipt|ord)\s*#?\s*:?\s*([A-Za-z]{1,3}-?\d{2,})|#\s*([A-Za-z]{1,3}-?\d{2,})",
    },
    "quantity": {
        "description": "Quantity: '3x', 'qty: 2', '6 pcs', '2 items'",
        "example": "3x",
        "regex": r"\d+\s*(?:x|×)|qty[:\s]*\d+|\d+\s*(?:pcs|pieces|items|units|pc)\b",
    },
    "percent": {
        "description": "Percentage value, e.g. 15%",
        "example": "15%",
        "regex": r"\d+(?:\.\d+)?\s*%",
    },
    "url": {
        "description": "Web address",
        "example": "https://example.com",
        "regex": r"https?://[^\s,;]+|www\.[^\s,;]+",
    },
}

# --------------------------------------------------------------------------
# Pattern compiler: format tokens / by-example / raw regex
# --------------------------------------------------------------------------

# Token -> regex fragment. Longest tokens are replaced first.
FORMAT_TOKENS = [
    ("YYYY", r"\d{4}"), ("YY", r"\d{2}"),
    ("DD", r"\d{1,2}"), ("MM", r"\d{1,2}"),
    ("First", r"[A-Z][a-z]+"), ("Last", r"[A-Z][a-z]+"),
    ("Name", r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*"),
    ("9999", r"[\d,]+(?:\.\d+)?"), ("999", r"\d+"), ("99", r"\d+"),
    ("AAAA", r"[A-Za-z]+"), ("AA", r"[A-Za-z]+"),
    ("XXX", r"\S+"),
]


def compile_format_pattern(format_str):
    """Compile a token format like 'DD/MM/YYYY', '+880 99999-999999',
    'First Last' or '9999 Tk' into a regex string."""
    out, i = [], 0
    tokens = sorted(FORMAT_TOKENS, key=lambda t: -len(t[0]))
    while i < len(format_str):
        hit = None
        for tok, frag in tokens:
            if format_str.startswith(tok, i):
                hit = (tok, frag)
                break
        if hit:
            out.append(hit[1])
            i += len(hit[0])
        else:
            out.append(re.escape(format_str[i]))
            i += 1
    return "".join(out)


def compile_example_pattern(example):
    """Infer a regex from one example string: digit runs become \\d+,
    letter runs become [A-Za-z]+, separators are kept literally."""
    out, i = [], 0
    while i < len(example):
        ch = example[i]
        if ch.isdigit():
            j = i
            while j < len(example) and (example[j].isdigit() or example[j] == ","):
                j += 1
            out.append(r"[\d,]+(?:\.\d+)?")
            i = j
        elif ch.isalpha():
            j = i
            while j < len(example) and example[j].isalpha():
                j += 1
            out.append(r"[A-Za-z]+")
            i = j
        else:
            out.append(re.escape(ch))
            i += 1
    return "".join(out)


# Phase 2: rule priority. Explicit user rules (raw regex / format tokens
# the user typed deliberately) outrank taught-by-example generalisations,
# which outrank built-in detectors. Same-priority patterns that disagree
# on a value are flagged as a conflict and neither is applied.
PATTERN_PRIORITIES = ["user_explicit", "taught_example", "built_in"]
_PRIORITY_RANK = {p: i for i, p in enumerate(PATTERN_PRIORITIES)}


@dataclass
class CustomPattern:
    name: str
    field: str                      # target column, e.g. "date", "phone"
    source: str                     # "builtin" | "format" | "example" | "regex"
    source_text: str                # what the user typed
    regex: str                      # compiled regex
    priority: str = None            # see PATTERN_PRIORITIES; derived if None
    version: int = 1
    status: str = "active"          # active | disabled | draft

    @property
    def priority_class(self):
        if self.priority in _PRIORITY_RANK:
            return self.priority
        return {"regex": "user_explicit", "format": "user_explicit",
                "example": "taught_example",
                "builtin": "built_in"}.get(self.source, "taught_example")

    def to_dict(self):
        return {"name": self.name, "field": self.field,
                "source": self.source, "source_text": self.source_text,
                "regex": self.regex, "priority": self.priority_class,
                "version": self.version, "status": self.status}

    @classmethod
    def from_dict(cls, d):
        return cls(name=d["name"], field=d["field"], source=d["source"],
                   source_text=d["source_text"], regex=d["regex"],
                   priority=d.get("priority"),
                   version=int(d.get("version", 1)),
                   status=d.get("status", "active"))

    def test(self, sample):
        m = re.search(self.regex, sample or "", flags=re.IGNORECASE)
        if not m:
            return {"matched": False, "match": None, "groups": []}
        return {"matched": True, "match": m.group(0),
                "groups": [g for g in m.groups() if g is not None]}


def make_custom_pattern(name, field, source, source_text, priority=None,
                        version=1, status="active"):
    if source == "format":
        regex = compile_format_pattern(source_text)
    elif source == "example":
        regex = compile_example_pattern(source_text)
    elif source == "regex":
        regex = source_text
        re.compile(regex)  # validate; raises re.error on a bad pattern
    elif source == "builtin":
        regex = BUILTIN_PATTERNS[field]["regex"]
    else:
        raise ValueError(f"unknown pattern source: {source}")
    return CustomPattern(name=name, field=field, source=source,
                         source_text=source_text, regex=regex,
                         priority=priority, version=version, status=status)


def test_pattern(regex, sample):
    """Test any compiled regex against a sample string."""
    try:
        m = re.search(regex, sample or "", flags=re.IGNORECASE)
    except re.error as exc:
        return {"matched": False, "match": None, "groups": [], "error": str(exc)}
    if not m:
        return {"matched": False, "match": None, "groups": []}
    return {"matched": True, "match": m.group(0),
            "groups": [g for g in m.groups() if g is not None]}


# --------------------------------------------------------------------------
# Single-value type detection
# --------------------------------------------------------------------------

def _parse_number(s):
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _try_parse_date(s):
    """Return a datetime.date or None. BD convention: day first."""
    s = str(s).strip()
    fmts = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%y",
            "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y")
    for f in fmts:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            continue
    # month-first fallback for things like 03/25/2026
    for f in ("%m/%d/%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def detect_type(value):
    """Classify ONE value. Returns (type_name, confidence 0..1)."""
    if value is None:
        return ("empty", 1.0)
    s = str(value).strip()
    if s == "":
        return ("empty", 1.0)
    low = s.lower()
    if low in ("yes", "no", "true", "false", "paid", "unpaid", "delivered",
               "pending", "done", "ok"):
        return ("boolean", 0.9)
    if re.fullmatch(BUILTIN_PATTERNS["email"]["regex"], s, re.I):
        return ("email", 0.99)
    if re.fullmatch(BUILTIN_PATTERNS["url"]["regex"], s, re.I):
        return ("url", 0.97)
    if re.fullmatch(BUILTIN_PATTERNS["phone"]["regex"].replace(" ", r"\s?"), s):
        return ("phone", 0.97)
    if re.fullmatch(r"[\d,]+(?:\.\d+)?\s*%", s):
        return ("percent", 0.97)
    if re.fullmatch(BUILTIN_PATTERNS["money"]["regex"], s, re.I):
        return ("money", 0.95)
    d = _try_parse_date(s)
    if d is not None:
        return ("date", 0.95)
    if re.fullmatch(r"[A-Za-z]{1,3}-?\d{3,}", s):
        return ("order_id", 0.85)
    if re.fullmatch(r"\d+\s*(?:x|pcs|pieces|items|units|pc)", s, re.I):
        return ("quantity", 0.9)
    if _parse_number(s) is not None:
        return ("number", 0.9)
    if any(s.lower() == c.lower() for c in CATEGORIES):
        return ("category", 0.9)
    if any(s.lower() == c.lower() for c in CITIES):
        return ("address", 0.85)
    if any(s.lower() == p.lower() for p in KNOWN_PRODUCTS):
        return ("product", 0.85)
    if re.fullmatch(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}", s):
        return ("person_name", 0.7)
    return ("text", 0.5)


# --------------------------------------------------------------------------
# Entry splitting
# --------------------------------------------------------------------------

_CONT_PREFIXES = ("note", "address", "addr", "delivery", "phone", "tel",
                  "email", "customer", "name", "date", "item", "product",
                  "qty", "total", "paid", "payment", "contact")


def split_entries(text):
    """Split messy text into entry blocks.

    Rules: blank lines and '---' lines separate blocks; inside a block,
    an indented line or a 'label:' line continues the previous entry,
    any other line starts a new entry. A CSV header row is skipped and
    each remaining CSV row becomes one entry.
    """
    if not text:
        return []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    # CSV-ish input: first line is a pure header — several comma-separated
    # segments that are ALL plain field-name words (no digits, no values)
    first = next((ln for ln in lines if ln.strip()), "")
    _segs = [s.strip().lower() for s in first.split(",")]
    _field_words = {"name", "customer", "customer_name", "date", "amount",
                    "price", "phone", "product", "qty", "quantity", "total",
                    "order", "order_id", "email", "city", "category",
                    "payment", "unit_price", "id"}
    if (len(_segs) >= 4
            and all(re.fullmatch(r"[a-z_ /]+", s) for s in _segs)
            and sum(s in _field_words for s in _segs) >= 3):
        entries = []
        for ln in lines[lines.index(first) + 1:]:
            if ln.strip():
                entries.append(ln.strip())
        return entries

    def _looks_like_header(s):
        """A short line with no date, money or phone is a block opener
        (e.g. 'Sale entry', 'Order #M-1404') whose following label lines
        belong to the same entry."""
        return (len(s) < 60
                and not re.search(_DATE_CANDIDATE, s)
                and not re.search(BUILTIN_PATTERNS["phone"]["regex"], s)
                and not re.search(r"tk|taka|bdt|৳", s, re.I))

    entries, current, in_block = [], None, False
    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if stripped == "" or stripped == "---":
            if current:
                entries.append(current.strip())
                current, in_block = None, False
            continue
        is_label = any(stripped.lower().startswith(p + ":")
                       for p in _CONT_PREFIXES)
        is_continuation = (
            line[:1] in (" ", "\t")
            or stripped.startswith(("-", "•"))
            or (is_label and in_block)
        )
        if current is not None and is_continuation:
            current += " " + stripped.lstrip("-• ").strip()
            in_block = True
        else:
            if current:
                entries.append(current.strip())
            current = stripped
            in_block = _looks_like_header(stripped)
    if current:
        entries.append(current.strip())
    return [e for e in entries if e]


# --------------------------------------------------------------------------
# v1.1: multi-record detection, source identification, upload ingestion
# --------------------------------------------------------------------------

_MONEY_HINT = re.compile(
    r"(?:tk|taka|bdt|৳|\$)\s*[\d,]+|[\d,]+(?:\.\d+)?\s*(?:tk|taka|bdt|৳)\b"
    r"|[\d]+(?:\.\d+)?\s*k\b", re.I)
_TXN_VERB = re.compile(r"\b(?:paid|ordered|bought|purchased|buying|payment)\b", re.I)
_NAME_BEFORE_VERB = re.compile(
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}|[A-Z]\.\s*[A-Z][a-z]+)\s+"
    r"(?:paid|ordered|bought|purchased)\b")


def _looks_like_txn_start(chunk):
    """A sentence chunk starts a NEW transaction if it carries its own
    money value AND its own actor (a name attached to a transaction verb)."""
    return bool(_MONEY_HINT.search(chunk) and _NAME_BEFORE_VERB.search(chunk))


def split_multi_record(block):
    """Split ONE text block into multiple records when it contains several
    distinct transactions in running prose, e.g.
    'Rahim purchased 3 mice for 4500 Tk. Karim ordered 2 keyboards for
    3000 Tk.' -> 2 records. Sentences that merely continue a record
    ('Phone 01812...', 'Order #K-1202.') stay attached to it: they only
    start a new record when they carry their own money + actor."""
    if not block:
        return []
    chunks = re.split(r"(?<=[.!?])\s+(?=[A-Z])", block.strip())
    if len(chunks) <= 1:
        return [block.strip()]
    records, current = [], chunks[0]
    for chunk in chunks[1:]:
        if _looks_like_txn_start(chunk) and _MONEY_HINT.search(current):
            records.append(current.strip())
            current = chunk
        else:
            current += " " + chunk
    records.append(current.strip())
    return [r for r in records if r]


def split_into_records(text):
    """Full record pipeline: block splitting, then multi-record splitting."""
    records = []
    for block in split_entries(text):
        records.extend(split_multi_record(block))
    return records


def count_records(text):
    return len(split_into_records(text)) if text and text.strip() else 0


def classify_source(row, raw_text):
    """Classify what kind of business document a record came from, from
    keywords/content only (rule-based). Returns one of SOURCE_TYPES."""
    low = (raw_text or "").lower()
    if "invoice" in low:
        return "invoice"
    if "receipt" in low:
        return "payment/transaction"
    if row.get("order_id") or re.search(r"\border\b", low):
        return "order"
    has_money = row.get("amount") is not None
    has_contact = bool(row.get("phone") or row.get("email"))
    if has_contact and not has_money and not row.get("product"):
        return "customer record"
    if has_money or re.search(r"\bpaid\b|\bpayment\b", low):
        return "payment/transaction"
    return "unknown"


def entries_from_upload(filename, data_bytes):
    """Turn one uploaded file (.txt/.csv/.xlsx) into messy-entry text.

    xlsx: every sheet is read; each row becomes one entry. When a sheet
    has recognisable field-name headers, cells are emitted as
    'header: value' pairs (the parser understands labelled values);
    otherwise values are joined plainly. Returns entry text (may be '')."""
    name = (filename or "").lower()
    if name.endswith(".xlsx"):
        import pandas as pd  # local import: engine stays light without it
        sheets = pd.read_excel(io.BytesIO(data_bytes), sheet_name=None,
                               header=None, dtype=str)
        lines = []
        for _sheet, frame in sheets.items():
            if frame is None or len(frame) == 0:
                continue
            rows = frame.where(pd.notna(frame), None).values.tolist()
            header = None
            if rows:
                cells = [str(c).strip().lower() for c in rows[0] if c]
                field_words = {"name", "customer", "customer_name", "date",
                               "amount", "price", "phone", "product", "qty",
                               "quantity", "total", "order", "order_id",
                               "email", "city", "category", "payment",
                               "unit_price", "id"}
                if (len(cells) >= 3
                        and sum(c in field_words for c in cells) >= 3):
                    header = [str(c).strip() if c else "" for c in rows[0]]
                    rows = rows[1:]
            for r in rows:
                vals = [(h, str(v).strip()) for h, v in
                        zip(header or [""] * len(r), r) if v]
                if not vals:
                    continue
                if header:
                    lines.append(", ".join(f"{h}: {v}" if h else v
                                           for h, v in vals))
                else:
                    lines.append(", ".join(v for _h, v in vals))
        return "\n".join(lines)
    if name.endswith(".csv"):
        # Structured CSV (ported from the NiceGUI copy, 14 Dec 2026, when
        # the two engine copies were unified): if the first row is a
        # header (3+ cells, none numeric), emit each row as
        # 'header: value' pairs so the parser sees labelled values
        # instead of bare numbers, and the header itself never becomes
        # a junk record.
        import csv as _csv
        raw = data_bytes.decode("utf-8", errors="replace")
        rows = [r for r in _csv.reader(io.StringIO(raw))
                if any(str(c).strip() for c in r)]
        if len(rows) >= 2 and len(rows[0]) >= 3:
            def _is_num(s):
                try:
                    float(str(s).replace(",", ""))
                    return True
                except (TypeError, ValueError):
                    return False
            if not any(_is_num(c) for c in rows[0]):
                header = [str(c).strip() for c in rows[0]]
                out = []
                for r in rows[1:]:
                    pairs = [f"{h}: {str(v).strip()}"
                             for h, v in zip(header, r) if str(v).strip()]
                    if pairs:
                        out.append(", ".join(pairs))
                if out:
                    return "\n".join(out)
        return raw
    # txt / anything else: decode as text
    return data_bytes.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------
# Unstructured parser
# --------------------------------------------------------------------------

class _Claimer:
    """Claims spans of the working text so later detectors cannot
    re-use the same characters."""

    def __init__(self, text):
        self.text = text
        self.chars = list(text)

    def mask(self, start, end):
        for i in range(start, end):
            self.chars[i] = " "

    def remaining(self):
        return "".join(self.chars)

    def search(self, pattern, flags=re.IGNORECASE):
        return re.search(pattern, self.remaining(), flags=flags)

    def finditer(self, pattern, flags=re.IGNORECASE):
        return list(re.finditer(pattern, self.remaining(), flags=flags))


_DATE_CANDIDATE = BUILTIN_PATTERNS["date"]["regex"]


def _clean_product(raw):
    p = re.sub(r"\s+", " ", (raw or "").strip(" ,;|—–-"))
    p = re.sub(r"^(a|an|the)\s+", "", p, flags=re.I)
    # v1.1: drop a leading quantity token ('3 mice' -> 'Mice',
    # 'three wireless mice' -> 'Wireless Mice')
    p = re.sub(r"^(?:\d+\s*(?:x\s*)?|" + _NUMWORD_RE + r"\s+)", "", p,
               flags=re.I)
    p = re.sub(r"^(a|an|the)\s+", "", p, flags=re.I)
    return p.title() if p else ""


# --------------------------------------------------------------------------
# Phase 1 (14 Dec 2026): provenance classes + heuristic confidence
# --------------------------------------------------------------------------
# Every claimed cell carries a provenance_class:
#   extracted  - value is the verbatim source substring
#   normalized - deterministic format conversion of a verbatim span
#                (date -> ISO, phone digits, money -> number, title-case)
#   declared   - explicitly labelled in the source ("Customer:", "qty:")
#                or matched by a user-taught custom pattern
#   inferred   - derived under an assumption (4.5k -> 4500, number word,
#                relative date). Inferred cells are EXCLUDED from KPI
#                totals and cannot confirm a discrepancy.
#   unknown    - field absent; never invented (see cell_provenance()).
# Legacy meta["status"] is kept for UI compatibility: extracted /
# normalized / declared all map to status "extracted".

PROVENANCE_CLASSES = ["extracted", "normalized", "declared",
                      "inferred", "unknown"]
ADMITTED_CLASSES = {"extracted", "normalized", "declared"}


def _classify_provenance(field_name, value, span_text, status,
                         declared=False):
    if status == "inferred":
        return "inferred"
    if declared:
        return "declared"
    span_text = span_text or ""
    if field_name in ("amount", "unit_price", "quantity", "percent",
                      "date"):
        return "normalized"
    if str(value) == span_text:
        return "extracted"
    return "normalized"


def _confidence_tier(score):
    if score is None:
        return "unknown"
    if score >= 0.90:
        return "high"
    if score >= 0.75:
        return "medium"
    return "low"


def _heuristic_confidence(base, validation, contextual, provenance_class,
                          ambiguity_count=1):
    """Feature-derived HEURISTIC confidence (uncalibrated — see
    BENCHMARK.md ECE/Brier). Features: detector match-strength prior
    (base), value validation, cross-field contextual agreement,
    provenance specificity (declared > extracted/normalized >
    inferred), and ambiguity (same source text occurring more than
    once in the entry). Returns (score, features_dict)."""
    score = float(base)
    feats = {"match_strength_prior": round(float(base), 2)}
    if validation is not None:
        feats["validation"] = validation
        if validation < 0.8:
            score = min(score, 0.55)          # invalid value: distrust cap
        elif validation >= 0.95:
            score += 0.02
    if contextual is not None:
        feats["contextual"] = contextual
        if contextual <= 0.4:
            score -= 0.25                     # cross-field disagreement
        elif contextual >= 0.95:
            score += 0.02
    feats["provenance_class"] = provenance_class
    if provenance_class == "declared":
        score += 0.03
    elif provenance_class == "inferred":
        score -= 0.05
    feats["ambiguity_count"] = int(ambiguity_count)
    if ambiguity_count > 1:
        score -= 0.05
    score = max(0.05, min(0.98, score))
    return round(score, 2), feats


def _parse_entry_full(text, custom_patterns=None, entry_no=1,
                      reference_date=None):
    """Extract structured fields from ONE messy entry.
    Returns (row_dict, confidences_dict, field_meta_dict).

    field_meta[field] = {extraction_confidence, validation_confidence,
    contextual_confidence, reason, provenance, status} where status is
    'extracted' (read directly from the source), 'inferred' (derived by
    a deterministic conversion: 4.5k -> 4500, 'three' -> 3, 'yesterday'
    -> a calendar date) or 'unknown'."""
    reference_date = reference_date or date.today()
    claimer = _Claimer(text)
    row = {c: None for c in FIELD_COLUMNS}
    row["invalid_date_raw"] = None
    row["invalid_email_raw"] = None
    conf = {}
    meta = {}

    def claim(field_name, value, confidence, span=None, reason=None,
              status="extracted", rule_id=None, declared=False):
        if value in (None, ""):
            return False
        if row.get(field_name) not in (None, ""):
            return False
        row[field_name] = value
        span_text = text[span[0]:span[1]] if span else ""
        meta[field_name] = {
            "extraction_confidence": round(float(confidence), 2),
            "validation_confidence": None,   # filled in after parsing
            "contextual_confidence": None,   # filled in after parsing
            "confidence": None,              # heuristic, filled in below
            "confidence_tier": None,
            "confidence_features": {},
            "confidence_basis": "heuristic (uncalibrated)",
            "reason": reason or f"matched the {field_name} pattern",
            "provenance": span_text,
            "provenance_class": _classify_provenance(
                field_name, value, span_text, status, declared),
            "rule_id": rule_id or f"{field_name}.pattern",
            # v1.9: exact character offsets into the raw entry text, so a
            # value can be traced back to its source span (traceability).
            "span_start": int(span[0]) if span else None,
            "span_end": int(span[1]) if span else None,
            "status": status,
        }
        if span:
            claimer.mask(span[0], span[1])
        return True

    # ---- 0. user custom patterns first, by priority (Phase 2):
    # user_explicit > taught_example > built_in. Same-priority patterns
    # producing DIFFERENT values for one field = conflict: neither is
    # applied (field falls through to lower priority / built-ins) and
    # the conflict is recorded on the row + field meta.
    pattern_conflicts = []

    def _pattern_value(pat, m):
        raw_val = next((g for g in m.groups() if g), m.group(0))
        val = raw_val.strip()
        if pat.field == "date":
            d = _try_parse_date(val)
            if d:
                val = d.isoformat()
        elif pat.field in ("amount", "unit_price"):
            val = _parse_number(val)
        elif pat.field == "quantity":
            n = re.search(r"\d+", val)
            val = int(n.group(0)) if n else val
        return val

    _active = [p for p in (custom_patterns or [])
               if getattr(p, "status", "active") == "active"
               and p.field in FIELD_COLUMNS]
    _active.sort(key=lambda p: _PRIORITY_RANK[p.priority_class])
    _conflicted = set()          # id(pat) barred by a same-priority clash
    _by_field_rank = {}
    for pat in _active:
        m = re.search(pat.regex, text, flags=re.IGNORECASE)
        if m:
            _by_field_rank.setdefault(
                (pat.field, pat.priority_class), []).append(
                (pat, _pattern_value(pat, m)))
    for (fld, prio), hits in _by_field_rank.items():
        distinct = {str(v) for _p, v in hits}
        if len(hits) > 1 and len(distinct) > 1:
            pattern_conflicts.append({
                "field": fld, "priority": prio,
                "patterns": [p.name for p, _v in hits],
                "values": [v for _p, v in hits],
                "detail": "same-priority patterns disagree; neither "
                          "applied — resolve or disable one"})
            _conflicted.update(id(p) for p, _v in hits)
    for pat in _active:
        if id(pat) in _conflicted:
            continue
        target = pat.field
        m = claimer.search(pat.regex)
        if not m:
            continue
        claim(target, _pattern_value(pat, m), 0.92, (m.start(), m.end()),
              reason=f"matched your custom pattern '{pat.name}' "
                     f"({pat.priority_class}, v{pat.version})",
              rule_id=f"custom_pattern:{pat.name}", declared=True)

    # ---- 1. email / url / phone / order id (unambiguous shapes first)
    m = claimer.search(BUILTIN_PATTERNS["email"]["regex"])
    if m:
        claim("email", m.group(0).lower(), 0.99, (m.start(), m.end()),
              reason="matched the email pattern (name@domain.tld)")
    else:
        bad = re.search(r"\S+@\S+", claimer.remaining())
        if bad:
            row["invalid_email_raw"] = bad.group(0)

    m = claimer.search(BUILTIN_PATTERNS["url"]["regex"])
    if m:
        claim("url", m.group(0), 0.97, (m.start(), m.end()),
              reason="matched the URL pattern")

    m = claimer.search(BUILTIN_PATTERNS["phone"]["regex"])
    if m:
        claim("phone", re.sub(r"[\s\-]", "", m.group(0)), 0.97,
              (m.start(), m.end()),
              reason="matched phone pattern (BD mobile: 01 / +8801, "
                     "11 digits)")
    else:
        # labelled phone that failed the strict pattern -> low confidence
        m2 = claimer.search(r"(?:phone|tel|contact)[:\s]*([+\d][\d\s\-]{6,})")
        if m2:
            claim("phone", m2.group(1).strip(), 0.55, (m2.start(), m2.end()),
                  reason="labelled as phone but does not match the strict "
                         "BD mobile pattern")

    m = claimer.search(BUILTIN_PATTERNS["order_id"]["regex"])
    if m:
        oid = next((g for g in m.groups() if g), None)
        if oid:
            claim("order_id", oid.upper(), 0.95, (m.start(), m.end()),
                  reason="matched the order/invoice ID pattern (#X-0000)")

    # ---- 2. date (validate; keep invalid candidates for the audit)
    for m in claimer.finditer(_DATE_CANDIDATE):
        raw = m.group(0)
        d = _try_parse_date(raw)
        if d is not None:
            claim("date", d.isoformat(), 0.95, (m.start(), m.end()),
                  reason="matched the date pattern and parsed as a valid "
                         "calendar date (day-first)")
            break
        if row["invalid_date_raw"] is None:
            row["invalid_date_raw"] = raw
            claimer.mask(m.start(), m.end())
    # v1.1: relative date, only when no explicit date was found —
    # resolved against the reference date, marked INFERRED.
    if row["date"] is None:
        m = claimer.search(r"\b(yesterday|today|tomorrow)\b")
        if m:
            word = m.group(1).lower()
            delta = {"yesterday": -1, "today": 0, "tomorrow": 1}[word]
            claim("date", (reference_date + timedelta(days=delta)).isoformat(),
                  0.75, (m.start(), m.end()),
                  reason=f"relative date '{word}' resolved against the "
                         f"reference date {reference_date.isoformat()}",
                  status="inferred")

    # ---- 3. percent
    m = claimer.search(r"(\d+(?:\.\d+)?)\s*%")
    if m:
        claim("percent", float(m.group(1)), 0.95, (m.start(), m.end()),
              reason="number followed by the % sign")

    # ---- 3b. person name (before money: the amount
    # patterns can mask the verb "paid" that anchors a name)
    m = claimer.search(r"(?:customer|buyer|name)[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})")
    if m:
        claim("person_name", m.group(1), 0.95, (m.start(1), m.end(1)),
              reason="labelled as the customer/name in the entry",
              rule_id="person_name.labelled", declared=True)
    if row["person_name"] is None:
        # v1.1: initialled name, e.g. 'R. Uddin' — kept EXACTLY as written,
        # never expanded to a guessed full name.
        m = claimer.search(r"\b([A-Z]\.\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+"
                           r"(?:paid|ordered|bought|purchased)\b")
        if m:
            claim("person_name", re.sub(r"\s+", " ", m.group(1)), 0.78,
                  (m.start(1), m.end(1)),
                  reason="initialled name before a transaction verb — "
                         "kept as written, not expanded")
    if row["person_name"] is None:
        m = re.match(r"\s*(?:mr\.|mrs\.|ms\.)?\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b",
                     claimer.remaining())
        if m and m.group(1):
            claim("person_name", m.group(1), 0.85, (m.start(1), m.end(1)),
                  reason="capitalised name at the start of the entry")
    if row["person_name"] is None:
        # {0,2} extra words: a single-word name ('Rahim purchased ...')
        # counts too — it is still directly anchored to the verb.
        m = claimer.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s+"
                            r"(?:paid|ordered|bought|purchased)\b")
        if m:
            claim("person_name", m.group(1), 0.8, (m.start(1), m.end(1)),
                  reason="capitalised name directly before a transaction verb")


    # ---- 4. unit price (before total, so '@ 250tk = 1,000tk' splits right)
    unit_patterns = [
        (r"(?:unit price|price each|rate)[:\s]*(?:tk|bdt|৳)?\s*([\d,]+(?:\.\d+)?)", 0.95),
        (r"@\s*(?:tk|bdt|৳)?\s*([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt)?", 0.9),
        (r"([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt|৳)\s*(?:each|per unit|per piece|/pc)\b", 0.92),
        (r"(?:at)\s+(?:tk|taka|bdt|৳)?\s*([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt)?\s+each\b", 0.88),
    ]
    for pat, c in unit_patterns:
        m = claimer.search(pat)
        if m and claim("unit_price", _parse_number(m.group(1)), c,
                       (m.start(), m.end()),
                       reason="labelled / positioned as a per-unit price"):
            break

    # ---- 5. amount / total money
    amount_patterns = [
        (r"=\s*(?:tk|bdt|৳)?\s*([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt)?", 0.93),
        (r"(?:total|paid|amount|received|payment of|price)[:\s]*(?:tk|bdt|৳|\$)?\s*([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt)?", 0.93),
        (r"(?:tk|bdt|৳)\s*([\d][\d,]*(?:\.\d+)?)", 0.9),
        (r"([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt|৳)\b", 0.9),
        (r"\$\s*([\d,]+(?:\.\d+)?)", 0.88),
    ]
    # v1.1: shorthand money FIRST — '4.5k' means 4,500 (deterministic
    # conversion, marked inferred). It must run before the plain amount
    # patterns, which would otherwise grab '4.5' out of '4.5k'.
    if row["amount"] is None:
        m = claimer.search(r"([\d]+(?:\.\d+)?)\s*k\b")
        if m:
            claim("amount", float(m.group(1)) * 1000, 0.82,
                  (m.start(), m.end()),
                  reason="shorthand 'k' amount expanded x1000 (4.5k = 4,500)",
                  status="inferred")
    for pat, c in amount_patterns:
        m = claimer.search(pat)
        if m and claim("amount", _parse_number(m.group(1)), c,
                       (m.start(), m.end()),
                       reason="amount with a currency marker / total label"):
            break
    # a second leftover money value becomes unit_price if still unknown
    if row["unit_price"] is None:
        m = claimer.search(r"([\d,]+(?:\.\d+)?)\s*(?:tk|taka|bdt|৳)\b")
        if m:
            claim("unit_price", _parse_number(m.group(1)), 0.6,
                  (m.start(), m.end()),
                  reason="second money value in the entry — assumed to be "
                         "the unit price (unconfirmed)")

    # ---- 6. quantity (+ remember the 'Nx' span: product usually follows)
    qty_span_end = None
    m = claimer.search(r"(\d+)\s*(?:x|×)\s*")
    if m:
        if claim("quantity", int(m.group(1)), 0.92, (m.start(), m.end())):
            qty_span_end = m.end()
    if row["quantity"] is None:
        m = claimer.search(r"(?:x|×)\s*(\d+)\b")
        if m:
            claim("quantity", int(m.group(1)), 0.85, (m.start(), m.end()))
    if row["quantity"] is None:
        m = claimer.search(r"qty[:\s]*(\d+)")
        if m:
            claim("quantity", int(m.group(1)), 0.95, (m.start(), m.end()),
              rule_id="quantity.labelled", declared=True)
    if row["quantity"] is None:
        m = claimer.search(r"(\d+)\s*(?:pcs|pieces|items|units|pc)\b")
        if m:
            claim("quantity", int(m.group(1)), 0.9, (m.start(), m.end()))
    if row["quantity"] is None:
        m = claimer.search(r"\(\s*qty[:\s]*(\d+)\s*\)")
        if m:
            claim("quantity", int(m.group(1)), 0.9, (m.start(), m.end()))
    # v1.1: quantity written as a number word — 'three wireless mice'
    if row["quantity"] is None:
        m = claimer.search(r"\b(" + _NUMWORD_RE + r")\s+(?=[A-Za-z])")
        if m:
            claim("quantity", NUMBER_WORDS[m.group(1).lower()], 0.8,
                  (m.start(1), m.end(1)),
                  reason=f"quantity written as the word '{m.group(1)}' — "
                         "converted to a digit",
                  status="inferred")
    # v1.1: quantity as a bare count before the product, after a verb —
    # 'purchased 3 mice', 'ordered 2 keyboards'
    if row["quantity"] is None:
        m = claimer.search(r"(?:purchased|ordered|bought|buying)\s+(?:an?\s+)?"
                           r"(\d{1,3})\s+(?=[A-Za-z])")
        if m:
            claim("quantity", int(m.group(1)), 0.78, (m.start(1), m.end(1)),
                  reason="bare count between the verb and the product name")

    # ---- 7. product
    if qty_span_end is not None:
        rest = claimer.remaining()[qty_span_end:qty_span_end + 60]
        pm = re.match(r"\s*([A-Za-z][A-Za-z0-9 '&\-]{1,40}?)"
                      r"(?=\s*(?:,|\||;|—|–|\.|\border\b|\bphone\b|\bpaid\b|"
                      r"\btotal\b|@|=|\b\d{1,2}[/.\-]|\()|\s+for\b|\s+on\b)",
                      rest + " ,")
        if pm and len(pm.group(1).strip()) >= 3:
            claim("product", _clean_product(pm.group(1)), 0.85,
                  (qty_span_end + pm.start(1), qty_span_end + pm.end(1)))
    if row["product"] is None:
        m = claimer.search(r"(?:item|product)[:\s]+(.+?)(?=,|\||;|$| qty| total| phone)")
        if m:
            claim("product", _clean_product(m.group(1)), 0.92,
                  (m.start(1), m.end(1)),
                  rule_id="product.labelled", declared=True)
    if row["product"] is None:
        m = claimer.search(r"(?:bought|ordered|purchased)(?:\s+an?)?\s+(.+?)"
                           r"(?=,|\(|\s+on\s|\s+for\s|\s+x\d|\||$)")
        if m:
            claim("product", _clean_product(m.group(1)), 0.78,
                  (m.start(1), m.end(1)))
    if row["product"] is None:
        m = claimer.search(r"\(([A-Za-z][A-Za-z '&\-]{2,40})\)")
        if m and _parse_number(m.group(1)) is None:
            claim("product", _clean_product(m.group(1)), 0.6,
                  (m.start(1), m.end(1)))
    if row["product"] is None:
        # v1.1: 'paid 1500 Tk for a monitor' / 'for three wireless mice'
        m = claimer.search(r"\bfor\s+(?:an?\s+|the\s+)?"
                           r"([A-Za-z][A-Za-z0-9 '&\-]{2,40}?)"
                           r"(?=\s*(?:,|\||;|\.|$|\s+yesterday\b|"
                           r"\s+today\b|\s+tomorrow\b|\s+on\b))")
        if m and _parse_number(m.group(1)) is None:
            claim("product", _clean_product(m.group(1)), 0.72,
                  (m.start(1), m.end(1)),
                  reason="product named after 'for' following the amount")
    if row["product"] is None:
        rem = claimer.remaining()
        for prod in sorted(KNOWN_PRODUCTS, key=len, reverse=True):
            idx = rem.lower().find(prod.lower())
            if idx >= 0:
                claim("product", prod, 0.65, (idx, idx + len(prod)),
                      reason="matched the built-in product vocabulary "
                             "(weakest detector — please confirm)")
                break

    if row["person_name"]:
        _label_words = {"product", "date", "phone", "item", "total",
                        "customer", "order", "qty", "email", "category"}
        _words = row["person_name"].split()
        while len(_words) > 2 and _words[-1].lower() in _label_words:
            _words.pop()
        row["person_name"] = " ".join(_words)

    # ---- 9. category / city / payment / paid status
    m = claimer.search(r"category[:\s]+([A-Za-z]+)")
    if m:
        claim("category", m.group(1).title(), 0.92, (m.start(), m.end()),
              rule_id="category.labelled", declared=True)
    if row["category"] is None:
        rem = claimer.remaining()
        for cat in CATEGORIES:
            mm = re.search(r"\b" + re.escape(cat) + r"\b", rem, re.I)
            if mm:
                claim("category", cat.title(), 0.7, (mm.start(), mm.end()))
                break
    rem = claimer.remaining()
    for city in CITIES:
        mm = re.search(r"\b" + re.escape(city) + r"\b", rem, re.I)
        if mm:
            claim("city", city, 0.85, (mm.start(), mm.end()))
            break
    for method in PAYMENT_METHODS:
        mm = re.search(r"\b" + re.escape(method) + r"\b", text, re.I)
        if mm:
            row["payment_method"] = method
            conf["payment_method"] = 0.85
            meta["payment_method"] = {
                "extraction_confidence": 0.85, "validation_confidence": None,
                "contextual_confidence": None,
                "reason": "payment method named in the entry",
                "provenance": mm.group(0),
                "span_start": int(mm.start()), "span_end": int(mm.end()),
                "status": "extracted"}
            break
    low_text = text.lower()
    if re.search(r"\bunpaid\b", low_text):
        row["paid_status"] = "unpaid"
        conf["paid_status"] = 0.9
        meta["paid_status"] = {
            "extraction_confidence": 0.9, "validation_confidence": None,
            "contextual_confidence": None,
            "reason": "the word 'unpaid' appears in the entry",
            "provenance": text[low_text.find("unpaid"):
                               low_text.find("unpaid") + 6],
            "span_start": (low_text.find("unpaid")
                           if low_text.find("unpaid") >= 0 else None),
            "span_end": (low_text.find("unpaid") + 6
                         if low_text.find("unpaid") >= 0 else None),
            "status": "extracted"}
    elif re.search(r"\bpaid\b", low_text):
        row["paid_status"] = "paid"
        conf["paid_status"] = 0.85
        meta["paid_status"] = {
            "extraction_confidence": 0.85, "validation_confidence": None,
            "contextual_confidence": None,
            "reason": "the word 'paid' appears in the entry",
            "provenance": text[low_text.find("paid"):
                               low_text.find("paid") + 4],
            "span_start": (low_text.find("paid")
                           if low_text.find("paid") >= 0 else None),
            "span_end": (low_text.find("paid") + 4
                         if low_text.find("paid") >= 0 else None),
            "status": "extracted"}

    # ---- 10. segment fallback for pipe / dash separated entries
    if row["person_name"] is None or row["product"] is None:
        for seg in re.split(r"\||—|–|\s+-\s+|,", text):
            seg = seg.strip(" ,;")
            if not seg or len(seg) > 45:
                continue
            t, c = detect_type(seg)
            if t == "person_name" and row["person_name"] is None and c >= 0.7:
                row["person_name"] = seg.title()
                conf["person_name"] = 0.62
                meta["person_name"] = {
                    "extraction_confidence": 0.62,
                    "validation_confidence": None,
                    "contextual_confidence": None,
                    "reason": "name-shaped segment in a separated entry",
                    "provenance": seg,
                    "span_start": (text.find(seg)
                                   if text.find(seg) >= 0 else None),
                    "span_end": (text.find(seg) + len(seg)
                                 if text.find(seg) >= 0 else None),
                    "status": "extracted"}
            elif (row["product"] is None and t == "text" and c <= 0.5
                  and re.fullmatch(r"[A-Z][a-z]+(?:\s+[A-Za-z]+){1,3}", seg)
                  and seg.lower() not in [x.lower() for x in CITIES + CATEGORIES]):
                row["product"] = _clean_product(seg)
                conf["product"] = 0.58
                meta["product"] = {
                    "extraction_confidence": 0.58,
                    "validation_confidence": None,
                    "contextual_confidence": None,
                    "reason": "unclaimed capitalised segment — assumed to "
                              "be the product (please confirm)",
                    "provenance": seg,
                    "span_start": (text.find(seg)
                                   if text.find(seg) >= 0 else None),
                    "span_end": (text.find(seg) + len(seg)
                                 if text.find(seg) >= 0 else None),
                    "status": "extracted"}

    # ---- v1.1: validation + contextual confidence for every field found
    # ---- Phase 1: provenance defaults for hand-built meta records, then
    # feature-derived heuristic confidence (replaces bare detector
    # constants as the reported confidence; prior kept as a feature).
    for f, mrec in meta.items():
        mrec.setdefault("rule_id", f"{f}.pattern")
        if "provenance_class" not in mrec:
            mrec["provenance_class"] = _classify_provenance(
                f, row.get(f), mrec.get("provenance", ""),
                mrec.get("status", "extracted"))
        mrec["validation_confidence"] = round(
            _validation_confidence(f, row.get(f), reference_date), 2)
        mrec["contextual_confidence"] = round(
            _contextual_confidence(f, row), 2)
        prov = mrec.get("provenance") or ""
        ambiguity = text.lower().count(prov.lower()) if prov else 1
        score, feats = _heuristic_confidence(
            mrec["extraction_confidence"], mrec["validation_confidence"],
            mrec["contextual_confidence"], mrec["provenance_class"],
            ambiguity)
        mrec["confidence"] = score
        mrec["confidence_tier"] = _confidence_tier(score)
        mrec["confidence_features"] = feats
        mrec["confidence_basis"] = "heuristic (uncalibrated)"
        conf[f] = score

    row["entry_no"] = entry_no
    row["raw_text"] = text
    row["source_type"] = classify_source(row, text)
    present = [conf[k] for k in conf]
    row["avg_confidence"] = round(sum(present) / len(present), 2) if present else 0.0
    row["low_confidence_fields"] = ", ".join(
        k for k, v in conf.items() if v < 0.8)
    row["pattern_conflicts"] = pattern_conflicts
    for c in pattern_conflicts:
        if c["field"] in meta:
            meta[c["field"]]["pattern_conflict"] = c
    return row, conf, meta


def _validation_confidence(field_name, value, reference_date=None):
    """Does the VALUE itself pass format/range checks? (Independent of how
    it was extracted.)"""
    if value is None:
        return 0.0
    reference_date = reference_date or date.today()
    if field_name == "date":
        d = _try_parse_date(value)
        if d is None:
            return 0.2
        if d > reference_date or d.year < 2000:
            return 0.4
        return 0.95
    if field_name == "phone":
        return 0.97 if re.fullmatch(r"\+?8801[3-9]\d{8}|01[3-9]\d{8}",
                                    str(value)) else 0.45
    if field_name == "email":
        return 0.97 if re.fullmatch(BUILTIN_PATTERNS["email"]["regex"],
                                     str(value), re.I) else 0.3
    if field_name in ("amount", "unit_price"):
        return 0.95 if _parse_number(value) and float(value) > 0 else 0.2
    if field_name == "quantity":
        return 0.95 if _parse_number(value) and float(value) > 0 else 0.2
    if field_name == "percent":
        return 0.9 if _parse_number(value) is not None \
            and 0 <= float(value) <= 100 else 0.4
    if field_name == "order_id":
        return 0.9 if re.fullmatch(r"[A-Za-z]{1,3}-?\d{2,}", str(value)) else 0.5
    return 0.85


def _contextual_confidence(field_name, row):
    """Does the value make sense NEXT TO the other fields of this record?"""
    q, u, a = row.get("quantity"), row.get("unit_price"), row.get("amount")
    if field_name in ("quantity", "unit_price", "amount") \
            and None not in (q, u, a):
        expected = float(q) * float(u)
        return 0.95 if abs(expected - float(a)) <= max(1.0, 0.01 * float(a)) \
            else 0.35
    if field_name == "amount" and q is not None and u is None:
        return 0.8
    if field_name == "product":
        return 0.85 if row.get("quantity") is not None else 0.65
    if field_name == "person_name":
        return 0.85 if (row.get("phone") or row.get("amount")) else 0.6
    return 0.8


def parse_entry(text, custom_patterns=None, entry_no=1, reference_date=None):
    """Back-compatible wrapper: returns (row_dict, confidences_dict)."""
    row, conf, _meta = _parse_entry_full(
        text, custom_patterns=custom_patterns, entry_no=entry_no,
        reference_date=reference_date)
    return row, conf


def parse_text_detailed(text, custom_patterns=None, reference_date=None):
    """Parse a whole messy text block.
    Returns (DataFrame, confidences list, field_meta list) — one meta dict
    per record, keyed by field, with triple confidence + reason +
    provenance + status (see _parse_entry_full)."""
    entries = split_into_records(text)
    rows, confs, metas = [], [], []
    for i, entry in enumerate(entries, start=1):
        r, c, m = _parse_entry_full(entry, custom_patterns=custom_patterns,
                                    entry_no=i, reference_date=reference_date)
        rows.append(r)
        confs.append(c)
        metas.append(m)
    cols = ["entry_no"] + FIELD_COLUMNS + [
        "source_type", "invalid_date_raw", "invalid_email_raw",
        "avg_confidence", "low_confidence_fields", "raw_text"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    return df, confs, metas


def parse_text(text, custom_patterns=None, reference_date=None):
    """Parse a whole messy text block. Returns (DataFrame, confidences list)."""
    df, confs, _metas = parse_text_detailed(
        text, custom_patterns=custom_patterns, reference_date=reference_date)
    return df, confs


# --------------------------------------------------------------------------
# Discrepancies
# --------------------------------------------------------------------------

def _is_missing(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() == ""


# Discrepancy rules (Phase 1): every issue carries rule_id + state.
#   confirmed - the admitted (non-inferred) record itself proves it:
#               arithmetic mismatch, invalid value/date/email,
#               duplicated ID, missing required field, totals gap.
#   potential - unusual but possibly legitimate (outlier, future date),
#               OR a would-be confirmed rule whose inputs include an
#               INFERRED cell: inferred values cannot confirm an error.
DISCREPANCY_RULES = {
    "DISC-01": ("duplicate", "confirmed",
                "same order_id, or same person/date/amount/product"),
    "DISC-02": ("missing_field", "confirmed",
                "required field absent from the record"),
    "DISC-03": ("invalid_date", "confirmed",
                "date-like text is not a valid calendar date"),
    "DISC-04": ("date_out_of_range", "potential",
                "valid date in future / before 2000; may be scheduled"),
    "DISC-05": ("invalid_email", "confirmed",
                "email-like text fails format validation"),
    "DISC-06": ("amount_mismatch", "confirmed",
                "quantity x unit_price != amount beyond tolerance"),
    "DISC-07": ("invalid_value", "confirmed",
                "amount or quantity zero/negative"),
    "DISC-08": ("outlier_amount", "potential",
                "amount outside IQR fence; may be a genuine large sale"),
    "DISC-09": ("totals_mismatch", "confirmed",
                "sum(qty x unit) != sum(amount) over fully-priced rows"),
}
_RULE_BY_TYPE = {v[0]: (k, v[1]) for k, v in DISCREPANCY_RULES.items()}


def _inferred_fields(metas, df, entry_no):
    if not metas or df is None or "entry_no" not in df.columns:
        return set()
    pos = [i for i, e in enumerate(df["entry_no"]) if int(e) == int(entry_no)]
    if not pos or pos[0] >= len(metas):
        return set()
    return {f for f, m in (metas[pos[0]] or {}).items()
            if m.get("provenance_class") == "inferred"
            or m.get("status") == "inferred"}


def find_discrepancies(df, required_fields=None, today=None, metas=None):
    """Return (list_of_issue_dicts, summary_counts_dict). Each issue:
    entry_no, type, rule_id, state (confirmed/potential), severity,
    detail. With metas supplied, rules depending on inferred cells are
    downgraded to potential."""
    required_fields = required_fields or REQUIRED_FIELDS
    today = today or date.today()
    issues = []

    def add(entry_no, itype, severity, detail, depends_on=()):
        rule_id, state = _RULE_BY_TYPE.get(itype, ("DISC-00", "potential"))
        if state == "confirmed" and depends_on and entry_no:
            bad = _inferred_fields(metas, df, entry_no) & set(depends_on)
            if bad:
                state = "potential"
                detail += (f" [downgraded: depends on inferred "
                           f"{', '.join(sorted(bad))}]")
        issues.append({"entry_no": entry_no, "type": itype,
                       "rule_id": rule_id, "state": state,
                       "severity": severity, "detail": detail})

    if df is None or len(df) == 0:
        return issues, {}

    # duplicates: same order_id, or same (name, date, amount, product)
    if "order_id" in df.columns:
        seen = {}
        for _, r in df.iterrows():
            oid = r.get("order_id")
            if not _is_missing(oid):
                if oid in seen:
                    add(int(r["entry_no"]), "duplicate", "High",
                        f"Order ID {oid} also appears in entry {seen[oid]}")
                else:
                    seen[oid] = int(r["entry_no"])
    seen_combo = {}
    for _, r in df.iterrows():
        combo = tuple(str(r.get(k)) for k in ("person_name", "date", "amount", "product"))
        if all(not _is_missing(r.get(k)) for k in ("person_name", "amount")):
            if combo in seen_combo and (
                    _is_missing(r.get("order_id"))):
                add(int(r["entry_no"]), "duplicate", "High",
                    f"Same person/date/amount/product as entry {seen_combo[combo]}")
            seen_combo.setdefault(combo, int(r["entry_no"]))

    for _, r in df.iterrows():
        eno = int(r["entry_no"])
        # missing required fields
        for f in required_fields:
            if f in df.columns and _is_missing(r.get(f)):
                add(eno, "missing_field", "Medium", f"Missing required field: {f}")
        # invalid / implausible dates
        if "invalid_date_raw" in df.columns and not _is_missing(r.get("invalid_date_raw")):
            add(eno, "invalid_date", "High",
                f"Date-like value '{r['invalid_date_raw']}' is not a valid calendar date")
        d = _try_parse_date(r.get("date")) if not _is_missing(r.get("date")) else None
        if d is not None:
            if d > today:
                add(eno, "date_out_of_range", "High",
                    f"Date {d.isoformat()} is in the future (today is {today.isoformat()})")
            elif d.year < 2000:
                add(eno, "date_out_of_range", "Medium",
                    f"Date {d.isoformat()} is before year 2000 — implausible")
        if "invalid_email_raw" in df.columns and not _is_missing(r.get("invalid_email_raw")):
            add(eno, "invalid_email", "Medium",
                f"'{r['invalid_email_raw']}' looks like an email but is not valid")
        # qty * unit_price != amount
        q, u, a = r.get("quantity"), r.get("unit_price"), r.get("amount")
        if not _is_missing(q) and not _is_missing(u) and not _is_missing(a):
            expected = float(q) * float(u)
            if abs(expected - float(a)) > max(1.0, 0.01 * float(a)):
                add(eno, "amount_mismatch", "High",
                    f"qty {int(q)} x unit {float(u):,.0f} = {expected:,.0f}, "
                    f"but amount recorded is {float(a):,.0f} "
                    f"(difference {abs(expected - float(a)):,.0f})",
                    depends_on=("quantity", "unit_price", "amount"))
        # zero / negative values
        if not _is_missing(a) and float(a) <= 0:
            add(eno, "invalid_value", "High", f"Amount is {float(a):,.0f} (zero or negative)")
        if not _is_missing(q) and float(q) <= 0:
            add(eno, "invalid_value", "High", f"Quantity is {q} (zero or negative)")

    # outlier amounts (IQR)
    amounts = pd.to_numeric(df["amount"], errors="coerce").dropna() \
        if "amount" in df.columns else pd.Series(dtype=float)
    if len(amounts) >= 4:
        q1, q3 = amounts.quantile(0.25), amounts.quantile(0.75)
        iqr = q3 - q1
        if iqr > 0:
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            for idx, v in amounts.items():
                if v < lo or v > hi:
                    add(int(df.loc[idx, "entry_no"]), "outlier_amount", "Medium",
                        f"Amount {v:,.0f} is an outlier (plausible range "
                        f"{lo:,.0f} to {hi:,.0f} by IQR)")

    # totals reconciliation across rows that have qty, unit_price and amount
    sub = df.dropna(subset=["quantity", "unit_price", "amount"]) \
        if all(c in df.columns for c in ("quantity", "unit_price", "amount")) else pd.DataFrame()
    if len(sub) >= 2:
        expected_total = (sub["quantity"].astype(float) *
                          sub["unit_price"].astype(float)).sum()
        actual_total = sub["amount"].astype(float).sum()
        if abs(expected_total - actual_total) > max(1.0, 0.005 * actual_total):
            _any_inferred = any(
                _inferred_fields(metas, df, int(e)) &
                {"quantity", "unit_price", "amount"}
                for e in sub["entry_no"]) if metas else False
            add(0, "totals_mismatch", "High",
                f"Across {len(sub)} fully-priced entries: qty x unit price totals "
                f"{expected_total:,.0f} but recorded amounts total {actual_total:,.0f} "
                f"(difference {abs(expected_total - actual_total):,.0f})"
                + (" [downgraded: inferred inputs present]"
                   if _any_inferred else ""))
            if _any_inferred:
                issues[-1]["state"] = "potential"

    summary = {}
    for i in issues:
        summary[i["type"]] = summary.get(i["type"], 0) + 1
    summary["total"] = len(issues)
    return issues, summary


# --------------------------------------------------------------------------
# v1.1: discrepancy investigations + natural-language filter (rule-based)
# --------------------------------------------------------------------------

# Confirmed error = the record itself proves it (arithmetic, invalid
# value, duplicated ID). Potential anomaly = unusual, but might be
# legitimate — a human must review it. Never call an anomaly fraud.
_CONFIRMED_TYPES = {"amount_mismatch", "invalid_date", "duplicate",
                    "invalid_value", "invalid_email", "missing_field",
                    "totals_mismatch"}
_ANOMALY_TYPES = {"outlier_amount", "date_out_of_range"}

_SUGGESTED_CHECKS = {
    "amount_mismatch": [
        "Check whether the unit price was entered incorrectly.",
        "Check whether additional charges (delivery, tax) were omitted "
        "from the calculated total.",
        "Verify the amount against the original transaction record."],
    "duplicate": [
        "Compare both entries field by field — are they the same sale "
        "recorded twice, or two genuinely separate sales?",
        "Check the source documents for both entries before deleting "
        "either one."],
    "invalid_date": [
        "Check the original record for the intended date (day/month may "
        "be swapped or mistyped).",
        "Correct the date in the source and re-run the organiser."],
    "date_out_of_range": [
        "Confirm whether this future/implausible date is a typo.",
        "If the date is genuinely scheduled (pre-order, booking), keep "
        "it and mark the entry as reviewed."],
    "missing_field": [
        "Go back to the source entry and recover the missing value.",
        "If the value genuinely does not exist, note why instead of "
        "inventing one."],
    "outlier_amount": [
        "Verify the amount against the source — a genuine large purchase "
        "is possible.",
        "Check for an extra zero or a misplaced decimal point."],
    "totals_mismatch": [
        "Review the amount_mismatch entries first — they usually explain "
        "the totals gap.",
        "Re-add the fully-priced entries by hand to confirm which side "
        "of the total is wrong."],
    "invalid_value": [
        "Check the source entry — zero/negative values are usually "
        "typing errors or refunds recorded in the wrong column."],
    "invalid_email": [
        "Check the address against the customer's own message or form.",
        "Look for a missing domain ending (e.g. '.com') or a swapped "
        "character."],
}


def investigation_status(issue_type, state=None):
    """Confirmed = admitted record proves it (see DISCREPANCY_RULES);
    potential = review. state from find_discrepancies wins when given
    (inferred-input downgrades included)."""
    if state == "confirmed":
        return "Confirmed error"
    if state == "potential":
        return "Potential anomaly — review"
    if issue_type in _CONFIRMED_TYPES:
        return "Confirmed error"
    return "Potential anomaly — review"


def build_investigations(df, issues):
    """Turn flat discrepancy dicts into structured investigation panels:
    status (confirmed vs anomaly), recorded vs calculated values +
    difference where applicable, evidence fields from the record, and
    concrete suggested checks."""
    by_entry = {}
    if df is not None and len(df) and "entry_no" in df.columns:
        for _, r in df.iterrows():
            by_entry[int(r["entry_no"])] = r
    out = []
    for iss in issues:
        eno = int(iss.get("entry_no") or 0)
        itype = iss.get("type", "")
        rec = by_entry.get(eno)
        inv = {
            "entry_no": eno, "type": itype,
            "severity": iss.get("severity", ""),
            "status": investigation_status(itype, iss.get("state")),
            "rule_id": iss.get("rule_id"), "state": iss.get("state"),
            "detail": iss.get("detail", ""),
            "recorded": None, "calculated": None, "difference": None,
            "evidence": {},
            "suggested_checks": _SUGGESTED_CHECKS.get(
                itype, ["Verify this entry against its original source."]),
        }
        if rec is not None:
            for f in ("person_name", "date", "product", "quantity",
                      "unit_price", "amount", "order_id", "phone"):
                v = rec.get(f)
                if not _is_missing(v):
                    inv["evidence"][f] = v
        if itype == "amount_mismatch" and rec is not None:
            q, u, a = rec.get("quantity"), rec.get("unit_price"), rec.get("amount")
            if None not in (q, u, a):
                inv["recorded"] = float(a)
                inv["calculated"] = float(q) * float(u)
                inv["difference"] = abs(inv["calculated"] - inv["recorded"])
        if itype == "totals_mismatch" and df is not None and len(df):
            sub = df.dropna(subset=["quantity", "unit_price", "amount"])
            if len(sub):
                inv["calculated"] = float(
                    (sub["quantity"].astype(float) *
                     sub["unit_price"].astype(float)).sum())
                inv["recorded"] = float(sub["amount"].astype(float).sum())
                inv["difference"] = abs(inv["calculated"] - inv["recorded"])
        out.append(inv)
    return out


_MONTHS = {name.lower(): i for i, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}


def _nl_amount(s):
    s = s.replace(",", "").strip().lower()
    if s.endswith("k"):
        return float(s[:-1]) * 1000
    return float(s)


def parse_nl_filter(df, query):
    """Simple RULE-BASED filter over the organised table (no AI).
    Understands: 'above/over/more than X', 'below/under/less than X'
    (amount), 'in/from/during <Month>', 'involving <name>',
    'product <words>'. Returns (filtered_df, applied_descriptions,
    error_message_or_None). If nothing is understood, error is set and
    the full df is returned — it never guesses."""
    if df is None:
        return df, [], "No data to filter yet."
    q = (query or "").strip()
    if not q:
        return df, [], None
    out = df.copy()
    applied = []
    low = q.lower()

    m = re.search(r"(?:above|over|more than|greater than)\s*([\d,]+(?:\.\d+)?\s*k?)", low)
    if m and "amount" in out.columns:
        try:
            thr = _nl_amount(m.group(1))
            out = out[pd.to_numeric(out["amount"], errors="coerce") > thr]
            applied.append(f"amount above {thr:,.0f}")
        except ValueError:
            pass
    m = re.search(r"(?:below|under|less than)\s*([\d,]+(?:\.\d+)?\s*k?)", low)
    if m and "amount" in out.columns:
        try:
            thr = _nl_amount(m.group(1))
            out = out[pd.to_numeric(out["amount"], errors="coerce") < thr]
            applied.append(f"amount below {thr:,.0f}")
        except ValueError:
            pass
    m = re.search(r"(?:in|from|during)\s+(" + "|".join(_MONTHS) + r")\b", low)
    if m and "date" in out.columns:
        month_no = _MONTHS[m.group(1)]
        dts = pd.to_datetime(out["date"], errors="coerce")
        out = out[dts.dt.month == month_no]
        applied.append(f"dated in {m.group(1).title()}")
    m = re.search(r"involving\s+([a-z][a-z .]*?)(?=\s+(?:and|with|above|below|"
                  r"over|under|in|from|during|product)\b|$)", low)
    if m and "person_name" in out.columns:
        name = m.group(1).strip()
        if name:
            out = out[out["person_name"].astype(str).str.lower()
                      .str.contains(re.escape(name), na=False)]
            applied.append(f"involving {name.title()}")
    m = re.search(r"product\s+([a-z][a-z ]*?)(?=\s+(?:and|with|above|below|"
                  r"over|under|in|from|during|involving)\b|$)", low)
    if m and "product" in out.columns:
        prod = m.group(1).strip()
        if prod:
            out = out[out["product"].astype(str).str.lower()
                      .str.contains(re.escape(prod), na=False)]
            applied.append(f"product containing '{prod}'")
    if not applied:
        return df, [], ("I couldn't understand that filter. I understand "
                        "phrases like 'above 5000', 'below 2000', "
                        "'in December', 'involving Rahim', 'product mouse' "
                        "— nothing was applied, no guessing.")
    return out, applied, None


# --------------------------------------------------------------------------
# KPIs + data-quality audit
# --------------------------------------------------------------------------

KPI_REGISTRY = {
    "total_amount": {
        "formula": "sum(amount) over admitted cells",
        "denominator": "records with admitted amount",
        "excluded": "inferred amounts; missing amounts"},
    "avg_amount": {
        "formula": "mean(amount) over admitted cells",
        "denominator": "records with admitted amount",
        "excluded": "inferred amounts; missing amounts"},
    "total_quantity": {
        "formula": "sum(quantity) over admitted cells",
        "denominator": "records with admitted quantity",
        "excluded": "inferred quantities (number words); missing"},
    "record_count": {
        "formula": "count(records)",
        "denominator": "all records",
        "excluded": "none"},
}


def _admitted_mask(df, metas, field_name):
    """Boolean Series: cell present AND provenance admitted (not
    inferred). Without metas, presence only (legacy behaviour)."""
    present = _filled_mask(df[field_name]) if field_name in df.columns \
        else pd.Series(False, index=df.index)
    if not metas:
        return present
    keep = []
    for pos in range(len(df)):
        meta = (metas[pos] if pos < len(metas) else {}) or {}
        m = meta.get(field_name) or {}
        keep.append(m.get("provenance_class", "extracted")
                    in ADMITTED_CLASSES)
    return present & pd.Series(keep, index=df.index)


def compute_kpis(df, metas=None, issues=None):
    """KPIs computed only from fields that actually exist. With metas,
    inferred cells are excluded from amount/quantity KPIs and coverage
    + open-discrepancy range are reported (see KPI_REGISTRY)."""
    kpis = {"record_count": int(len(df)) if df is not None else 0}
    if df is None or len(df) == 0:
        return kpis
    if metas is not None and "amount" in df.columns:
        admitted = _admitted_mask(df, metas, "amount")
        present = _filled_mask(df["amount"])
        kpis["amount_coverage"] = {
            "admitted": int(admitted.sum()), "present": int(present.sum()),
            "records": int(len(df)),
            "excluded_inferred": int((present & ~admitted).sum())}
        # Range over open discrepancies: substitute calculated
        # qty x unit for amount_mismatch rows; drop duplicate-flagged
        # amounts at the low end. Base = admitted total.
        if issues:
            amt = pd.to_numeric(df["amount"], errors="coerce")
            base = float(amt[admitted].sum())
            low = high = base
            by_entry = {int(e): i for i, e in enumerate(df["entry_no"])}
            for iss in issues:
                pos = by_entry.get(int(iss.get("entry_no") or 0))
                if pos is None:
                    continue
                if iss["type"] == "amount_mismatch":
                    q, u = df.iloc[pos].get("quantity"), \
                        df.iloc[pos].get("unit_price")
                    if not _is_missing(q) and not _is_missing(u) \
                            and admitted.iloc[pos]:
                        delta = float(q) * float(u) - float(amt.iloc[pos])
                        low += min(0.0, delta)
                        high += max(0.0, delta)
                elif iss["type"] == "duplicate" and admitted.iloc[pos]:
                    low -= float(amt.iloc[pos])
            kpis["total_amount_range"] = [round(low, 2), round(high, 2)]
    if metas is not None:
        df = df.copy()
        for f in ("amount", "quantity", "unit_price"):
            if f in df.columns:
                df.loc[~_admitted_mask(df, metas, f)
                       & _filled_mask(df[f]), f] = None
    if "amount" in df.columns:
        amt = pd.to_numeric(df["amount"], errors="coerce").dropna()
        if len(amt):
            kpis["total_amount"] = float(amt.sum())
            kpis["avg_amount"] = float(amt.mean())
            kpis["max_amount"] = float(amt.max())
            kpis["min_amount"] = float(amt.min())
            kpis["amount_count"] = int(len(amt))
    if "quantity" in df.columns:
        q = pd.to_numeric(df["quantity"], errors="coerce").dropna()
        if len(q):
            kpis["total_quantity"] = float(q.sum())
    for col, key in (("product", "top_product"), ("category", "top_category"),
                     ("person_name", "top_person"), ("city", "top_city")):
        if col in df.columns:
            vc = df[col].dropna()
            vc = vc[vc.astype(str).str.strip() != ""]
            if len(vc):
                kpis[key] = str(vc.value_counts().idxmax())
                kpis[key + "_count"] = int(vc.value_counts().max())
    if "amount" in df.columns and "date" in df.columns:
        tmp = df.copy()
        tmp["amount_n"] = pd.to_numeric(tmp["amount"], errors="coerce")
        tmp["date_p"] = pd.to_datetime(tmp["date"], errors="coerce")
        tmp = tmp.dropna(subset=["amount_n", "date_p"])
        if len(tmp):
            by_month = tmp.groupby(tmp["date_p"].dt.strftime("%Y-%m"))["amount_n"].sum()
            kpis["amount_by_month"] = {k: float(v) for k, v in by_month.items()}
            by_date = tmp.groupby(tmp["date_p"].dt.strftime("%Y-%m-%d"))["amount_n"].sum()
            kpis["amount_by_date"] = {k: float(v) for k, v in by_date.items()}
    for col, key in (("category", "amount_by_category"),
                     ("product", "amount_by_product"),
                     ("person_name", "amount_by_person")):
        if "amount" in df.columns and col in df.columns:
            tmp = df.copy()
            tmp["amount_n"] = pd.to_numeric(tmp["amount"], errors="coerce")
            tmp = tmp.dropna(subset=["amount_n"])
            tmp = tmp[tmp[col].notna() & (tmp[col].astype(str).str.strip() != "")]
            if len(tmp):
                g = tmp.groupby(col)["amount_n"].sum().sort_values(ascending=False)
                kpis[key] = {str(k): float(v) for k, v in g.items()}
    return kpis


def data_quality_audit(df, confs=None):
    """Completeness, confidence and issue overview."""
    audit = {"record_count": int(len(df)) if df is not None else 0}
    if df is None or len(df) == 0:
        return audit
    completeness = {}
    for c in FIELD_COLUMNS:
        if c in df.columns:
            filled = df[c].notna() & (df[c].astype(str).str.strip() != "")
            completeness[c] = round(100.0 * float(filled.mean()), 1)
    audit["completeness_pct"] = completeness
    audit["avg_confidence"] = round(float(df["avg_confidence"].mean()), 2) \
        if "avg_confidence" in df.columns else None
    low = df[df["low_confidence_fields"].astype(str).str.strip() != ""] \
        if "low_confidence_fields" in df.columns else df.iloc[0:0]
    audit["entries_with_low_confidence"] = int(len(low))
    audit["detected_types"] = [c for c, p in completeness.items() if p > 0]
    return audit


# --------------------------------------------------------------------------
# v1.2: data-quality dimensions, quality rules, conversational Q&A
# --------------------------------------------------------------------------
# Every score below is computed from the organised table and the actual
# discrepancy checks — nothing is hardcoded. Definitions (also shown in
# the UI):
#   Completeness = filled cells / all tracked-field cells, %
#   Consistency  = % of records with NO cross-field failure (arithmetic
#                  mismatch, invalid/out-of-range date, invalid value)
#   Uniqueness   = % of records that are not part of any duplicate group
#   Validity     = % of extracted values passing format/range validation
#   Overall      = mean of the four dimensions

_CONSISTENCY_TYPES = {"amount_mismatch", "invalid_date", "date_out_of_range",
                      "invalid_value", "invalid_email"}

# Which field each issue type is counted against (top-affected-fields table)
_ISSUE_FIELD = {
    "amount_mismatch": "amount", "totals_mismatch": "amount",
    "outlier_amount": "amount", "invalid_value": "amount",
    "invalid_date": "date", "date_out_of_range": "date",
    "invalid_email": "email", "duplicate": "order_id",
}


def _filled_mask(series):
    return series.notna() & (series.astype(str).str.strip() != "")


def _duplicate_group_entries(df):
    """Entry numbers that belong to ANY duplicate group — both the copy
    and the record it copies (same order_id group of size > 1, or same
    person/date/amount/product combo group of size > 1)."""
    members = set()
    if df is None or len(df) == 0 or "entry_no" not in df.columns:
        return members
    groups = []
    if "order_id" in df.columns:
        g = df[df["order_id"].notna()
               & (df["order_id"].astype(str).str.strip() != "")]
        groups += [set(grp["entry_no"].astype(int))
                   for _, grp in g.groupby(g["order_id"].astype(str))
                   if len(grp) > 1]
    cols = [c for c in ("person_name", "date", "amount", "product")
            if c in df.columns]
    if "person_name" in cols and "amount" in cols:
        g = df[df["person_name"].notna() & df["amount"].notna()]
        if len(g):
            key = g[cols].fillna("").astype(str).agg("|".join, axis=1)
            groups += [set(grp["entry_no"].astype(int))
                       for _, grp in g.groupby(key) if len(grp) > 1]
    for grp in groups:
        members |= grp
    return members


def _field_valid(value, field_name, reference_date=None):
    """One extracted value passes format/range validation?"""
    return _validation_confidence(field_name, value, reference_date) >= 0.8


def quality_rules(df, issues=None, today=None):
    """Every engine check as a rule row. Failed counts come from the
    actual discrepancy run (or from direct value validation for the
    phone/positivity rules), never from constants."""
    if issues is None:
        issues, _s = find_discrepancies(df, today=today)
    n = int(len(df)) if df is not None else 0
    counts = {}
    for i in issues:
        counts[i["type"]] = counts.get(i["type"], 0) + 1

    def missing_count(f):
        if df is None or f not in df.columns:
            return 0
        return int((~_filled_mask(df[f])).sum())

    def present_count(f):
        if df is None or f not in df.columns:
            return 0
        return int(_filled_mask(df[f]).sum())

    def invalid_present_count(f):
        if df is None or f not in df.columns:
            return 0
        vals = df.loc[_filled_mask(df[f]), f]
        return int(sum(0 if _field_valid(v, f, today) else 1 for v in vals))

    def nonpositive_count(f):
        if df is None or f not in df.columns:
            return 0
        vals = pd.to_numeric(df.loc[_filled_mask(df[f]), f], errors="coerce")
        return int((vals <= 0).sum())

    fully_priced = 0
    if df is not None and all(c in df.columns for c in
                              ("quantity", "unit_price", "amount")):
        fully_priced = int(df.dropna(
            subset=["quantity", "unit_price", "amount"]).shape[0])
    dated = present_count("date") + counts.get("invalid_date", 0)
    emailed = present_count("email") + counts.get("invalid_email", 0)

    raw = [
        # name, dimension, severity, checked, failed
        ("Required field present: person_name", "Completeness", "Medium",
         n, missing_count("person_name")),
        ("Required field present: amount", "Completeness", "Medium",
         n, missing_count("amount")),
        ("Required field present: phone", "Completeness", "Medium",
         n, missing_count("phone")),
        ("No duplicate records (same order ID or same "
         "person/date/amount/product)", "Uniqueness", "High",
         n, counts.get("duplicate", 0)),
        ("Quantity x unit price equals the recorded amount",
         "Consistency", "High", fully_priced, counts.get("amount_mismatch", 0)),
        ("Fully-priced totals reconcile across the dataset",
         "Consistency", "High", fully_priced, counts.get("totals_mismatch", 0)),
        ("Date is a valid calendar date", "Validity", "High",
         dated, counts.get("invalid_date", 0)),
        ("Date is in a plausible range (not in the future, not before 2000)",
         "Consistency", "High", present_count("date"),
         counts.get("date_out_of_range", 0)),
        ("Email address format is valid", "Validity", "Medium",
         emailed, counts.get("invalid_email", 0)),
        ("Phone number matches the BD mobile format", "Validity", "Medium",
         present_count("phone"), invalid_present_count("phone")),
        ("Amount is a positive number", "Validity", "High",
         present_count("amount"), nonpositive_count("amount")),
        ("Quantity is a positive number", "Validity", "High",
         present_count("quantity"), nonpositive_count("quantity")),
        ("Amount is within the plausible range (no IQR outliers)",
         "Consistency", "Medium", present_count("amount"),
         counts.get("outlier_amount", 0)),
    ]
    rules = []
    for name, dim, sev, checked, failed in raw:
        checked, failed = int(checked), int(failed)
        if checked <= 0:
            rate, status = None, "Not applicable"
        else:
            rate = round(100.0 * (checked - failed) / checked, 1)
            status = "Passing" if failed == 0 else "Failing"
        rules.append({"rule": name, "dimension": dim, "severity": sev,
                      "checked": checked, "failed": failed,
                      "pass_rate": rate, "status": status})
    return rules


def dq_dimensions(df, issues=None, today=None):
    """DQ dimension scores + checks summary + incidents + per-field
    quality + top affected fields. All computed, definitions above."""
    out = {"completeness": None, "consistency": None, "uniqueness": None,
           "validity": None, "overall": None, "checks_total": 0,
           "checks_passing": 0, "checks_failing": 0,
           "incidents_by_severity": {"Critical": 0, "High": 0,
                                     "Medium": 0, "Low": 0},
           "per_field": [], "top_affected_fields": [], "rules": []}
    if df is None or len(df) == 0:
        return out
    if issues is None:
        issues, _s = find_discrepancies(df, today=today)
    n = int(len(df))
    fields = [c for c in FIELD_COLUMNS if c in df.columns]

    # Completeness: filled / all tracked-field cells
    total_cells = n * len(fields)
    filled_cells = int(sum(_filled_mask(df[c]).sum() for c in fields))
    completeness = round(100.0 * filled_cells / total_cells, 1) \
        if total_cells else None

    # Consistency: records untouched by a cross-field failure
    bad_records = {int(i["entry_no"]) for i in issues
                   if i["type"] in _CONSISTENCY_TYPES and i.get("entry_no")}
    consistency = round(100.0 * (n - len(bad_records & set(
        df["entry_no"].astype(int)))) / n, 1)

    # Uniqueness: records outside every duplicate group
    dup_members = _duplicate_group_entries(df)
    uniqueness = round(100.0 * (n - len(dup_members)) / n, 1)

    # Validity + per-field table
    per_field, valid_ok, valid_total = [], 0, 0
    affected = {}
    for i in issues:
        if i["type"] == "missing_field":
            m = re.search(r"Missing required field: (\w+)", i.get("detail", ""))
            f = m.group(1) if m else "unknown"
        else:
            f = _ISSUE_FIELD.get(i["type"], "unknown")
        slot = affected.setdefault(f, {"issues": 0, "entries": set()})
        slot["issues"] += 1
        if i.get("entry_no"):
            slot["entries"].add(int(i["entry_no"]))
    for c in fields:
        mask = _filled_mask(df[c])
        filled = int(mask.sum())
        vals = df.loc[mask, c]
        ok = int(sum(1 for v in vals if _field_valid(v, c, today)))
        valid_ok += ok
        valid_total += filled
        distinct = int(vals.astype(str).nunique()) if filled else 0
        per_field.append({
            "field": c,
            "completeness_pct": round(100.0 * filled / n, 1),
            "validity_pct": round(100.0 * ok / filled, 1) if filled else None,
            "uniqueness_pct": round(100.0 * distinct / filled, 1)
            if filled else None,
            "filled": filled, "records": n})
    validity = round(100.0 * valid_ok / valid_total, 1) if valid_total else None

    dims = [d for d in (completeness, consistency, uniqueness, validity)
            if d is not None]
    rules = quality_rules(df, issues=issues, today=today)
    sev = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for i in issues:
        sev[i.get("severity", "Low")] = sev.get(i.get("severity", "Low"), 0) + 1
    top_affected = sorted(
        ({"field": f, "issues": v["issues"],
          "records_affected": len(v["entries"]),
          "pct_records_affected": round(100.0 * len(v["entries"]) / n, 1)}
         for f, v in affected.items()),
        key=lambda r: (-r["issues"], r["field"]))

    out.update({
        "completeness": completeness, "consistency": consistency,
        "uniqueness": uniqueness, "validity": validity,
        "overall": round(sum(dims) / len(dims), 1) if dims else None,
        "checks_total": int(sum(r["checked"] for r in rules)),
        "checks_passing": int(sum(r["checked"] - r["failed"] for r in rules)),
        "checks_failing": int(sum(r["failed"] for r in rules)),
        "incidents_by_severity": sev, "per_field": per_field,
        "top_affected_fields": top_affected, "rules": rules})
    return out


def cell_provenance(df, metas):
    """One row per record x schema field with provenance_class
    (extracted/normalized/declared/inferred/unknown), rule_id, span
    offsets and heuristic confidence. Absent fields are 'unknown'."""
    rows = []
    if df is None:
        return rows
    for pos in range(len(df)):
        meta = (metas[pos] if metas and pos < len(metas) else {}) or {}
        for f in FIELD_COLUMNS:
            m = meta.get(f) or {}
            present = not _is_missing(df.iloc[pos].get(f))
            rows.append({
                "entry_no": int(df.iloc[pos]["entry_no"]), "field": f,
                "value": df.iloc[pos].get(f) if present else None,
                "provenance_class": m.get("provenance_class",
                                          "extracted") if present
                else "unknown",
                "rule_id": m.get("rule_id") if present else None,
                "span_start": m.get("span_start"),
                "span_end": m.get("span_end"),
                "provenance": m.get("provenance", "") if present else "",
                "confidence": m.get("confidence"),
                "confidence_tier": m.get("confidence_tier"),
            })
    return rows


def quality_score(df, metas=None, issues=None, today=None):
    """Capture-Evidence Quality Index (Phase 1; replaces the legacy
    arithmetic-mean 'DQ overall' as the headline semantics — that
    value remains in dq_dimensions() for UI compatibility).

    Components (each 0-100, hand-verifiable):
      capture     filled required-field cells / required cells
      evidence    filled cells with a source span and admitted
                  provenance class / filled cells (100 if no metas
                  supplied is NOT assumed: evidence is None then)
      validity    filled cells passing format/range validation
      consistency records with no cross-field failure / records
    Index = geometric mean of available components (a zero in any
    component cannot be averaged away)."""
    out = {"name": "Capture-Evidence Quality Index", "capture": None,
           "evidence": None, "validity": None, "consistency": None,
           "index": None, "aggregation": "geometric mean"}
    if df is None or len(df) == 0:
        return out
    n = len(df)
    req = [f for f in REQUIRED_FIELDS if f in df.columns]
    if req:
        filled_req = sum(int(_filled_mask(df[f]).sum()) for f in req)
        out["capture"] = round(100.0 * filled_req / (n * len(req)), 1)
    fields = [c for c in FIELD_COLUMNS if c in df.columns]
    filled = valid = 0
    for c in fields:
        vals = df.loc[_filled_mask(df[c]), c]
        filled += len(vals)
        valid += sum(1 for v in vals if _field_valid(v, c, today))
    if filled:
        out["validity"] = round(100.0 * valid / filled, 1)
    if metas:
        cells = [r for r in cell_provenance(df, metas)
                 if r["provenance_class"] != "unknown"]
        if cells:
            ev = sum(1 for r in cells
                     if r["span_start"] is not None
                     and r["provenance_class"] in ADMITTED_CLASSES)
            out["evidence"] = round(100.0 * ev / len(cells), 1)
            out["evidence_cells"] = len(cells)
            out["inferred_cells"] = sum(
                1 for r in cells if r["provenance_class"] == "inferred")
    if issues is None:
        issues, _s = find_discrepancies(df, today=today, metas=metas)
    bad = {int(i["entry_no"]) for i in issues
           if i["type"] in _CONSISTENCY_TYPES and i.get("entry_no")}
    out["consistency"] = round(
        100.0 * (n - len(bad & set(df["entry_no"].astype(int)))) / n, 1)
    comps = [out[k] for k in ("capture", "evidence", "validity",
                              "consistency") if out[k] is not None]
    if comps:
        out["index"] = round(
            math.exp(sum(math.log(max(c, 0.01)) for c in comps)
                     / len(comps)), 1)
    return out


# ---- conversational Q&A (deterministic intents over the organised df) ----

def _fmt_money(v):
    return f"{float(v):,.0f}"


def _support_records(df, mask_or_idx, cols=("entry_no", "date", "person_name",
                                            "product", "quantity", "amount")):
    try:
        sub = df.loc[mask_or_idx]
    except Exception:
        return None
    if sub is None or len(sub) == 0:
        return None
    keep = [c for c in cols if c in sub.columns]
    return sub[keep].reset_index(drop=True)


def answer_question(df, question, issues=None, summary=None, today=None):
    """Deterministic Q&A over the organised data. Returns a dict:
    {intent, answer (markdown), records (DataFrame or None)}.
    Every number in the answer is computed from df — nothing is invented,
    and an unrecognised question gets an honest 'cannot answer' reply."""
    if df is None or len(df) == 0:
        return {"intent": "no_data",
                "answer": "There is no organised data yet — load or paste "
                          "messy data and organise it first.",
                "records": None}
    if issues is None:
        issues, summary = find_discrepancies(df, today=today)
    summary = summary or {}
    kpis = compute_kpis(df)
    q = (question or "").lower()
    n = len(df)
    amounts = pd.to_numeric(df["amount"], errors="coerce") \
        if "amount" in df.columns else pd.Series(dtype=float)

    def done(intent, answer, records=None):
        return {"intent": intent, "answer": answer, "records": records}

    # --- takeaways / summary
    if any(w in q for w in ("takeaway", "summar", "overview", "insight")):
        dims = dq_dimensions(df, issues=issues, today=today)
        strengths, concerns = [], []
        if "total_amount" in kpis:
            strengths.append(
                f"Total amount recorded is {_fmt_money(kpis['total_amount'])} "
                f"across {kpis.get('amount_count', 0)} entries with an amount "
                f"(average {_fmt_money(kpis['avg_amount'])}).")
        if "top_product" in kpis:
            strengths.append(
                f"Most frequent product: {kpis['top_product']} "
                f"({kpis.get('top_product_count', 0)} entries).")
        if dims["overall"] is not None:
            strengths.append(
                f"Overall data-quality score is {dims['overall']:.0f}% "
                f"(completeness {dims['completeness']:.0f}%, consistency "
                f"{dims['consistency']:.0f}%, uniqueness "
                f"{dims['uniqueness']:.0f}%, validity {dims['validity']:.0f}%).")
        low_conf = 0
        if "low_confidence_fields" in df.columns:
            low_conf = int((df["low_confidence_fields"].astype(str)
                            .str.strip() != "").sum())
        if low_conf:
            concerns.append(
                f"{low_conf} of {n} entries contain at least one "
                "low-confidence extraction that should be confirmed.")
        total_issues = summary.get("total", len(issues))
        if total_issues:
            worst = sorted(((t, c) for t, c in summary.items() if t != "total"),
                           key=lambda kv: -kv[1])
            concerns.append(
                f"{total_issues} discrepancies found — most common: "
                + ", ".join(f"{t.replace('_', ' ')} ({c})" for t, c in worst[:3])
                + ".")
            for i in issues:
                if i["type"] == "outlier_amount":
                    concerns.append(
                        f"One amount is a statistical outlier: entry "
                        f"{i['entry_no']} — {i['detail']}")
                    break
            if summary.get("duplicate"):
                concerns.append(
                    f"{summary['duplicate']} duplicate record(s) inflate the "
                    "counts until they are reviewed and removed.")
        else:
            strengths.append("No discrepancies were found in this data.")
        s_txt = "\n".join(f"- {s}" for s in strengths) or "- Nothing notable yet."
        c_txt = "\n".join(f"- {c}" for c in concerns) or "- No concerns found."
        return done("takeaways",
                    f"**Key takeaways**\n\n**Strengths**\n{s_txt}\n\n"
                    f"**Concerns**\n{c_txt}")

    # --- suspicious / unusual transactions
    if any(w in q for w in ("suspicious", "unusual", "anomal", "fraud")):
        sus = [i for i in issues if i["type"] in
               ("outlier_amount", "amount_mismatch", "duplicate",
                "invalid_value")]
        if not sus:
            return done("suspicious",
                        "No suspicious transactions were flagged: no amount "
                        "outliers, no quantity x price mismatches, no "
                        "duplicates and no zero/negative values.")
        lines = ["**Transactions that need a second look** "
                 "(flagged by the checks — an anomaly is not proof of "
                 "fraud):"]
        for i in sus:
            lines.append(f"- Entry {i['entry_no']} — "
                         f"{i['type'].replace('_', ' ')}: {i['detail']}")
        idx = df["entry_no"].isin([i["entry_no"] for i in sus])
        return done("suspicious", "\n".join(lines),
                    _support_records(df, idx))

    # --- biggest data quality problems
    if any(w in q for w in ("data quality", "quality problem", "biggest problem",
                            "what is wrong", "what's wrong", "issues with")):
        dims = dq_dimensions(df, issues=issues, today=today)
        lines = [f"**Biggest data quality problems** — overall score "
                 f"{dims['overall']:.0f}% (completeness "
                 f"{dims['completeness']:.0f}%, consistency "
                 f"{dims['consistency']:.0f}%, uniqueness "
                 f"{dims['uniqueness']:.0f}%, validity "
                 f"{dims['validity']:.0f}%)."]
        if dims["top_affected_fields"]:
            lines.append("Most affected fields:")
            for r in dims["top_affected_fields"][:4]:
                lines.append(f"- {r['field']}: {r['issues']} issue(s) across "
                             f"{r['records_affected']} record(s) "
                             f"({r['pct_records_affected']:.0f}% of records).")
        worst = sorted(((t, c) for t, c in summary.items() if t != "total"),
                       key=lambda kv: -kv[1])
        if worst:
            lines.append("Most common issue types: "
                         + ", ".join(f"{t.replace('_', ' ')} ({c})"
                                     for t, c in worst[:3]) + ".")
        return done("quality", "\n".join(lines))

    # --- customers who have not purchased recently
    if any(w in q for w in ("not purchased", "haven't purchased",
                            "have not purchased", "inactive", "recently",
                            "least recent", "gone quiet")):
        tmp = df.copy()
        tmp["date_p"] = pd.to_datetime(tmp["date"], errors="coerce")
        tmp = tmp.dropna(subset=["date_p"])
        tmp = tmp[tmp["person_name"].notna()
                  & (tmp["person_name"].astype(str).str.strip() != "")]
        if not len(tmp):
            return done("inactive_customers",
                        "I need customer names and dates to answer that — "
                        "this data does not have both.")
        latest = tmp["date_p"].max()
        last = (tmp.groupby("person_name")["date_p"].max()
                .sort_values().head(5))
        lines = [f"**Customers whose last recorded purchase is oldest** "
                 f"(the latest date in your data is {latest.date()}):"]
        for name, d in last.items():
            gap = (latest - d).days
            lines.append(f"- {name}: last purchase {d.date()} "
                         f"({gap} day(s) before the latest record).")
        names = list(last.index)
        return done("inactive_customers", "\n".join(lines),
                    _support_records(
                        df, df["person_name"].isin(names),
                        cols=("person_name", "date", "product", "amount",
                              "entry_no")))

    # --- top product (by amount, then by frequency)
    if "product" in q and any(w in q for w in
                              ("most", "top", "best", "generated", "sold",
                               "highest", "popular")):
        if kpis.get("amount_by_product"):
            top_name, top_val = next(iter(kpis["amount_by_product"].items()))
            recs = _support_records(df, df["product"] == top_name)
            return done("top_product",
                        f"**{top_name}** generated the most sales by amount: "
                        f"{_fmt_money(top_val)} across "
                        f"{int((df['product'] == top_name).sum())} record(s). "
                        "Supporting records are listed below.",
                        recs)
        if "top_product" in kpis:
            return done("top_product",
                        f"**{kpis['top_product']}** appears most often "
                        f"({kpis.get('top_product_count', 0)} entries). "
                        "No amounts were detected, so this is by frequency.")
        return done("top_product", "No product field was detected in this data.")

    # --- top customer
    if any(w in q for w in ("top customer", "best customer", "spent the most",
                            "biggest customer", "who spent")):
        if kpis.get("amount_by_person"):
            top_name, top_val = next(iter(kpis["amount_by_person"].items()))
            return done("top_customer",
                        f"**{top_name}** spent the most: "
                        f"{_fmt_money(top_val)} across "
                        f"{int((df['person_name'] == top_name).sum())} "
                        "record(s).",
                        _support_records(df, df["person_name"] == top_name))
        return done("top_customer",
                    "No customer amounts were detected in this data.")

    # --- duplicates
    if "duplicate" in q:
        dups = [i for i in issues if i["type"] == "duplicate"]
        if not dups:
            return done("duplicates", "No duplicate records were found.")
        lines = [f"**{len(dups)} duplicate record(s) found:**"]
        for i in dups:
            lines.append(f"- Entry {i['entry_no']}: {i['detail']}")
        idx = df["entry_no"].isin(
            [i["entry_no"] for i in dups] | _duplicate_group_entries(df))
        return done("duplicates", "\n".join(lines), _support_records(df, idx))

    # --- average
    if "average" in q or "avg" in q:
        if "avg_amount" in kpis:
            return done("average",
                        f"The average transaction amount is "
                        f"**{_fmt_money(kpis['avg_amount'])}** across "
                        f"{kpis.get('amount_count', 0)} entries with an amount.")
        return done("average", "No amounts were detected in this data.")

    # --- how many records
    if any(w in q for w in ("how many", "count", "number of records",
                            "number of entries", "number of transactions")):
        return done("count",
                    f"There are **{n} records** in the organised data"
                    + (f", {kpis.get('amount_count', 0)} of them with an "
                       "amount." if "amount_count" in kpis else "."))

    # --- total amount / revenue
    if any(w in q for w in ("total", "revenue", "sales", "how much")):
        if "total_amount" in kpis:
            top_idx = amounts.sort_values(ascending=False).head(5).index
            return done("total",
                        f"Total amount across {kpis.get('amount_count', 0)} "
                        f"entries with an amount: "
                        f"**{_fmt_money(kpis['total_amount'])}**. "
                        f"Average {_fmt_money(kpis['avg_amount'])}, largest "
                        f"{_fmt_money(kpis['max_amount'])}. The five largest "
                        "records are listed below.",
                        _support_records(df, df.index.isin(top_idx)))
        return done("total", "No amounts were detected in this data.")

    # --- fallback: try the rule-based filter language
    if q.startswith(("show", "list", "filter")):
        fdf, applied, err = parse_nl_filter(df, question)
        if err is None and applied:
            keep = [c for c in ("entry_no", "date", "person_name", "product",
                                "quantity", "amount") if c in fdf.columns]
            return done("filter",
                        f"**{len(fdf)}** of {n} records match: "
                        + " · ".join(applied) + ".",
                        fdf[keep].reset_index(drop=True) if len(fdf) else None)
    return done("unknown",
                "I can't answer that one yet. I can answer: total amount / "
                "revenue, average amount, record count, top product, top "
                "customer, customers who have not purchased recently, "
                "suspicious transactions, duplicates, the biggest data "
                "quality problems, or 'summarize key takeaways'. I can also "
                "filter with phrases like 'show me transactions above 5000 "
                "in March'.")


def build_report(df, kpis, issues, summary, audit):
    """Plain-text / markdown business report for download."""
    lines = ["# Messy Intelligence — Business Report",
             "",
             "Generated by a pattern + rules engine (no AI/ML).",
             "",
             f"Records organised: {kpis.get('record_count', 0)}",
             ""]
    lines.append("## KPIs")
    for k in ("total_amount", "avg_amount", "max_amount", "min_amount",
              "total_quantity", "top_product", "top_category", "top_person",
              "top_city"):
        if k in kpis:
            v = kpis[k]
            lines.append(f"- {k}: {v:,.2f}" if isinstance(v, float) else f"- {k}: {v}")
    if kpis.get("amount_by_month"):
        lines.append("\nAmount by month:")
        for k, v in kpis["amount_by_month"].items():
            lines.append(f"- {k}: {v:,.2f}")
    if kpis.get("amount_by_category"):
        lines.append("\nAmount by category:")
        for k, v in kpis["amount_by_category"].items():
            lines.append(f"- {k}: {v:,.2f}")
    lines.append("\n## Data quality")
    lines.append(f"- Average extraction confidence: {audit.get('avg_confidence')}")
    lines.append(f"- Entries with low-confidence fields: "
                 f"{audit.get('entries_with_low_confidence')}")
    for c, p in (audit.get("completeness_pct") or {}).items():
        lines.append(f"- {c}: {p}% filled")
    lines.append("\n## Discrepancies")
    lines.append(f"Total issues: {summary.get('total', 0)}")
    for t, n in sorted(summary.items()):
        if t != "total":
            lines.append(f"- {t}: {n}")
    lines.append("")
    for i in issues:
        where = f"entry {i['entry_no']}" if i["entry_no"] else "dataset totals"
        lines.append(f"- [{i['severity']}] {where} — {i['type']}: {i['detail']}")
    # v1.1: investigation panels (confirmed error vs potential anomaly)
    investigations = build_investigations(df, issues)
    if investigations:
        lines.append("\n## Investigations")
        for inv in investigations:
            where = (f"entry {inv['entry_no']}" if inv["entry_no"]
                     else "dataset totals")
            lines.append(f"\n### {where} — {inv['type']} [{inv['status']}]")
            lines.append(f"- Detail: {inv['detail']}")
            if inv["recorded"] is not None:
                lines.append(f"- Recorded: {inv['recorded']:,.0f} · "
                             f"Calculated: {inv['calculated']:,.0f} · "
                             f"Difference: {inv['difference']:,.0f}")
            if inv["evidence"]:
                ev = ", ".join(f"{k}={v}" for k, v in inv["evidence"].items())
                lines.append(f"- Evidence: {ev}")
            lines.append("- Suggested checks:")
            for chk in inv["suggested_checks"]:
                lines.append(f"  - {chk}")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# v1.9: extraction templates/schemas, source-to-output traceability,
# IntegrityIQ-ready handoff export
# (from the ChatGPT/Gemini critique round, 13 Dec 2026: reusable
# templates, click-a-field-see-its-source-span, downstream integration.
# All deterministic; no extraction behaviour changes.)
# --------------------------------------------------------------------------

def _tpl_field(field, label, ftype, required, validation):
    return {"field": field, "label": label, "type": ftype,
            "required": bool(required), "validation": validation}


TEMPLATES = {
    "contacts": {
        "label": "Contacts",
        "description": "Customer/contact records: who they are and how "
                       "to reach them. No money fields expected.",
        "fields": [
            _tpl_field("person_name", "Full name", "text", True,
                       "Two or more capitalised words, or an initialled "
                       "name kept exactly as written (never expanded)"),
            _tpl_field("phone", "Phone", "phone", True,
                       "Bangladeshi mobile: 01XXXXXXXXX or +8801XXXXXXXXX"),
            _tpl_field("email", "Email", "email", False,
                       "name@domain.tld format"),
            _tpl_field("city", "City", "text", False,
                       "Recognised Bangladeshi city name"),
            _tpl_field("date", "Record date", "date", False,
                       "Valid calendar date, not in the future"),
        ],
    },
    "supplier_invoices": {
        "label": "Supplier invoices",
        "description": "Purchase/supplier invoice lines: who supplied "
                       "what, how many, at what price, invoice total.",
        "fields": [
            _tpl_field("person_name", "Supplier / seller name", "text",
                       True, "Capitalised name as written"),
            _tpl_field("order_id", "Invoice number", "id", True,
                       "Invoice/order id shape, e.g. INV-1042, #A-1023"),
            _tpl_field("date", "Invoice date", "date", True,
                       "Valid calendar date, not in the future"),
            _tpl_field("product", "Item", "text", True,
                       "Item name as written in the entry"),
            _tpl_field("quantity", "Quantity", "number", False,
                       "Positive whole number"),
            _tpl_field("unit_price", "Unit price (BDT)", "money", False,
                       "Positive number; quantity x unit price should "
                       "equal the invoice total"),
            _tpl_field("amount", "Invoice total (BDT)", "money", True,
                       "Positive number with a currency marker"),
            _tpl_field("payment_method", "Payment method", "text", False,
                       "bKash / Nagad / Rocket / Card / Cash / "
                       "Bank Transfer / Cash on Delivery"),
            _tpl_field("paid_status", "Paid status", "text", False,
                       "'paid' or 'unpaid' as stated in the entry"),
        ],
    },
    "service_requests": {
        "label": "Service requests / referrals",
        "description": "Service bookings and referrals: who asked, "
                       "what service, when, and what it cost.",
        "fields": [
            _tpl_field("person_name", "Requester name", "text", True,
                       "Capitalised name as written"),
            _tpl_field("phone", "Phone", "phone", True,
                       "Bangladeshi mobile: 01XXXXXXXXX or +8801XXXXXXXXX"),
            _tpl_field("date", "Request date", "date", False,
                       "Valid calendar date, not in the future"),
            _tpl_field("product", "Service requested", "text", True,
                       "Service name as written in the entry"),
            _tpl_field("amount", "Fee / amount (BDT)", "money", False,
                       "Positive number with a currency marker"),
            _tpl_field("city", "City", "text", False,
                       "Recognised Bangladeshi city name"),
            _tpl_field("paid_status", "Paid status", "text", False,
                       "'paid' or 'unpaid' as stated in the entry"),
            _tpl_field("email", "Email", "email", False,
                       "name@domain.tld format"),
        ],
    },
}


def template_names():
    """Template keys in display order."""
    return list(TEMPLATES.keys())


def template_required_fields(template_name):
    """Required field names of a template — feed these to
    find_discrepancies(df, required_fields=...) so missing-field checks
    follow the chosen schema instead of the default."""
    tpl = TEMPLATES.get(template_name) or {}
    return [f["field"] for f in tpl.get("fields", []) if f["required"]]


def apply_template(df, template_name, reference_date=None):
    """Check organised records against a schema-first template.

    Returns a report dict: per-field presence/validation, the entries
    missing each required field, entries whose present value fails
    validation, and how many records carry every required field.
    Read-only: nothing in df is changed, no value is invented to fill
    a gap."""
    tpl = TEMPLATES.get(template_name)
    if tpl is None:
        raise ValueError(f"unknown template: {template_name!r} "
                         f"(known: {', '.join(TEMPLATES)})")
    n = int(len(df)) if df is not None else 0
    field_reports, issues = [], []
    required_ok = [True] * n
    for spec in tpl["fields"]:
        f = spec["field"]
        present_entries, missing_entries, invalid_entries = [], [], []
        for pos in range(n):
            row = df.iloc[pos]
            eno = int(row["entry_no"]) if "entry_no" in df.columns else pos + 1
            value = row.get(f) if f in df.columns else None
            if _is_missing(value):
                missing_entries.append(eno)
                if spec["required"]:
                    required_ok[pos] = False
                    issues.append({
                        "entry_no": eno, "field": f,
                        "problem": "missing required field",
                        "detail": f"Entry {eno} has no {spec['label']} "
                                  f"({f}) — required by the "
                                  f"{tpl['label']} template"})
            else:
                present_entries.append(eno)
                if not _field_valid(value, f, reference_date):
                    invalid_entries.append(eno)
                    issues.append({
                        "entry_no": eno, "field": f,
                        "problem": "value fails validation",
                        "detail": f"Entry {eno} {spec['label']} value "
                                  f"{value!r} fails validation: "
                                  f"{spec['validation']}"})
        field_reports.append({
            "field": f, "label": spec["label"], "type": spec["type"],
            "required": spec["required"],
            "validation": spec["validation"],
            "present": len(present_entries),
            "present_pct": round(100.0 * len(present_entries) / n, 1)
                           if n else 0.0,
            "missing_entries": missing_entries,
            "invalid_entries": invalid_entries,
        })
    complete = int(sum(required_ok))
    return {
        "template": template_name, "label": tpl["label"],
        "description": tpl["description"], "records": n,
        "fields": field_reports,
        "required_fields": template_required_fields(template_name),
        "required_complete_records": complete,
        "required_complete_pct": round(100.0 * complete / n, 1) if n else 0.0,
        "issues": issues,
    }


def field_trace(df, metas, entry_no):
    """Source-to-output trace for ONE record: every schema field with
    its value, status (extracted / inferred / unknown), triple
    confidence, the exact source text span it came from (character
    offsets into the raw entry) and the raw entry itself. Unknown
    fields are listed as unknown — never silently dropped."""
    rows = []
    if df is None or len(df) == 0:
        return rows
    positions = [i for i, eno in enumerate(df["entry_no"])
                 if int(eno) == int(entry_no)] \
        if "entry_no" in df.columns else []
    if not positions:
        return rows
    pos = positions[0]
    row = df.iloc[pos]
    meta = (metas[pos] if metas and pos < len(metas) else {}) or {}
    raw = str(row.get("raw_text") or "")
    for f in FIELD_COLUMNS:
        fm = meta.get(f) or {}
        value = row.get(f)
        found = not _is_missing(value)
        span_start, span_end = fm.get("span_start"), fm.get("span_end")
        rows.append({
            "entry_no": int(entry_no), "field": f,
            "value": value if found else None,
            "status": fm.get("status", "extracted") if found else "unknown",
            "provenance_class": fm.get("provenance_class", "extracted")
            if found else "unknown",
            "rule_id": fm.get("rule_id") if found else None,
            "confidence": fm.get("confidence"),
            "confidence_tier": fm.get("confidence_tier"),
            "extraction_confidence": fm.get("extraction_confidence"),
            "validation_confidence": fm.get("validation_confidence"),
            "contextual_confidence": fm.get("contextual_confidence"),
            "reason": fm.get("reason", "") if found else
                      "not found in the source entry",
            "provenance": fm.get("provenance", "") if found else "",
            "span_start": span_start, "span_end": span_end,
            "source_span_text": (raw[span_start:span_end]
                                 if (found and span_start is not None
                                     and span_end is not None) else ""),
            "raw_text": raw,
        })
    return rows


def traceability_table(df, metas):
    """Traceability for the whole dataset as a DataFrame: one row per
    extracted/inferred field, plus an 'unknown' row for every required
    field a record is missing. Exportable as CSV for audit."""
    rows = []
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=[
            "entry_no", "field", "value", "status",
            "extraction_confidence", "validation_confidence",
            "contextual_confidence", "provenance", "span_start",
            "span_end", "source_span_text", "reason"])
    for eno in df["entry_no"]:
        for rec in field_trace(df, metas, int(eno)):
            if rec["status"] == "unknown" \
                    and rec["field"] not in REQUIRED_FIELDS:
                continue
            rows.append({k: rec[k] for k in (
                "entry_no", "field", "value", "status",
                "extraction_confidence", "validation_confidence",
                "contextual_confidence", "provenance", "span_start",
                "span_end", "source_span_text", "reason")})
    return pd.DataFrame(rows)


# IntegrityIQ handoff: column names IntegrityIQ's profiler / retail
# mapper recognises directly (date, order_id, customer name, product,
# category, city-as-region, quantity, unit_price, total_amount).
INTEGRITYIQ_COLUMNS = {
    "entry_no": "record_id",
    "date": "order_date",
    "person_name": "customer_name",
    "phone": "phone",
    "email": "email",
    "order_id": "order_id",
    "product": "product",
    "category": "category",
    "quantity": "quantity",
    "unit_price": "unit_price",
    "amount": "total_amount",
    "city": "city",
    "payment_method": "payment_method",
    "paid_status": "paid_status",
    "source_type": "source_type",
    "avg_confidence": "extraction_confidence",
    "low_confidence_fields": "low_confidence_fields",
}

INTEGRITYIQ_HANDOFF = (
    "IntegrityIQ-ready clean CSV: one row per organised record; "
    "columns record_id, order_date (YYYY-MM-DD), customer_name, phone, "
    "email, order_id, product, category, quantity, unit_price, "
    "total_amount (BDT), city, payment_method, paid_status, "
    "source_type, extraction_confidence (mean field confidence 0-1), "
    "low_confidence_fields, field_statuses (field:extracted/inferred "
    "pairs). Missing values are empty cells — nothing is invented. "
    "Upload it to IntegrityIQ as-is: its profiler and retail column "
    "mapper recognise these headers directly."
)


def integrityiq_frame(df, metas=None):
    """Organised records renamed to the IntegrityIQ handoff schema
    (see INTEGRITYIQ_HANDOFF). Adds a field_statuses column when field
    meta is supplied. Raw text is deliberately left behind."""
    if df is None or len(df) == 0:
        cols = list(INTEGRITYIQ_COLUMNS.values()) + ["field_statuses"]
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame()
    for src, dst in INTEGRITYIQ_COLUMNS.items():
        out[dst] = df[src] if src in df.columns else None
    if metas:
        statuses = []
        for pos in range(len(df)):
            meta = (metas[pos] if pos < len(metas) else {}) or {}
            statuses.append("; ".join(
                f"{f}:{fm.get('status', 'extracted')}"
                for f, fm in sorted(meta.items())))
        out["field_statuses"] = statuses
    else:
        out["field_statuses"] = ""
    return out


def integrityiq_csv(df, metas=None):
    """The handoff frame as CSV text, ready for a download button."""
    return integrityiq_frame(df, metas).to_csv(index=False)


# --------------------------------------------------------------------------
# Phase 2 (14 Dec 2026): teach / correct loop
# --------------------------------------------------------------------------
# Failure lane (shape clusters) -> teach preview (matches / near-misses /
# conflicts) -> replay gate (golden + prior corrections) -> versioned
# PatternStore with undo/rollback. Correction promotion proposes a
# pattern, never silently applies one. Product catalogue/alias/unknown
# bucket with fingerprint suggestions (suggestions only; a fuzzy match
# is 'inferred' until a human confirms the alias).

from dataclasses import replace as _dc_replace
import json as _json


def shape_signature(text):
    """Digits -> 9, letters -> a, repeats collapsed: records with the
    same shape cluster together even when names/amounts differ.
    'Rahim paid 4,500tk' -> 'a a 9a'."""
    sig = re.sub(r"\d[\d,]*(?:\.\d+)?", "9", str(text or ""))
    sig = re.sub(r"[A-Za-z]+", "a", sig)
    sig = re.sub(r"\s+", " ", sig)
    return sig.strip()


def failure_lane(text, custom_patterns=None, reference_date=None,
                 low_threshold=0.8):
    """Cluster unrecognised / low-confidence records by shape signature
    so teaching starts from the biggest failure family, not row 1.
    A record enters the lane when a required field is missing, any
    field confidence < low_threshold, or a pattern conflict fired."""
    df, confs, metas = parse_text_detailed(
        text, custom_patterns=custom_patterns,
        reference_date=reference_date)
    entries = split_into_records(text)
    clusters = {}
    for pos in range(len(df)):
        rec = df.iloc[pos]
        missing = [f for f in REQUIRED_FIELDS + ["product", "quantity"]
                   if _is_missing(rec.get(f))]
        low = [f for f, c in (confs[pos] or {}).items()
               if c < low_threshold]
        raw = entries[pos] if pos < len(entries) else str(
            rec.get("raw_text", ""))
        _r, _c, _m = _parse_entry_full(
            raw, custom_patterns=custom_patterns,
            reference_date=reference_date)
        conflicts = _r.get("pattern_conflicts") or []
        if not (missing or low or conflicts):
            continue
        sig = shape_signature(raw)
        cl = clusters.setdefault(sig, {
            "signature": sig, "count": 0, "entry_nos": [],
            "examples": [], "missing_fields": {}, "low_fields": {},
            "conflicts": 0})
        cl["count"] += 1
        cl["entry_nos"].append(int(rec["entry_no"]))
        if len(cl["examples"]) < 3:
            cl["examples"].append(raw)
        for f in missing:
            cl["missing_fields"][f] = cl["missing_fields"].get(f, 0) + 1
        for f in low:
            cl["low_fields"][f] = cl["low_fields"].get(f, 0) + 1
        cl["conflicts"] += len(conflicts)
    return sorted(clusters.values(),
                  key=lambda c: (-c["count"], c["signature"]))


def _values_equal(a, b):
    if _is_missing(a) and _is_missing(b):
        return True
    if _is_missing(a) or _is_missing(b):
        return False
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


def _parse_rows(text, patterns, reference_date=None):
    df, confs, metas = parse_text_detailed(
        text, custom_patterns=patterns or None,
        reference_date=reference_date)
    return df, confs, metas


def preview_pattern(candidate, text, existing_patterns=None,
                    reference_date=None):
    """Dry-run a candidate pattern against current text WITHOUT
    committing it. Returns matches (candidate regex hits + value that
    would be claimed), near_misses (records where the target field is
    missing/low-confidence and the shape resembles a matched record
    but the candidate does not match — why teaching may need widening),
    conflicts (accepted, i.e. previously non-empty admitted, fields
    whose value would change), new_fills, same-priority conflicts,
    and counts. Nothing is mutated."""
    existing = list(existing_patterns or [])
    before, _bc, bmetas = _parse_rows(text, existing, reference_date)
    after, _ac, _am = _parse_rows(text, existing + [candidate],
                                  reference_date)
    entries = split_into_records(text)
    matches, conflicts, new_fills = [], [], []
    matched_sigs = set()
    for pos in range(len(after)):
        raw = entries[pos] if pos < len(entries) else ""
        m = re.search(candidate.regex, raw, flags=re.IGNORECASE)
        if m:
            matched_sigs.add(shape_signature(raw))
            matches.append({
                "entry_no": int(after.iloc[pos]["entry_no"]),
                "match": m.group(0),
                "value": after.iloc[pos].get(candidate.field),
                "raw_text": raw})
        for f in FIELD_COLUMNS:
            bv, av = before.iloc[pos].get(f), after.iloc[pos].get(f)
            if _values_equal(bv, av):
                continue
            item = {"entry_no": int(after.iloc[pos]["entry_no"]),
                    "field": f, "before": bv, "after": av}
            if _is_missing(bv):
                new_fills.append(item)
            else:
                prov = ((bmetas[pos] or {}).get(f) or {}).get(
                    "provenance_class", "extracted")
                item["before_provenance"] = prov
                item["accepted"] = prov in ADMITTED_CLASSES
                conflicts.append(item)
    near_misses = []
    for pos in range(len(before)):
        raw = entries[pos] if pos < len(entries) else ""
        if re.search(candidate.regex, raw, flags=re.IGNORECASE):
            continue
        target_missing = _is_missing(before.iloc[pos].get(candidate.field))
        sig = shape_signature(raw)
        # shape resembles a matched record: same punctuation skeleton
        toks = set(sig.split())
        resembles = any(
            len(toks & set(s.split())) / max(1, len(toks | set(s.split())))
            >= 0.4 for s in matched_sigs)
        if target_missing and (resembles or not matched_sigs):
            near_misses.append({
                "entry_no": int(before.iloc[pos]["entry_no"]),
                "signature": sig, "raw_text": raw,
                "reason": f"{candidate.field} still missing and "
                          "candidate does not match"})
    # same-priority conflicts the candidate would create
    sp_conflicts = []
    for pos, raw in enumerate(entries):
        row, _c, _m = _parse_entry_full(
            raw, custom_patterns=existing + [candidate],
            entry_no=pos + 1, reference_date=reference_date)
        for c in row.get("pattern_conflicts") or []:
            if candidate.name in c["patterns"]:
                sp_conflicts.append(dict(c, entry_no=pos + 1))
    return {"candidate": candidate.to_dict(),
            "matches": matches, "near_misses": near_misses,
            "conflicts": conflicts, "new_fills": new_fills,
            "same_priority_conflicts": sp_conflicts,
            "counts": {"records": len(after), "matches": len(matches),
                       "near_misses": len(near_misses),
                       "conflicts": len(conflicts),
                       "accepted_conflicts": sum(
                           1 for c in conflicts if c["accepted"]),
                       "new_fills": len(new_fills)}}


def _correction_expected(corr):
    for k in ("corrected_value", "new_value", "expected", "value"):
        if corr.get(k) not in (None, ""):
            return corr[k]
    return None


def replay_gate(candidate, golden_text, existing_patterns=None,
                corrections=None, reference_date=None):
    """Replay a candidate rule change over the golden sample + prior
    corrections. BLOCKED when a previously-filled golden cell changes
    or disappears, or a correction that was satisfied stops being
    satisfied. Golden cells are treated as previously-correct by
    definition (that is what a golden set is); new fills are gains,
    listed separately. Returns verdict + regression/gain lists."""
    existing = list(existing_patterns or [])
    cand = [candidate] if candidate is not None else []
    before, _bc, _bm = _parse_rows(golden_text, existing, reference_date)
    after, _ac, _am = _parse_rows(golden_text, existing + cand,
                                  reference_date)
    regressions, gains = [], []
    for pos in range(len(before)):
        for f in FIELD_COLUMNS:
            bv, av = before.iloc[pos].get(f), after.iloc[pos].get(f)
            if _values_equal(bv, av):
                continue
            item = {"entry_no": int(before.iloc[pos]["entry_no"]),
                    "field": f, "before": bv, "after": av,
                    "source": "golden"}
            (gains if _is_missing(bv) else regressions).append(item)
    entries = split_into_records(golden_text)
    corr_results = []
    for corr in (corrections or []):
        field = corr.get("field") or corr.get("field_name")
        expected = _correction_expected(corr)
        raw = corr.get("raw_text")
        if not raw and corr.get("entry_no"):
            idx = int(corr["entry_no"]) - 1
            raw = entries[idx] if 0 <= idx < len(entries) else None
        if not raw or not field:
            corr_results.append({"correction": corr, "status": "skipped",
                                 "reason": "no raw_text/entry_no"})
            continue
        brow, _c, _m = _parse_entry_full(
            raw, custom_patterns=existing or None,
            reference_date=reference_date)
        arow, _c, _m = _parse_entry_full(
            raw, custom_patterns=(existing + cand) or None,
            reference_date=reference_date)
        was = _values_equal(brow.get(field), expected)
        now = _values_equal(arow.get(field), expected)
        status = ("still_satisfied" if was and now else
                  "newly_satisfied" if now else
                  "REGRESSED" if was else "still_unsatisfied")
        corr_results.append({"field": field, "expected": expected,
                             "before": brow.get(field),
                             "after": arow.get(field), "status": status})
        if status == "REGRESSED":
            regressions.append({"field": field, "before": brow.get(field),
                                "after": arow.get(field),
                                "source": "correction"})
    return {"verdict": "blocked" if regressions else "pass",
            "regressions": regressions, "gains": gains,
            "corrections": corr_results,
            "counts": {"golden_records": len(before),
                       "regressions": len(regressions),
                       "gains": len(gains)}}


class PatternStore:
    """Versioned pattern set with undo/rollback. commit() runs the
    replay gate first (when golden_text given) and refuses a blocked
    candidate unless force=True — the refusal is the point. Replacing
    a same-name pattern bumps its version. Every commit snapshots the
    prior set; undo() restores it exactly."""

    def __init__(self, patterns=None):
        self.patterns = list(patterns or [])
        self._history = []       # list of (label, [pattern dicts])

    def _snapshot(self, label):
        self._history.append(
            (label, [p.to_dict() for p in self.patterns]))

    def commit(self, candidate, golden_text=None, corrections=None,
               force=False, reference_date=None):
        report = None
        if golden_text:
            report = replay_gate(candidate, golden_text, self.patterns,
                                 corrections=corrections,
                                 reference_date=reference_date)
            if report["verdict"] == "blocked" and not force:
                return {"committed": False, "reason": "replay gate "
                        "blocked: previously-correct fields would "
                        "change", "replay": report}
        self._snapshot(f"before commit {candidate.name}")
        existing = [p for p in self.patterns if p.name == candidate.name]
        if existing:
            candidate = _dc_replace(
                candidate,
                version=max(p.version for p in existing) + 1)
            self.patterns = [p for p in self.patterns
                             if p.name != candidate.name]
        self.patterns.append(candidate)
        return {"committed": True, "pattern": candidate.to_dict(),
                "replay": report, "forced": bool(force and report
                                                 and report["verdict"]
                                                 == "blocked")}

    def remove(self, name):
        if not any(p.name == name for p in self.patterns):
            return False
        self._snapshot(f"before remove {name}")
        self.patterns = [p for p in self.patterns if p.name != name]
        return True

    def undo(self):
        if not self._history:
            return {"undone": False, "reason": "nothing to undo"}
        label, dicts = self._history.pop()
        self.patterns = [CustomPattern.from_dict(d) for d in dicts]
        return {"undone": True, "restored": label,
                "patterns": [p.to_dict() for p in self.patterns]}

    def rollback_to(self, label):
        """Restore the snapshot taken before the named commit label."""
        for i in range(len(self._history) - 1, -1, -1):
            if self._history[i][0] == label:
                dicts = self._history[i][1]
                self._history = self._history[:i]
                self.patterns = [CustomPattern.from_dict(d)
                                 for d in dicts]
                return {"rolled_back": True, "to": label}
        return {"rolled_back": False,
                "reason": f"no snapshot labelled {label!r}"}

    def history_labels(self):
        return [label for label, _d in self._history]

    def to_json(self):
        return _json.dumps([p.to_dict() for p in self.patterns],
                           indent=2)

    @classmethod
    def from_json(cls, text):
        return cls([CustomPattern.from_dict(d)
                    for d in _json.loads(text)])


def propose_pattern_from_correction(correction, raw_text):
    """Deterministic candidate pattern from one correction: locate the
    corrected (or old) value in the raw text, keep up to two preceding
    context words literally, generalise the value by character class.
    Returns (CustomPattern|None, reason). A proposal only — promotion
    still needs preview + replay gate + human approval."""
    field = correction.get("field") or correction.get("field_name")
    expected = _correction_expected(correction)
    if not field or expected is None or not raw_text:
        return None, "correction lacks field/expected value/raw text"
    needle = str(expected)
    idx = raw_text.lower().find(needle.lower())
    if idx < 0 and correction.get("old_value") not in (None, ""):
        needle = str(correction["old_value"])
        idx = raw_text.lower().find(needle.lower())
    if idx < 0:
        # numeric expected may be formatted differently in source
        m = re.search(re.escape(f"{float(expected):,.0f}")
                      if str(expected).replace(".", "").isdigit()
                      else r"(?!x)x", raw_text)
        if m:
            idx, needle = m.start(), m.group(0)
    if idx < 0:
        return None, (f"corrected value {expected!r} not found verbatim "
                      "in source; cannot ground a pattern in a span")
    before = raw_text[:idx].strip()
    # only CONTIGUOUS words immediately before the value are context
    # ('4500 taka, 3' -> ['taka'], not ['sent', 'taka'])
    _cm = re.search(r"([A-Za-z]+(?:\s+[A-Za-z]+)?)[\s,:\-]*$", before)
    context_words = _cm.group(1).split()[-2:] if _cm else []
    value_regex = compile_example_pattern(needle)
    # capture the generalised value; context stays literal
    if context_words:
        regex = (r"(?:" + r"\s+".join(re.escape(w)
                                       for w in context_words)
                 + r")[\s,:\-]*(" + value_regex + r")")
    else:
        regex = "(" + value_regex + ")"
    pat = CustomPattern(
        name=f"from correction: {field}", field=field, source="example",
        source_text=needle, regex=regex, priority="taught_example")
    return pat, (f"grounded at span {idx}-{idx + len(needle)} with "
                 f"context {context_words or 'none'}")


def correction_promotion(correction, text, existing_patterns=None,
                         golden_text=None, corrections=None,
                         reference_date=None):
    """Full promotion packet for one correction: proposal + preview on
    current text + replay impact on golden. Does NOT commit; approval
    is PatternStore.commit(...) by a human."""
    raw = correction.get("raw_text") or text
    pat, reason = propose_pattern_from_correction(correction, raw)
    if pat is None:
        return {"proposed": False, "reason": reason}
    packet = {"proposed": True, "reason": reason,
              "pattern": pat.to_dict(),
              "preview": preview_pattern(pat, text, existing_patterns,
                                         reference_date)}
    if golden_text:
        packet["replay"] = replay_gate(
            pat, golden_text, existing_patterns,
            corrections=corrections, reference_date=reference_date)
    return packet


def corrections_to_fixtures(corrections, text=None):
    """Export corrections as replayable test fixtures (JSON-able):
    each needs raw_text (or entry_no resolved against text), field,
    expected. Corrections without groundable source are listed as
    skipped, never silently dropped."""
    entries = split_into_records(text) if text else []
    fixtures, skipped = [], []
    for corr in (corrections or []):
        field = corr.get("field") or corr.get("field_name")
        expected = _correction_expected(corr)
        raw = corr.get("raw_text")
        if not raw and corr.get("entry_no") and entries:
            idx = int(corr["entry_no"]) - 1
            raw = entries[idx] if 0 <= idx < len(entries) else None
        if not raw or not field or expected is None:
            skipped.append({"correction": corr,
                            "reason": "missing raw_text/field/expected"})
            continue
        fixtures.append({"raw_text": raw, "field": field,
                         "expected": expected})
    return {"fixtures": fixtures, "skipped": skipped}


def verify_fixtures(fixtures, custom_patterns=None, reference_date=None):
    results = []
    for fx in fixtures:
        row, _c, _m = _parse_entry_full(
            fx["raw_text"], custom_patterns=custom_patterns or None,
            reference_date=reference_date)
        got = row.get(fx["field"])
        results.append(dict(fx, got=got,
                            passed=_values_equal(got, fx["expected"])))
    return {"passed": sum(1 for r in results if r["passed"]),
            "total": len(results), "results": results}


# ---- product catalogue / alias / unknown bucket -------------------------

def product_fingerprint(name):
    """OpenRefine-style fingerprint: lowercase, strip punctuation,
    sort + dedupe tokens. 'Mouse, Wireless!' == 'wireless mouse'."""
    tokens = re.findall(r"[a-z0-9]+", str(name or "").lower())
    return " ".join(sorted(set(tokens)))


def _levenshtein(a, b):
    if abs(len(a) - len(b)) > 3:
        return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


class ProductCatalogue:
    """Closed vocabulary + confirmed aliases + unknown bucket.
    Resolution order: exact catalogue -> confirmed alias -> fingerprint
    / edit-distance SUGGESTION (provenance 'inferred', needs human
    confirmation via confirm_alias) -> unknown bucket. Fuzzy never
    silently renames a product."""

    def __init__(self, catalogue=None, aliases=None):
        self.catalogue = list(catalogue or KNOWN_PRODUCTS)
        self.aliases = {str(k).strip().lower(): v
                        for k, v in (aliases or {}).items()}
        self.unknown = {}        # name -> count

    def resolve(self, name, record_unknown=True):
        raw = str(name or "").strip()
        if not raw:
            return {"input": name, "canonical": None, "match": "empty",
                    "provenance_class": "unknown", "suggestions": []}
        for prod in self.catalogue:
            if prod.lower() == raw.lower():
                return {"input": raw, "canonical": prod,
                        "match": "catalogue_exact",
                        "provenance_class": "extracted",
                        "suggestions": []}
        if raw.lower() in self.aliases:
            return {"input": raw, "canonical": self.aliases[raw.lower()],
                    "match": "alias_confirmed",
                    "provenance_class": "declared", "suggestions": []}
        fp = product_fingerprint(raw)
        sugg = []
        for prod in self.catalogue:
            if product_fingerprint(prod) == fp:
                sugg.append({"product": prod, "basis": "fingerprint"})
            elif _levenshtein(fp, product_fingerprint(prod)) <= 2:
                sugg.append({"product": prod, "basis": "edit_distance<=2"})
        if sugg:
            return {"input": raw, "canonical": None,
                    "match": "suggestion_only",
                    "provenance_class": "inferred", "suggestions": sugg}
        if record_unknown:
            self.unknown[raw] = self.unknown.get(raw, 0) + 1
        return {"input": raw, "canonical": None, "match": "unknown",
                "provenance_class": "unknown", "suggestions": []}

    def confirm_alias(self, alias, canonical):
        """Human confirmation: alias becomes declared, leaves unknown
        bucket, canonical joins catalogue if new."""
        self.aliases[str(alias).strip().lower()] = canonical
        if canonical not in self.catalogue:
            self.catalogue.append(canonical)
        self.unknown.pop(str(alias).strip(), None)
        return self.resolve(alias)

    def suggest_clusters(self, names):
        """Group names by fingerprint; near-duplicate fingerprints
        (edit distance <=2) are paired as suggestions. Returns groups
        with >1 distinct surface form — merging is a human decision."""
        groups = {}
        for n in names or []:
            if n:
                groups.setdefault(product_fingerprint(n), set()).add(
                    str(n).strip())
        clusters = [{"fingerprint": fp, "forms": sorted(forms),
                     "basis": "fingerprint"}
                    for fp, forms in groups.items() if len(forms) > 1]
        fps = sorted(groups)
        for i, a in enumerate(fps):
            for b in fps[i + 1:]:
                if a and b and _levenshtein(a, b) <= 2:
                    clusters.append({
                        "fingerprint": f"{a} ~ {b}",
                        "forms": sorted(groups[a] | groups[b]),
                        "basis": "edit_distance<=2 (suggestion only)"})
        return clusters

    def apply_to_frame(self, df):
        """Resolve every product cell. Exact/alias -> canonical name
        written back; suggestion/unknown -> cell UNCHANGED, reported.
        Returns (df_copy, resolutions, summary)."""
        out = df.copy()
        resolutions = []
        if "product" in out.columns:
            for pos in range(len(out)):
                val = out.iloc[pos]["product"]
                if _is_missing(val):
                    continue
                res = self.resolve(val)
                res["entry_no"] = int(out.iloc[pos]["entry_no"]) \
                    if "entry_no" in out.columns else pos + 1
                resolutions.append(res)
                if res["canonical"]:
                    out.iat[pos, out.columns.get_loc("product")] = \
                        res["canonical"]
        summary = {}
        for r in resolutions:
            summary[r["match"]] = summary.get(r["match"], 0) + 1
        summary["unknown_bucket"] = dict(self.unknown)
        return out, resolutions, summary


# ---- teach ROI ablation --------------------------------------------------

def teach_roi_ablation(records, teach_patterns, fields=None,
                       reference_date=None):
    """Before/after teaching on labelled records [(text, gt_dict)].
    coverage = correct asserted / gt-known cells;
    precision_on_asserted = correct / asserted cells (asserting a
    field whose gt is None counts against precision);
    record_exact = all gt fields correct (unknown==unknown counts).
    Deltas reported as-is, including flat/negative."""
    fields = fields or FIELD_COLUMNS

    def measure(patterns):
        known = correct = asserted = exact = 0
        for text, gt in records:
            row, _c, _m = _parse_entry_full(
                text, custom_patterns=patterns or None,
                reference_date=reference_date)
            rec_exact = True
            for f in fields:
                g, v = gt.get(f), row.get(f)
                if not _is_missing(v):
                    asserted += 1
                if not _is_missing(g):
                    known += 1
                    if _values_equal(v, g):
                        correct += 1
                    else:
                        rec_exact = False
                elif not _is_missing(v):
                    rec_exact = False
            exact += int(rec_exact)
        return {"records": len(records), "gt_known_cells": known,
                "correct_cells": correct, "asserted_cells": asserted,
                "coverage": round(correct / known, 4) if known else None,
                "precision_on_asserted": round(correct / asserted, 4)
                if asserted else None,
                "record_exact": exact,
                "record_exact_rate": round(exact / len(records), 4)
                if records else None}

    before = measure([])
    after = measure(list(teach_patterns or []))
    delta = {k: (round(after[k] - before[k], 4)
                 if isinstance(before.get(k), (int, float))
                 and isinstance(after.get(k), (int, float)) else None)
             for k in ("coverage", "precision_on_asserted",
                       "record_exact", "correct_cells",
                       "asserted_cells")}
    return {"before": before, "after": after, "delta": delta,
            "patterns_taught": [p.to_dict() for p in
                                (teach_patterns or [])]}


# ---- Phase 3: review queue, KPI drill-down, export dictionary ----------
# UI-agnostic helpers so NiceGUI (primary) and Streamlit (fallback)
# render identical queue ordering / definitions. Risk = severity x
# (1 - heuristic confidence); confidence is uncalibrated (Phase 1).

REVIEW_CATEGORIES = ("unknown", "low_confidence", "inferred",
                     "discrepancy")
REVIEW_ICONS = {"unknown": "help_outline",
                "low_confidence": "warning",
                "inferred": "psychology_alt",
                "discrepancy": "report_problem"}
_SEVERITY_WEIGHT = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}


def _span_text(raw, meta):
    if not meta:
        return ""
    s, e = meta.get("span_start"), meta.get("span_end")
    if s is None or e is None or not raw:
        return meta.get("provenance", "") or ""
    return raw[int(s):int(e)]


def review_queue(df, metas=None, issues=None, include=None,
                 low_threshold=0.75):
    """Risk-ordered review items across unknown (required missing),
    low-confidence, inferred and discrepancy cells.

    Each item: entry_no, field, category, icon+label (never
    colour-only in UIs), severity (1-4), confidence, risk =
    severity*(1-confidence), value, provenance_class, rule_id,
    span offsets, source_span, raw_text, detail. Sorted risk desc.
    Inferred cells are not double-listed as low-confidence."""
    include = set(include or REVIEW_CATEGORIES)
    items = []
    if df is None or len(df) == 0:
        return items
    if issues is None:
        issues, _s = find_discrepancies(df, metas=metas)
    by_entry = {}
    for pos in range(len(df)):
        by_entry[int(df.iloc[pos]["entry_no"])] = pos
    for pos in range(len(df)):
        row = df.iloc[pos]
        entry_no = int(row["entry_no"])
        raw = row.get("raw_text") or ""
        meta = (metas[pos] if metas and pos < len(metas) else {}) or {}
        for f in FIELD_COLUMNS:
            m = meta.get(f) or {}
            present = not _is_missing(row.get(f))
            conf = m.get("confidence")
            if not present and f in REQUIRED_FIELDS \
                    and "unknown" in include:
                sev = 3
                items.append({
                    "entry_no": entry_no, "field": f,
                    "category": "unknown",
                    "icon": REVIEW_ICONS["unknown"],
                    "label": "Unknown — required field missing",
                    "severity": sev, "confidence": 0.0,
                    "risk": round(sev * 1.0, 4), "value": None,
                    "provenance_class": "unknown", "rule_id": None,
                    "span_start": None, "span_end": None,
                    "source_span": "", "raw_text": raw,
                    "detail": f"Required field '{f}' was not found "
                              f"in the source text; left unknown, "
                              f"never guessed."})
                continue
            if not present:
                continue
            pclass = m.get("provenance_class", "extracted")
            if pclass == "inferred" and "inferred" in include:
                sev, cat = 3, "inferred"
                label = "Inferred — excluded from KPIs"
                detail = (m.get("reason") or
                          "Value inferred, not read from source; "
                          "excluded from KPIs and confirmed "
                          "discrepancies.")
            elif conf is not None and conf < low_threshold \
                    and "low_confidence" in include:
                sev, cat = 2, "low_confidence"
                label = "Low confidence — confirm"
                detail = m.get("reason") or "Heuristic confidence " \
                    "below the review threshold."
            else:
                continue
            c = float(conf) if conf is not None else 0.5
            items.append({
                "entry_no": entry_no, "field": f, "category": cat,
                "icon": REVIEW_ICONS[cat], "label": label,
                "severity": sev, "confidence": c,
                "risk": round(sev * (1.0 - c), 4),
                "value": row.get(f), "provenance_class": pclass,
                "rule_id": m.get("rule_id"),
                "span_start": m.get("span_start"),
                "span_end": m.get("span_end"),
                "source_span": _span_text(raw, m),
                "raw_text": raw, "detail": detail})
    if "discrepancy" in include:
        for iss in issues or []:
            entry_no = int(iss.get("entry_no") or 0)
            pos = by_entry.get(entry_no)
            if pos is None and entry_no != 0:
                continue
            # entry_no 0 = dataset-level issue (e.g. totals mismatch)
            row = df.iloc[pos] if pos is not None else {}
            sev = _SEVERITY_WEIGHT.get(iss.get("severity"), 2)
            avg = row.get("avg_confidence")
            c = float(avg) if avg is not None and not _is_missing(avg) \
                else 0.5
            state = iss.get("state", "potential")
            items.append({
                "entry_no": entry_no, "field": iss.get("type"),
                "category": "discrepancy",
                "icon": REVIEW_ICONS["discrepancy"],
                "label": f"Discrepancy — {state} "
                         f"({iss.get('rule_id', 'no rule id')})",
                "severity": sev, "confidence": c,
                "risk": round(sev * (1.0 - c), 4), "value": None,
                "provenance_class": None,
                "rule_id": iss.get("rule_id"),
                "span_start": None, "span_end": None,
                "source_span": "", "raw_text": row.get("raw_text") or "",
                "detail": iss.get("detail", "")})
    items.sort(key=lambda i: (-i["risk"], -i["severity"],
                              i["entry_no"], str(i["field"])))
    return items


def kpi_drilldown(df, metas=None, field="amount"):
    """Rows behind a KPI: admitted contributors vs excluded cells,
    each with provenance class, rule id and exact source span, so a
    KPI can be traced KPI -> rows -> highlighted source text."""
    out = {"field": field, "contributing": [], "excluded": [],
           "total": 0.0}
    if df is None or len(df) == 0 or field not in df.columns:
        return out
    admitted = _admitted_mask(df, metas, field)
    for pos in range(len(df)):
        row = df.iloc[pos]
        if _is_missing(row.get(field)):
            continue
        meta = (metas[pos] if metas and pos < len(metas) else {}) or {}
        m = meta.get(field) or {}
        rec = {"entry_no": int(row["entry_no"]),
               "value": row.get(field),
               "provenance_class": m.get("provenance_class",
                                         "extracted"),
               "rule_id": m.get("rule_id"),
               "span_start": m.get("span_start"),
               "span_end": m.get("span_end"),
               "source_span": _span_text(row.get("raw_text") or "", m),
               "raw_text": row.get("raw_text") or ""}
        if bool(admitted.iloc[pos]):
            out["contributing"].append(rec)
            try:
                out["total"] += float(row.get(field))
            except (TypeError, ValueError):
                pass
        else:
            rec["excluded_reason"] = (
                "inferred provenance — excluded from KPIs")
            out["excluded"].append(rec)
    out["total"] = round(out["total"], 2)
    return out


FIELD_DEFINITIONS = {
    "date": ("Record date, day-first unless declared otherwise",
             "date"),
    "person_name": ("Person named in the record", "text"),
    "phone": ("Phone number, normalised digits", "text"),
    "email": ("Email address", "text"),
    "order_id": ("Order / invoice identifier", "text"),
    "product": ("Product or item name as written", "text"),
    "category": ("Product category as written or mapped", "text"),
    "quantity": ("Quantity of items", "number"),
    "unit_price": ("Price per unit", "money"),
    "amount": ("Record total amount", "money"),
    "percent": ("Percentage value as written", "percent"),
    "city": ("City / location as written", "text"),
    "payment_method": ("Payment method as written", "text"),
    "paid_status": ("Paid / unpaid status as written", "text"),
    "url": ("URL as written", "text"),
}


def data_dictionary(df, metas=None):
    """One row per schema field: definition, type, required flag,
    coverage on this dataset and provenance-class counts. Exported
    beside the clean CSV so the table is self-describing."""
    rows = []
    n = 0 if df is None else len(df)
    cells = cell_provenance(df, metas) if n else []
    for f in FIELD_COLUMNS:
        definition, ftype = FIELD_DEFINITIONS.get(f, (f, "text"))
        filled = int(_filled_mask(df[f]).sum()) \
            if n and f in df.columns else 0
        counts = {}
        for c in cells:
            if c["field"] == f and c["provenance_class"] != "unknown":
                counts[c["provenance_class"]] = \
                    counts.get(c["provenance_class"], 0) + 1
        rows.append({
            "field": f, "definition": definition, "type": ftype,
            "required": f in REQUIRED_FIELDS, "filled": filled,
            "records": n,
            "coverage_pct": round(100.0 * filled / n, 1) if n else None,
            "provenance_classes": "; ".join(
                f"{k}={v}" for k, v in sorted(counts.items())),
            "admission": "extracted/normalized/declared enter KPIs; "
                         "inferred excluded; unknown = absent"})
    return rows


def _rows_to_csv(rows):
    import csv as _csv
    import io as _io
    if not rows:
        return ""
    buf = _io.StringIO()
    writer = _csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def data_dictionary_csv(df, metas=None):
    return _rows_to_csv(data_dictionary(df, metas))


def provenance_csv(df, metas=None):
    """Per-cell provenance export (class, rule id, span offsets,
    heuristic confidence) — the evidence layer beside the clean CSV."""
    return _rows_to_csv(cell_provenance(df, metas))
