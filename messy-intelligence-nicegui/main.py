"""
Messy Intelligence — NiceGUI edition
====================================
Same engine (messy_intel.py, copied unchanged from the Streamlit
edition), new UI built on NiceGUI/Quasar. What NiceGUI fixes versus the
Streamlit edition:

* a REAL two-tier left drawer: expanded = logo + grouped menu with
  icons and labels; the toggle switches the Quasar drawer to its
  supported mini mode = slim icon rail with tooltips. No CSS hacks,
  no transparent-text buttons, no overlapped click targets — the
  mechanisms that broke the Streamlit v1.7 sidebar in a real browser.
* themes are CSS variables end to end (see theming.py): every card,
  chip, pill and table in the app's own markup takes its text colour
  from --text / --muted, so dark themes get light text everywhere,
  including inside boxes.

Run:  python main.py     (opens on http://localhost:8505)

State: per-browser-session state objects (keyed by a session id kept in
app.storage.user) holding the organised DataFrame etc. in server
memory — right for a local single-user demo; a multi-user deployment
would move this to a database.
"""

import io
import uuid
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from nicegui import app, ui

import messy_intel as mi
from theming import THEMES, DIM_VAR, build_css

HERE = Path(__file__).parent
SAMPLE_PATH = HERE / "sample_messy.txt"
SAMPLE_B_PATH = HERE / "sample_b_teach.txt"
PORT = 8505

DISPLAY_COLS = ["entry_no"] + mi.FIELD_COLUMNS + ["source_type",
                                                 "avg_confidence"]
TYPE_LABELS = {
    "date": "Date", "person_name": "Person", "phone": "Phone",
    "email": "Email", "order_id": "Order ID", "product": "Product",
    "category": "Category", "quantity": "Quantity",
    "unit_price": "Unit price", "amount": "Money", "percent": "Percent",
    "city": "City", "payment_method": "Payment", "paid_status": "Status",
    "url": "URL",
}

NAV = [
    ("INPUT", [("Messy Input", "/", "edit_note"),
               ("Patterns", "/patterns", "pattern")]),
    ("DATA", [("Organised Data", "/data", "table_chart"),
              ("Review Queue", "/review", "rate_review"),
              ("Dataset Quality", "/dataset-quality", "fact_check")]),
    ("INSIGHTS", [("KPI Dashboard", "/dashboard", "dashboard"),
                  ("Quality Overview", "/quality", "donut_large"),
                  ("Quality Rules", "/rules", "rule"),
                  ("Investigations", "/investigations", "manage_search"),
                  ("Ask Assistant", "/assistant", "smart_toy")]),
    ("EXPORT", [("Reports", "/reports", "download")]),
]
PATH_GROUP = {p: g for g, items in NAV for _, p, _ in items}


# ---------------------------------------------------------------------------
# Per-client state
# ---------------------------------------------------------------------------

class State:
    def __init__(self):
        self.theme = "offwhite"
        self.anim = True
        self.mini = False
        self.raw_text = ""
        self.ref_date_text = date.today().isoformat()
        self.upload_names = []
        self.custom_patterns = []          # list[mi.CustomPattern]
        self.pattern_history = []          # Phase 2 undo snapshots
        self.df = None
        self.confs = None
        self.metas = None
        self.issues = []
        self.summary = {}
        self.kpis = {}
        self.audit = {}
        self.dims = None
        self.rules = []
        self.investigations = []
        self.qscore = {}
        self.corrections = []              # list of dicts
        self.chat = []                     # list of dicts

    # -- pipeline ------------------------------------------------------
    def organise(self, text):
        ref = None
        if (self.ref_date_text or "").strip():
            ref = datetime.strptime(self.ref_date_text.strip(),
                                    "%Y-%m-%d").date()
        df, confs, metas = mi.parse_text_detailed(
            text, custom_patterns=self.custom_patterns or None,
            reference_date=ref)
        self.df, self.confs, self.metas = df, confs, metas
        self.refresh_derived()
        return len(df)

    def refresh_derived(self):
        if self.df is None or len(self.df) == 0:
            self.issues, self.summary = [], {}
            self.kpis, self.audit = {}, {}
            self.dims, self.rules, self.investigations = None, [], []
            self.qscore = {}
            return
        # Phase 1 semantics wired in: metas+issues so inferred cells
        # are excluded and coverage/range are computed.
        self.issues, self.summary = mi.find_discrepancies(
            self.df, metas=self.metas)
        self.kpis = mi.compute_kpis(self.df, metas=self.metas,
                                    issues=self.issues)
        self.qscore = mi.quality_score(self.df, metas=self.metas,
                                       issues=self.issues)
        self.audit = mi.data_quality_audit(self.df, self.confs)
        self.dims = mi.dq_dimensions(self.df, issues=self.issues)
        self.rules = self.dims.get("rules") or mi.quality_rules(
            self.df, issues=self.issues)
        self.investigations = mi.build_investigations(self.df, self.issues)

    @property
    def has_data(self):
        return self.df is not None and len(self.df) > 0


_STATES = {}


def get_state() -> State:
    sid = app.storage.user.get("sid")
    if not sid:
        sid = uuid.uuid4().hex
        app.storage.user["sid"] = sid
    return _STATES.setdefault(sid, State())


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def fmt_money(v):
    try:
        return f"{float(v):,.0f}"
    except (TypeError, ValueError):
        return "—"


def fmt_val(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    return str(v)


def theme_of(state):
    return THEMES[state.theme]


def themed(fig, theme, height=300, title=None):
    fig.update_layout(
        height=height, title=title,
        margin=dict(l=10, r=10, t=36 if title else 12, b=8),
        paper_bgcolor=theme["plot"]["paper"],
        plot_bgcolor=theme["plot"]["paper"],
        font=dict(color=theme["plot"]["font"], size=12),
        xaxis=dict(gridcolor=theme["plot"]["grid"]),
        yaxis=dict(gridcolor=theme["plot"]["grid"]),
        legend=dict(font=dict(color=theme["plot"]["font"])))
    return fig


def donut_fig(pairs, theme, height=280, title=None):
    fig = go.Figure(go.Pie(
        labels=[k for k, _ in pairs], values=[v for _, v in pairs],
        hole=0.58, marker=dict(colors=theme["slices"]),
        textinfo="percent", hoverinfo="label+value"))
    fig.update_layout(showlegend=True)
    return themed(fig, theme, height=height, title=title)


def single_donut(value, hue, theme, height=170):
    """One dimension score as a donut: [value, remainder]."""
    rest = max(0.0, 100.0 - (value or 0))
    fig = go.Figure(go.Pie(
        values=[value or 0, rest], hole=0.72,
        marker=dict(colors=[hue, theme["plot"]["grid"]]),
        textinfo="none", hoverinfo="skip", showlegend=False))
    fig.add_annotation(text=f"{value:.0f}%" if value is not None else "—",
                       showarrow=False, font=dict(size=20))
    return themed(fig, theme, height=height)


def table_from_df(df, cols=None, page_size=15):
    cols = [c for c in (cols or list(df.columns)) if c in df.columns]
    columns = [{"name": c, "label": c.replace("_", " ").title(),
                "field": c, "align": "left", "sortable": True}
               for c in cols]
    rows = [{c: fmt_val(r[c]) for c in cols}
            for _, r in df.iterrows()]
    t = ui.table(columns=columns, rows=rows,
                 pagination={"rowsPerPage": page_size}).classes("w-full")
    return t


def stat_card(label, value, sub="", tint_var="--accent", icon=None,
              delay=0):
    with ui.element("div").classes("mi-card mi-lift mi-tint flex-1 "
                                   "min-w-[210px]") \
            .style(f"--tint: var({tint_var}); "
                   f"animation-delay: {delay}ms"):
        with ui.row().classes("w-full items-start justify-between"):
            with ui.column().classes("gap-0"):
                ui.label(label).classes("mi-stat-label")
                ui.label(value).classes("mi-stat-value")
                if sub:
                    ui.label(sub).classes("mi-stat-sub")
            if icon:
                ui.icon(icon).classes("text-3xl").style(
                    "color: var(--accent)")


def need_data():
    with ui.element("div").classes("mi-card w-full"):
        ui.label("No organised data yet").classes("text-lg font-bold")
        ui.label("Load the bundled sample or paste messy data on the "
                 "Messy Input page, then click Organise.").classes(
                     "mi-muted")
        ui.button("Go to Messy Input", icon="edit_note",
                  on_click=lambda: ui.navigate.to("/"))


def field_detail(state, entry_no):
    """Triple confidence + reason + provenance for one entry (v1.1 data)."""
    idx = int(entry_no) - 1
    if state.metas is None or not (0 <= idx < len(state.metas)):
        ui.label("No field detail available for this entry.").classes(
            "mi-muted")
        return
    meta = state.metas[idx]
    row = state.df.iloc[idx]
    cols = [{"name": n, "label": n.replace("_", " ").title(),
             "field": n, "align": "left"}
            for n in ("field", "value", "provenance_class", "rule_id",
                      "tier", "extr", "valid", "context", "status",
                      "reason", "source_span")]
    rows = []
    for f in mi.FIELD_COLUMNS:
        m = meta.get(f)
        val = fmt_val(row.get(f))
        if m is None and not val:
            continue
        rows.append({
            "field": f, "value": val or "—",
            "extr": f"{m['extraction_confidence']:.2f}" if m else "—",
            "valid": f"{m['validation_confidence']:.2f}" if m else "—",
            "context": f"{m['contextual_confidence']:.2f}" if m else "—",
            "provenance_class": m.get("provenance_class", "—")
            if m else "unknown",
            "rule_id": m.get("rule_id", "—") if m else "—",
            "tier": m.get("confidence_tier", "—") if m else "—",
            "status": m.get("status", "—") if m else "—",
            "reason": m.get("reason", "") if m else "",
            "source_span": (m.get("provenance", "") if m else "")[:80],
        })
    ui.table(columns=cols, rows=rows,
             pagination={"rowsPerPage": 20}).classes("w-full")
    ui.label("extr / valid / context = extraction, validation and "
             "contextual heuristic confidence (uncalibrated). "
             "Provenance class: extracted/normalized/declared enter "
             "KPIs; inferred is excluded; unknown = absent. Source "
             "span is the exact text the value was read from.") \
        .classes("mi-muted text-sm")


def per_field_quality(state, filt=""):
    """Knowledge-Catalog-style per-field quality rows (own data only)."""
    if not state.dims:
        return
    for pf in state.dims["per_field"]:
        f = pf["field"]
        if filt and filt.lower() not in f.lower():
            continue
        q = pf["validity_pct"] if pf["validity_pct"] is not None \
            else pf["completeness_pct"]
        with ui.element("div").classes("mi-card w-full"):
            with ui.row().classes("w-full items-center gap-3 flex-wrap"):
                with ui.row().classes("items-center gap-2 w-48"):
                    ui.icon("text_fields").style("color: var(--muted)")
                    ui.label(f).classes("font-bold underline")
                ui.label(TYPE_LABELS.get(f, f.title())).classes("mi-pill") \
                    .style("--pill: var(--blue)")
                req = f in mi.REQUIRED_FIELDS
                ui.label("Required" if req else "Optional") \
                    .classes("mi-pill").style(
                        "--pill: var(--red)" if req
                        else "--pill: var(--accent)")
                with ui.row().classes("items-center gap-2 flex-1 "
                                      "min-w-[180px]"):
                    with ui.element("div").classes("mi-qbar flex-1"):
                        ui.element("div").classes("mi-qbar-fill").style(
                            f"width: {q:.0f}%")
                    ui.label(f"{'↗' if q >= 98 else '↘'} {q:.0f}%") \
                        .classes("mi-chip").style(
                            "color: var(--green)" if q >= 98
                            else "color: var(--red)")
                ui.label(f"{f.replace('_', ' ').title()} Valid "
                         f"{pf['validity_pct']:.0f}%"
                         if pf["validity_pct"] is not None
                         else f"{f.title()} Valid —").classes("mi-chip")
                ui.label(f"Completeness {pf['completeness_pct']:.0f}%") \
                    .classes("mi-chip")
                if pf["uniqueness_pct"] is not None:
                    ui.label(f"Uniqueness {pf['uniqueness_pct']:.0f}%") \
                        .classes("mi-chip")


# ---------------------------------------------------------------------------
# App shell: header + two-tier drawer (expanded menu / mini icon rail)
# ---------------------------------------------------------------------------

def shell(state, title, active):
    theme = theme_of(state)
    ui.add_head_html(f"<style>{build_css(state.theme, state.anim)}</style>")
    dm = ui.dark_mode(theme["dark"])
    ui.colors(primary=theme["accent"])

    drawer_box = {}

    def render_menu():
        box = drawer_box["box"]
        box.clear()
        with box:
            if state.mini:
                _render_rail(state, toggle_mini)
            else:
                _render_full_menu(state, active, toggle_mini)

    def toggle_mini():
        state.mini = not state.mini
        d = drawer_box["drawer"]
        if state.mini:
            d.props("mini mini-width=76")
            d.classes(add="mi-rail-mode")
        else:
            d.props(remove="mini")
            d.classes(remove="mi-rail-mode")
        render_menu()

    with ui.header().classes("mi-header"):
        with ui.row().classes("w-full items-center gap-2 px-2"):
            ui.button(icon="menu",
                      on_click=lambda: drawer_box["drawer"].toggle()) \
                .props("flat round aria-label=\"Toggle navigation drawer\"")
            ui.label("Messy Intelligence").classes("text-lg font-extrabold")
            ui.label(f"/ {title}").classes("mi-muted")
            ui.space()
            ui.label("Animations").classes("mi-muted text-sm")
            ui.switch(value=state.anim, on_change=lambda e: (
                setattr(state, "anim", bool(e.value)),
                ui.run_javascript(
                    "document.getElementById('mi-anim-off')?.remove();"
                    + ("" if e.value else
                       "const s=document.createElement('style');"
                       "s.id='mi-anim-off';"
                       "s.textContent='*{animation:none!important;"
                       "transition:none!important}';"
                       "document.head.appendChild(s);"))))
            ui.select({k: t["label"] for k, t in THEMES.items()},
                      value=state.theme, label="Theme",
                      on_change=lambda e: (
                          setattr(state, "theme", e.value),
                          ui.navigate.reload())) \
                .props("dense outlined").classes("w-52")

    with ui.left_drawer(value=True, fixed=True, bordered=True) as drawer:
        drawer_box["drawer"] = drawer
        if state.mini:
            drawer.props("mini mini-width=76")
            drawer.classes(add="mi-rail-mode")
        box = ui.column().classes("w-full gap-1 p-2")
        drawer_box["box"] = box
        with box:
            if state.mini:
                _render_rail(state, toggle_mini)
            else:
                _render_full_menu(state, active, toggle_mini)

    return dm


def _render_full_menu(state, active, toggle_mini):
    with ui.element("div").classes("mi-drawer-head w-full"):
        with ui.row().classes("w-full items-center gap-2"):
            with ui.element("div").style(
                    "width:38px;height:38px;border-radius:10px;"
                    "background:rgba(255,255,255,.22);display:flex;"
                    "align-items:center;justify-content:center;"
                    "font-weight:800;font-size:1.1rem"):
                ui.label("M")
            with ui.column().classes("gap-0"):
                ui.label("Messy Intelligence").classes("font-extrabold")
                ui.label("Messy data to business answers").classes(
                    "text-xs").style("color:#E9D5FF")
            ui.space()
            ui.button(icon="chevron_left", on_click=toggle_mini) \
                .props("flat round dense color=white")
    ui.button("Collapse to icon rail", icon="chevron_left",
              on_click=toggle_mini).props("flat dense").classes(
                  "w-full mi-navbtn")
    for group, items in NAV:
        with ui.expansion(group.title(), icon="folder_open",
                          value=(PATH_GROUP.get(active) == group
                                 or group == "INPUT")).classes("w-full"):
            for label, path, icon in items:
                with ui.row().classes(
                        "w-full items-center gap-2 px-2 py-1 cursor-pointer "
                        + ("mi-nav-active" if path == active else
                           "mi-navbtn")) \
                        .on("click", lambda p=path: ui.navigate.to(p)):
                    ui.icon(icon)
                    ui.label(label)
    ui.separator()
    with ui.row().classes("w-full items-center gap-2 px-1"):
        with ui.element("div").classes("mi-avatar"):
            ui.label("J")
        with ui.column().classes("gap-0"):
            ui.label("Jahin").classes("font-bold text-sm")
            ui.label("Local workspace").classes("mi-muted text-xs")
    if state.has_data:
        ui.label(f"{len(state.df)} records organised · "
                 f"{state.summary.get('total', 0)} discrepancies") \
            .classes("mi-muted text-xs px-1")


def _render_rail(state, toggle_mini):
    """Mini mode: slim icon rail only (Quasar drawer mini mode)."""
    with ui.column().classes("w-full items-center gap-1"):
        with ui.element("div").style(
                "width:38px;height:38px;border-radius:10px;"
                "background:rgba(255,255,255,.22);display:flex;"
                "align-items:center;justify-content:center;"
                "font-weight:800;font-size:1.1rem;color:#FFFFFF"):
            ui.label("M")
        exp = ui.button(icon="chevron_right", on_click=toggle_mini) \
            .props("flat round dense color=white")
        exp.tooltip("Expand sidebar")
        for _group, items in NAV:
            for label, path, icon in items:
                b = ui.button(icon=icon,
                              on_click=lambda p=path: ui.navigate.to(p)) \
                    .props("flat round color=white")
                b.tooltip(label)
        ui.space()
        with ui.element("div").style(
                "width:34px;height:34px;border-radius:999px;"
                "background:rgba(255,255,255,.25);display:flex;"
                "align-items:center;justify-content:center;"
                "font-weight:800;color:#FFFFFF"):
            ui.label("J")


def page_frame(state, title, active):
    shell(state, title, active)
    return ui.column().classes(
        "w-full max-w-[1440px] mx-auto p-4 gap-4")


# ---------------------------------------------------------------------------
# Page 1 — Messy Input
# ---------------------------------------------------------------------------

@ui.page("/")
def page_input():
    state = get_state()
    with page_frame(state, "Messy Input", "/"):
        ui.label("Step 1 · Messy Input").classes("text-2xl font-extrabold")
        ui.label("Paste data exactly as it was written — notebook lines, "
                 "chat messages, receipt scraps. No columns, no template. "
                 "A paragraph can hold several transactions; the engine "
                 "splits them.").classes("mi-muted")
        with ui.element("div").classes("mi-card w-full"):
            with ui.row().classes("items-start gap-2 flex-wrap"):
                ui.icon("block").style("color: var(--red)")
                ui.label("What it refuses to do: it never guesses a "
                         "missing amount, date, person or status — "
                         "unknown stays unknown, inferred values are "
                         "labelled and excluded from KPIs, and every "
                         "value shows the exact source text it came "
                         "from. No OCR, no LLM extraction.") \
                    .classes("text-sm flex-1 min-w-[260px]")
            ui.label("First value in one click: Sample A organises "
                     "immediately; Sample B contains an unrecognised "
                     "shorthand cluster to demo teaching a pattern.") \
                .classes("mi-muted text-sm")
        with ui.element("div").classes("mi-card w-full"):
            ta = ui.textarea(
                label="Messy data",
                placeholder="Rahim Uddin, 12/03/2026 paid 4,500tk for 3x "
                            "Wireless Mouse order #A-1023 phone "
                            "01712-345678",
                value=state.raw_text).classes("w-full").props("rows=12")

            async def on_upload(e):
                try:
                    import inspect
                    data = e.file.read()
                    if inspect.isawaitable(data):
                        data = await data
                    text = mi.entries_from_upload(e.file.name, data)
                except Exception as exc:  # unreadable file: say so
                    ui.notify(f"Could not read {e.file.name}: {exc}",
                              type="negative")
                    return
                if text.strip():
                    state.upload_names.append(e.file.name)
                    ta.value = (ta.value.rstrip() + "\n" + text).strip()
                    ui.notify(f"Added entries from {e.file.name}")
                else:
                    ui.notify(f"No entries found in {e.file.name}",
                              type="warning")

            ui.upload(on_upload=on_upload, multiple=True,
                      auto_upload=True, label="Upload .txt / .csv / .xlsx "
                      "(multiple files allowed)") \
                .props("accept=.txt,.csv,.xlsx").classes("w-full")
            if state.upload_names:
                ui.label("Uploaded: " + ", ".join(state.upload_names)) \
                    .classes("mi-muted text-sm")
            with ui.row().classes("w-full items-end gap-3 flex-wrap"):
                ref = ui.input("Reference date for 'yesterday' / 'today' "
                               "(YYYY-MM-DD)",
                               value=state.ref_date_text).classes("w-64")

                def load_sample():
                    ta.value = SAMPLE_PATH.read_text(encoding="utf-8")
                    ui.notify("Bundled sample loaded — 30 messy entries "
                              "with planted problems")

                ui.button("Load the bundled sample", icon="science",
                          on_click=load_sample).props("outline")

                def load_sample_b():
                    ta.value = SAMPLE_B_PATH.read_text(encoding="utf-8")
                    ui.notify("Sample B loaded — 5 shorthand records "
                              "with unknown amounts; organise, then "
                              "teach on the Patterns page")

                ui.button("Load Sample B (teach demo)", icon="school",
                          on_click=load_sample_b).props("outline")

                def organise():
                    state.raw_text = ta.value or ""
                    state.ref_date_text = ref.value or ""
                    if not state.raw_text.strip():
                        ui.notify("Paste some data or load the sample "
                                  "first", type="warning")
                        return
                    try:
                        n = state.organise(state.raw_text)
                    except ValueError:
                        ui.notify("Reference date must be YYYY-MM-DD",
                                  type="negative")
                        return
                    ui.notify(f"{n} records organised · "
                              f"{state.summary.get('total', 0)} "
                              f"discrepancies found")
                    ui.navigate.to("/data")

                ui.button("Organise this data", icon="auto_fix_high",
                          on_click=organise)

                def organise_sample_a():
                    ta.value = SAMPLE_PATH.read_text(encoding="utf-8")
                    organise()

                ui.button("Sample A — organise now", icon="bolt",
                          on_click=organise_sample_a).props("outline")
        ui.label("Next step → Patterns, if you want to teach the system "
                 "your own formats first.").classes("mi-muted text-sm")


# ---------------------------------------------------------------------------
# Page 2 — Patterns
# ---------------------------------------------------------------------------

@ui.page("/patterns")
def page_patterns():
    state = get_state()
    with page_frame(state, "Patterns", "/patterns"):
        ui.label("Step 2 · Patterns").classes("text-2xl font-extrabold")
        ui.label("Every category has a format. Use the built-ins, or "
                 "teach your own by format tokens, by example, or with a "
                 "raw regex. Custom patterns are tried first when "
                 "organising.").classes("mi-muted")
        ui.label("Desktop-first: pattern teaching needs a wide screen; "
                 "the Review Queue and KPI Dashboard remain usable on "
                 "narrow screens.").classes("mi-muted text-sm")

        with ui.element("div").classes("mi-card w-full"):
            ui.label("Built-in patterns").classes("text-lg font-bold")
            rows = [{"field": f, "description": p["description"],
                     "regex": p["regex"][:80] + "…"}
                    for f, p in mi.BUILTIN_PATTERNS.items()]
            ui.table(columns=[
                {"name": "field", "label": "Field", "field": "field",
                 "align": "left"},
                {"name": "description", "label": "Description",
                 "field": "description", "align": "left"},
                {"name": "regex", "label": "Pattern (truncated)",
                 "field": "regex", "align": "left"},
            ], rows=rows, pagination={"rowsPerPage": 12}).classes("w-full")

        with ui.element("div").classes("mi-card w-full"):
            ui.label("Add a custom pattern").classes("text-lg font-bold")
            with ui.row().classes("w-full gap-3 flex-wrap"):
                p_name = ui.input("Pattern name").classes("w-52")
                p_field = ui.select(mi.FIELD_COLUMNS, label="Target field",
                                    value="date").classes("w-44")
                p_source = ui.select(
                    {"format": "By format tokens (DD/MM/YYYY, First Last)",
                     "example": "By example (type one real value)",
                     "regex": "Raw regex"},
                    label="Teach by", value="format").classes("w-80")
                p_text = ui.input("Format / example / regex").classes(
                    "flex-1 min-w-[220px]")

            custom_box = ui.column().classes("w-full gap-1")

            def render_custom():
                custom_box.clear()
                with custom_box:
                    if not state.custom_patterns:
                        ui.label("No custom patterns yet.").classes(
                            "mi-muted text-sm")
                    for i, cp in enumerate(state.custom_patterns):
                        with ui.row().classes(
                                "w-full items-center gap-2"):
                            ui.label(f"{cp.name} → {cp.field} "
                                     f"({cp.source}: {cp.source_text})") \
                                .classes("text-sm")
                            ui.space()
                            ui.button(
                                icon="delete",
                                on_click=lambda i=i: (
                                    state.custom_patterns.pop(i),
                                    render_custom())) \
                                .props("flat round dense")

            preview_label = ui.label("").classes("text-sm mi-muted")

            def add_pattern():
                try:
                    cp = mi.make_custom_pattern(
                        p_name.value or "custom", p_field.value,
                        p_source.value, p_text.value or "")
                except Exception as exc:
                    ui.notify(f"Pattern rejected: {exc}", type="negative")
                    return
                # Phase 2: dry-run preview + replay gate on current
                # text before committing; blocked = not added.
                if (state.raw_text or "").strip():
                    prev = mi.preview_pattern(
                        cp, state.raw_text, state.custom_patterns)
                    c = prev["counts"]
                    preview_label.text = (
                        f"Preview: {c['matches']} match(es), "
                        f"{c['new_fills']} new fill(s), "
                        f"{c['accepted_conflicts']} accepted-field "
                        f"conflict(s), {c['near_misses']} near-miss(es)")
                    gate = mi.replay_gate(cp, state.raw_text,
                                          state.custom_patterns,
                                          corrections=state.corrections)
                    if gate["verdict"] == "blocked":
                        ui.notify(
                            "Replay gate blocked this pattern: it would "
                            f"change {gate['counts']['regressions']} "
                            "previously-filled field(s). Preview above; "
                            "pattern NOT added.", type="negative")
                        return
                state.pattern_history.append(
                    [p.to_dict() for p in state.custom_patterns])
                state.custom_patterns.append(cp)
                ui.notify(f"Pattern '{cp.name}' added "
                          f"({cp.priority_class}, v{cp.version})")
                render_custom()

            def undo_pattern():
                if not state.pattern_history:
                    ui.notify("Nothing to undo")
                    return
                dicts = state.pattern_history.pop()
                state.custom_patterns = [
                    mi.CustomPattern.from_dict(d) for d in dicts]
                ui.notify("Pattern change undone")
                render_custom()

            def teach_sample_b():
                # One-click demo of preview + replay gate + undo:
                # fills the form with the Sample B shorthand pattern
                # and runs the same gated add path as manual entry.
                p_name.value = "colon-amount"
                p_field.value = "amount"
                p_source.value = "regex"
                p_text.value = '::\\s*([\\d,]+)\\s*::'
                add_pattern()
                if state.raw_text.strip() and state.custom_patterns:
                    n = state.organise(state.raw_text)
                    ui.notify(f"Re-organised {n} records with the "
                              f"taught pattern — check Review Queue / "
                              f"KPI Dashboard; Undo removes it")

            with ui.row().classes("gap-2 flex-wrap"):
                ui.button("Teach Sample B pattern (preview + gate)",
                          icon="school", on_click=teach_sample_b) \
                    .props("outline")
                ui.button("Preview + add pattern", icon="add",
                          on_click=add_pattern)
                ui.button("Undo pattern change", icon="undo",
                          on_click=undo_pattern)
            render_custom()

        with ui.element("div").classes("mi-card w-full"):
            ui.label("Failure lane — teach from the biggest shape "
                     "cluster").classes("text-lg font-bold")
            if (state.raw_text or "").strip():
                lane = mi.failure_lane(state.raw_text,
                                       state.custom_patterns or None)
                if not lane:
                    ui.label("No unrecognised / low-confidence "
                             "clusters.").classes("mi-muted text-sm")
                for cl in lane[:8]:
                    ui.label(
                        f"{cl['count']} record(s) · shape "
                        f"{cl['signature']} · missing "
                        f"{cl['missing_fields']} · low "
                        f"{cl['low_fields']} · e.g. "
                        f"{cl['examples'][0][:90]}").classes("text-sm")
            else:
                ui.label("Organise some text first; unrecognised "
                         "records cluster here by shape.").classes(
                    "mi-muted text-sm")

        with ui.element("div").classes("mi-card w-full"):
            ui.label("Test a pattern / detect a value").classes(
                "text-lg font-bold")
            with ui.row().classes("w-full gap-3 flex-wrap items-end"):
                t_sample = ui.input("Sample string").classes("flex-1 "
                                                              "min-w-[220px]")
                t_result = ui.label("").classes("font-bold")

                def run_test():
                    if state.custom_patterns:
                        res = state.custom_patterns[-1].test(
                            t_sample.value or "")
                        t_result.text = (
                            f"Custom pattern matched: {res['match']}"
                            if res["matched"] else
                            "Custom pattern: no match")
                    else:
                        res = mi.test_pattern(
                            mi.BUILTIN_PATTERNS["date"]["regex"],
                            t_sample.value or "")
                        t_result.text = (
                            f"Built-in date pattern matched: {res['match']}"
                            if res["matched"] else
                            "Built-in date pattern: no match")

                ui.button("Test pattern", icon="play_arrow",
                          on_click=run_test)
            with ui.row().classes("w-full gap-3 flex-wrap items-end"):
                d_value = ui.input("Single value to classify").classes(
                    "flex-1 min-w-[220px]")
                d_result = ui.label("").classes("font-bold")

                def run_detect():
                    t, c = mi.detect_type(d_value.value or "")
                    d_result.text = f"Detected type: {t} · confidence {c:.2f}"

                ui.button("Detect type", icon="search",
                          on_click=run_detect)


# ---------------------------------------------------------------------------
# Page 3 — Organised Data (table, field detail, corrections)
# ---------------------------------------------------------------------------

@ui.page("/data")
def page_data():
    state = get_state()
    with page_frame(state, "Organised Data", "/data"):
        ui.label("Step 3 · Organised Data").classes(
            "text-2xl font-extrabold")
        if not state.has_data:
            need_data()
            return

        with ui.dialog() as dialog, ui.card().classes(
                "w-[760px] max-w-[94vw]"):
            detail_box = ui.column().classes("w-full gap-2")
            with ui.row().classes("w-full"):
                ui.space()
                ui.button(icon="close", on_click=dialog.close) \
                    .props("flat round dense")

        def open_entry(entry_no):
            detail_box.clear()
            with detail_box:
                ui.label(f"Entry {entry_no} — field detail").classes(
                    "text-lg font-bold")
                field_detail(state, int(entry_no))
                ui.separator()
                ui.label("Correct a value (saved to the corrections "
                         "log — no rule ever changes itself)").classes(
                             "font-bold")
                idx = int(entry_no) - 1
                row = state.df.iloc[idx]
                inputs = {}
                with ui.grid(columns=2).classes("w-full gap-2"):
                    for f in mi.FIELD_COLUMNS:
                        inputs[f] = ui.input(
                            f, value=fmt_val(row.get(f))).classes("w-full")

                def save():
                    changed = 0
                    for f, inp in inputs.items():
                        old = fmt_val(row.get(f))
                        new = (inp.value or "").strip()
                        if new != old:
                            state.df.at[state.df.index[idx], f] = \
                                new or None
                            state.corrections.append({
                                "entry_no": int(entry_no), "field": f,
                                "old": old, "new": new})
                            changed += 1
                    if changed:
                        state.refresh_derived()
                        ui.notify(f"{changed} correction(s) logged")
                        dialog.close()
                        ui.navigate.reload()
                    else:
                        ui.notify("Nothing changed")

                ui.button("Save corrections", icon="save", on_click=save)

        @ui.refreshable
        def body():
            audit = state.audit
            with ui.row().classes("w-full gap-3 flex-wrap"):
                stat_card("Records", f"{len(state.df):,}", tint_var="--blue",
                          icon="table_chart", delay=0)
                stat_card("Avg confidence",
                          f"{audit.get('avg_confidence', '—')}",
                          tint_var="--accent", icon="verified", delay=60)
                stat_card("Entries with low-confidence fields",
                          f"{audit.get('entries_with_low_confidence', 0)}",
                          tint_var="--amber", icon="warning", delay=120)
                stat_card("Field types detected",
                          f"{len(audit.get('detected_types', []))}",
                          tint_var="--purple", icon="category", delay=180)
            with ui.element("div").classes("mi-card w-full"):
                ui.label("Clean table — click a row for field detail "
                         "and corrections").classes("font-bold")
                cols = [c for c in DISPLAY_COLS if c in state.df.columns]
                columns = [{"name": c,
                            "label": c.replace("_", " ").title(),
                            "field": c, "align": "left", "sortable": True}
                           for c in cols]
                rows = [{c: (round(float(r[c]), 2)
                             if c == "avg_confidence"
                             and pd.notna(r[c]) else fmt_val(r[c]))
                         for c in cols}
                        for _, r in state.df.iterrows()]
                t = ui.table(columns=columns, rows=rows,
                             pagination={"rowsPerPage": 15}) \
                    .classes("w-full")
                t.on("rowClick",
                     lambda e: open_entry(e.args[1]["entry_no"]))
            low = state.df[state.df["low_confidence_fields"].astype(str)
                           .str.strip() != ""]
            if len(low):
                with ui.element("div").classes("mi-card w-full"):
                    ui.label(f"Low-confidence fields to confirm "
                             f"({len(low)} entries)").classes("font-bold")
                    for _, r in low.iterrows():
                        with ui.expansion(
                                f"Entry {int(r['entry_no'])}: "
                                f"{r['low_confidence_fields']}",
                                icon="warning"):
                            field_detail(state, int(r["entry_no"]))
            with ui.row().classes("gap-2"):
                csv_bytes = state.df[cols].to_csv(index=False) \
                    .encode("utf-8")
                ui.button("Download clean CSV", icon="download",
                          on_click=lambda: ui.download(
                              csv_bytes, "messy_intelligence_clean.csv"))
                if state.corrections:
                    corr = pd.DataFrame(state.corrections).to_csv(
                        index=False).encode("utf-8")
                    ui.button("Download corrections log", icon="history",
                              on_click=lambda c=corr: ui.download(
                                  c, "corrections_log.csv"))

        body()


# ---------------------------------------------------------------------------
# Page 3b — Review Queue (Phase 3: risk-ordered, filterable)
# ---------------------------------------------------------------------------

def _highlighted_raw(item):
    """Raw source text with the evidence span marked (bold+underline
    via .mi-span, not colour-only). Escaped — raw text is user data."""
    import html as _html
    raw = item.get("raw_text") or ""
    s, e = item.get("span_start"), item.get("span_end")
    if s is None or e is None or not (0 <= int(s) < int(e) <= len(raw)):
        return _html.escape(raw)
    return (_html.escape(raw[:int(s)])
            + f'<mark class="mi-span">{_html.escape(raw[int(s):int(e)])}'
              f'</mark>'
            + _html.escape(raw[int(e):]))


@ui.page("/review")
def page_review():
    state = get_state()
    with page_frame(state, "Review Queue", "/review"):
        ui.label("Review Queue").classes("text-2xl font-extrabold")
        ui.label("Ordered by risk = severity × (1 − heuristic "
                 "confidence). Confidence is uncalibrated; the order "
                 "is a triage aid, not a probability. Status is "
                 "always icon + text, never colour-only.") \
            .classes("mi-muted text-sm")
        if not state.has_data:
            need_data()
            return
        queue = mi.review_queue(state.df, state.metas, state.issues)
        counts = {}
        for i in queue:
            counts[i["category"]] = counts.get(i["category"], 0) + 1
        ui.label(f"{len(queue)} review items · "
                 + " · ".join(f"{k}: {v}" for k, v in
                              sorted(counts.items()))) \
            .classes("mi-chip")
        filters = {}
        with ui.row().classes("gap-3 flex-wrap"):
            for cat, lab in (("unknown", "Unknown"),
                             ("low_confidence", "Low confidence"),
                             ("inferred", "Inferred"),
                             ("discrepancy", "Discrepancy")):
                filters[cat] = ui.checkbox(lab, value=True)
        box = ui.column().classes("w-full gap-2")

        def draw():
            box.clear()
            include = [c for c, cb in filters.items() if cb.value]
            items = [i for i in queue if i["category"] in include]
            with box:
                if not items:
                    ui.label("No items in the selected categories.") \
                        .classes("mi-muted")
                for item in items[:60]:
                    with ui.element("div").classes("mi-card w-full"):
                        with ui.row().classes(
                                "w-full items-center gap-2 flex-wrap"):
                            ui.icon(item["icon"]).style(
                                "color: var(--amber)")
                            ui.label(item["label"]).classes("font-bold")
                            ui.label(f"Entry {item['entry_no']} · "
                                     f"{item['field']} · risk "
                                     f"{item['risk']:.2f} · severity "
                                     f"{item['severity']} · confidence "
                                     f"{item['confidence']:.2f}") \
                                .classes("mi-chip")
                            if item.get("provenance_class"):
                                ui.label(
                                    f"Provenance: "
                                    f"{item['provenance_class']}") \
                                    .classes("mi-chip")
                            if item.get("rule_id"):
                                ui.label(f"Rule: {item['rule_id']}") \
                                    .classes("mi-chip")
                        if item.get("value") is not None:
                            ui.label(f"Value: {fmt_val(item['value'])}") \
                                .classes("text-sm")
                        ui.label(item["detail"]).classes("text-sm")
                        if item.get("raw_text"):
                            ui.html(_highlighted_raw(item)) \
                                .classes("mi-raw text-sm")

        for cb in filters.values():
            cb.on_value_change(lambda e: draw())
        draw()


# ---------------------------------------------------------------------------
# Page 4 — Dataset Quality (Knowledge-Catalog-style layout, own data)
# ---------------------------------------------------------------------------

@ui.page("/dataset-quality")
def page_dataset_quality():
    state = get_state()
    theme = theme_of(state)
    with page_frame(state, "Dataset Quality", "/dataset-quality"):
        ui.label("Home › Datasets › Organised Records").classes(
            "mi-muted text-sm")
        with ui.row().classes("items-center gap-3"):
            with ui.element("div").style(
                    "width:44px;height:44px;border-radius:12px;"
                    "background:color-mix(in srgb, var(--accent) 18%, "
                    "var(--surface));display:flex;align-items:center;"
                    "justify-content:center"):
                ui.icon("fact_check").classes("text-2xl").style(
                    "color: var(--accent)")
            ui.label("Organised Records").classes("text-2xl font-extrabold")
        if not state.has_data:
            need_data()
            return
        dims = state.dims
        with ui.tabs().classes("w-full") as tabs:
            t_over = ui.tab("Overview")
            t_prof = ui.tab("Profile")
            t_dq = ui.tab("Data Quality")
            t_prev = ui.tab("Data Preview")
            t_prov = ui.tab("Provenance")
        with ui.tab_panels(tabs, value=t_dq).classes("w-full"):
            with ui.tab_panel(t_over):
                with ui.row().classes("w-full gap-3 flex-wrap"):
                    stat_card("Records", f"{len(state.df):,}",
                              tint_var="--blue", icon="table_chart")
                    stat_card("Attributes",
                              f"{len(dims['per_field'])}",
                              tint_var="--purple", icon="view_column")
                    stat_card("Overall data quality",
                              f"{dims['overall']:.0f}%",
                              tint_var="--amber", icon="donut_large")
                    stat_card("Discrepancies",
                              f"{state.summary.get('total', 0)}",
                              tint_var="--red", icon="warning")
            with ui.tab_panel(t_prof):
                rows = [{"field": pf["field"], "filled": pf["filled"],
                         "records": pf["records"],
                         "completeness": f"{pf['completeness_pct']:.0f}%"}
                        for pf in dims["per_field"]]
                ui.table(columns=[
                    {"name": n, "label": n.title(), "field": n,
                     "align": "left"}
                    for n in ("field", "filled", "records",
                              "completeness")],
                    rows=rows, pagination={"rowsPerPage": 20}) \
                    .classes("w-full")
            with ui.tab_panel(t_dq):
                # ---- four top cards (own numbers only) ----
                with ui.row().classes("w-full gap-3 flex-wrap"):
                    with ui.element("div").classes(
                            "mi-card mi-lift flex-1 min-w-[230px]"):
                        ui.label("Data Quality").classes("mi-stat-label")
                        conf_by_date = state.df.copy()
                        conf_by_date["date_p"] = pd.to_datetime(
                            conf_by_date["date"], errors="coerce")
                        conf_by_date = conf_by_date.dropna(
                            subset=["date_p"])
                        if conf_by_date["date_p"].nunique() >= 2:
                            g = conf_by_date.groupby(
                                conf_by_date["date_p"].dt.strftime(
                                    "%Y-%m-%d"))["avg_confidence"].mean()
                            fig = go.Figure(go.Scatter(
                                x=list(g.index), y=list(g.values),
                                mode="lines+markers", fill="tozeroy",
                                line=dict(color=theme["accent"])))
                            fig.update_layout(
                                xaxis=dict(visible=False),
                                yaxis=dict(visible=False, range=[0, 1]))
                            ui.plotly(themed(fig, theme, height=80))
                        ui.label(f"{dims['overall']:.0f}%").classes(
                            "mi-stat-value")
                        ui.label(f"{dims['checks_passing']} of "
                                 f"{dims['checks_total']} checks passing") \
                            .classes("mi-stat-sub")
                    with ui.element("div").classes(
                            "mi-card mi-lift flex-1 min-w-[230px]"):
                        ui.label("Anomaly Detection").classes(
                            "mi-stat-label")
                        with ui.row().classes("items-center gap-2"):
                            ui.icon("warning").classes("text-3xl").style(
                                "color: var(--amber)")
                            ui.label(f"{state.summary.get('total', 0)} "
                                     f"Issues").classes("mi-stat-value")
                        ui.button("Open Investigations",
                                  icon="manage_search",
                                  on_click=lambda: ui.navigate.to(
                                      "/investigations")).props("flat")
                    with ui.element("div").classes(
                            "mi-card mi-lift flex-1 min-w-[230px]"):
                        ui.label("Records").classes("mi-stat-label")
                        ui.label(f"{len(state.df):,}").classes(
                            "mi-stat-value")
                        ui.label(f"avg confidence "
                                 f"{state.audit.get('avg_confidence')}") \
                            .classes("mi-stat-sub")
                    with ui.element("div").classes(
                            "mi-card mi-lift flex-1 min-w-[230px]"):
                        ui.label("Attributes").classes("mi-stat-label")
                        ui.label(f"{len(dims['per_field'])}").classes(
                            "mi-stat-value")
                        ui.label("tracked fields").classes("mi-stat-sub")
                # ---- search + per-field quality table ----
                search = ui.input("Search attributes").classes(
                    "w-full max-w-md")
                box = ui.column().classes("w-full gap-2")
                with box:
                    per_field_quality(state)
                search.on_value_change(
                    lambda e: (box.clear(),
                               _refill(box, state, e.value or "")))
            with ui.tab_panel(t_prev):
                table_from_df(state.df,
                              [c for c in DISPLAY_COLS
                               if c in state.df.columns])
            with ui.tab_panel(t_prov):
                sel = ui.select(
                    [int(x) for x in state.df["entry_no"]],
                    label="Entry", value=int(state.df["entry_no"]
                                             .iloc[0])).classes("w-40")
                prov_box = ui.column().classes("w-full")
                with prov_box:
                    field_detail(state, int(state.df["entry_no"].iloc[0]))
                sel.on_value_change(lambda e: (
                    prov_box.clear(),
                    _refill_prov(prov_box, state, e.value)))


def _refill(box, state, filt):
    with box:
        per_field_quality(state, filt)


def _refill_prov(box, state, entry_no):
    with box:
        field_detail(state, int(entry_no))


# ---------------------------------------------------------------------------
# Page 5 — KPI Dashboard
# ---------------------------------------------------------------------------

@ui.page("/dashboard")
def page_dashboard():
    state = get_state()
    theme = theme_of(state)
    with page_frame(state, "KPI Dashboard", "/dashboard"):
        ui.label("KPI Dashboard").classes("text-2xl font-extrabold")
        if not state.has_data:
            need_data()
            return
        k = state.kpis
        n_issues = state.summary.get("total", 0)
        with ui.row().classes("w-full gap-3 flex-wrap"):
            stat_card("Total Amount", fmt_money(k.get("total_amount")),
                      f"across {k.get('amount_count', 0)} entries",
                      "--accent", "payments", 0)
            stat_card("Records", f"{k.get('record_count', 0):,}",
                      "organised entries", "--blue", "table_chart", 60)
            stat_card("Avg Amount", fmt_money(k.get("avg_amount")),
                      "per entry with an amount", "--purple",
                      "functions", 120)
            stat_card("Total Quantity", fmt_val(k.get("total_quantity")),
                      "units recorded", "--green", "inventory_2", 180)
            stat_card("Discrepancies", f"{n_issues}",
                      "needs review" if n_issues else "none found",
                      "--red", "warning", 240)
        with ui.element("div").classes("mi-card w-full text-center"):
            ui.label("TOTAL AMOUNT").classes("mi-stat-label")
            ui.label(fmt_money(k.get("total_amount"))).classes(
                "mi-grad-text text-5xl font-extrabold")
            tops = " · ".join(
                f"{lbl}: {k[key]}" for lbl, key in (
                    ("Top product", "top_product"),
                    ("Top category", "top_category"),
                    ("Top person", "top_person"),
                    ("Top city", "top_city")) if key in k)
            if tops:
                ui.label(tops).classes("mi-muted")
            cov = k.get("amount_coverage") or {}
            rng = k.get("total_amount_range")
            if cov:
                ui.label(
                    f"Coverage: {cov['admitted']} of {cov['records']} "
                    f"records contribute an admitted amount · "
                    f"excluded inferred: {cov['excluded_inferred']} · "
                    f"present but not admitted: "
                    f"{cov['present'] - cov['admitted']}") \
                    .classes("mi-muted text-sm")
            if rng:
                ui.label(f"Range over open discrepancies: "
                         f"{fmt_money(rng[0])} – {fmt_money(rng[1])} "
                         f"(duplicates/mismatches unresolved)") \
                    .classes("mi-muted text-sm")
            reg = mi.KPI_REGISTRY.get("total_amount", {})
            if reg:
                ui.label(f"Definition: {reg['formula']} · denominator: "
                         f"{reg['denominator']} · excluded: "
                         f"{reg['excluded']}") \
                    .classes("mi-muted text-sm")
        drill = mi.kpi_drilldown(state.df, state.metas, "amount")
        with ui.expansion(
                f"KPI drill-down — {len(drill['contributing'])} "
                f"contributing rows, {len(drill['excluded'])} excluded",
                icon="manage_search").classes("w-full mi-card"):
            ui.label("Each row traces to its exact source span "
                     "(highlighted in the Review Queue).").classes(
                         "mi-muted text-sm")
            rows = [{"entry": r["entry_no"],
                     "amount": fmt_money(r["value"]),
                     "provenance": r["provenance_class"],
                     "rule": r["rule_id"] or "—",
                     "source_span": r["source_span"]}
                    for r in drill["contributing"]]
            ui.table(columns=[
                {"name": n, "label": n.replace("_", " ").title(),
                 "field": n, "align": "left"}
                for n in ("entry", "amount", "provenance", "rule",
                          "source_span")],
                rows=rows, pagination={"rowsPerPage": 15}) \
                .classes("w-full")
            if drill["excluded"]:
                ui.label("Excluded (inferred — never in the KPI):") \
                    .classes("font-bold")
                for r in drill["excluded"]:
                    ui.label(f"Entry {r['entry_no']}: "
                             f"{fmt_money(r['value'])} — "
                             f"{r['excluded_reason']}").classes(
                                 "text-sm")
        with ui.row().classes("gap-2"):
            ui.button("Investigate", icon="manage_search",
                      on_click=lambda: ui.navigate.to("/investigations"))
            ui.button("See rules", icon="rule",
                      on_click=lambda: ui.navigate.to("/rules")) \
                .props("outline")
            ui.button("Ask assistant", icon="smart_toy",
                      on_click=lambda: ui.navigate.to("/assistant")) \
                .props("outline")

        def chart_card(title):
            card = ui.element("div").classes("mi-card flex-1 min-w-[340px]")
            return card

        with ui.row().classes("w-full gap-3 flex-wrap"):
            with chart_card("Amount by category"):
                ui.label("Amount by category / product").classes(
                    "font-bold")
                mode = ui.toggle({"category": "By category",
                                  "product": "By product"},
                                 value="category")
                plot_box = ui.column().classes("w-full")

                def draw_donut():
                    plot_box.clear()
                    pairs = list((k.get(f"amount_by_{mode.value}")
                                  or {}).items())
                    with plot_box:
                        if pairs:
                            ui.plotly(donut_fig(pairs, theme)) \
                                .classes("w-full")
                        else:
                            ui.label("No data for this view.").classes(
                                "mi-muted")

                mode.on_value_change(lambda e: draw_donut())
                draw_donut()
            with chart_card("Amount over time"):
                ui.label("Amount over time").classes("font-bold")
                by_date = k.get("amount_by_date") or {}
                if by_date:
                    items = sorted(by_date.items())
                    fig = go.Figure(go.Scatter(
                        x=[d for d, _ in items],
                        y=[v for _, v in items], mode="lines+markers",
                        fill="tozeroy",
                        line=dict(color=theme["accent"])))
                    ui.plotly(themed(fig, theme, height=280)) \
                        .classes("w-full")
                else:
                    ui.label("No dated amounts.").classes("mi-muted")
        with ui.row().classes("w-full gap-3 flex-wrap"):
            with chart_card("Amount by person"):
                ui.label("Amount by person").classes("font-bold")
                by_person = k.get("amount_by_person") or {}
                if by_person:
                    items = sorted(by_person.items(),
                                   key=lambda kv: kv[1])[-10:]
                    fig = go.Figure(go.Bar(
                        x=[v for _, v in items],
                        y=[n for n, _ in items], orientation="h",
                        marker=dict(color=theme["slices"][1])))
                    ui.plotly(themed(fig, theme, height=280)) \
                        .classes("w-full")
                else:
                    ui.label("No per-person amounts.").classes("mi-muted")
            with chart_card("Amount by month"):
                ui.label("Amount by month").classes("font-bold")
                by_month = k.get("amount_by_month") or {}
                if by_month:
                    items = sorted(by_month.items())
                    fig = go.Figure(go.Bar(
                        x=[m for m, _ in items],
                        y=[v for _, v in items],
                        marker=dict(color=theme["slices"][2])))
                    ui.plotly(themed(fig, theme, height=280)) \
                        .classes("w-full")
                else:
                    ui.label("No monthly amounts.").classes("mi-muted")


# ---------------------------------------------------------------------------
# Page 6 — Quality Overview
# ---------------------------------------------------------------------------

@ui.page("/quality")
def page_quality():
    state = get_state()
    theme = theme_of(state)
    with page_frame(state, "Quality Overview", "/quality"):
        ui.label("Quality Overview").classes("text-2xl font-extrabold")
        if not state.has_data:
            need_data()
            return
        d = state.dims
        qs = state.qscore or {}
        if qs.get("index") is not None:
            with ui.element("div").classes("mi-card w-full"):
                with ui.row().classes("items-center gap-2 flex-wrap"):
                    ui.icon("verified").style("color: var(--accent)")
                    ui.label(f"{qs['name']}: {qs['index']:.1f}") \
                        .classes("text-xl font-extrabold")
                    ui.label("geometric mean — a failing component "
                             "cannot be averaged away; not accuracy") \
                        .classes("mi-muted text-sm")
                with ui.row().classes("gap-2 flex-wrap"):
                    for lab, key in (("Capture", "capture"),
                                     ("Evidence", "evidence"),
                                     ("Validity", "validity"),
                                     ("Consistency", "consistency")):
                        v = qs.get(key)
                        ui.label(f"{lab}: "
                                 f"{v:.1f}" if v is not None
                                 else f"{lab}: —").classes("mi-chip")
                ui.label(f"Inferred cells excluded from evidence: "
                         f"{qs.get('inferred_cells', 0)} · legacy "
                         f"arithmetic overall below is kept only for "
                         f"comparison.").classes("mi-muted text-sm")
        ui.label("Legacy dimensions — Completeness = filled cells / all tracked cells · "
                 "Consistency = records with no cross-field failure · "
                 "Uniqueness = records outside duplicate groups · "
                 "Validity = extracted values passing validation · "
                 "Overall = mean of the four.").classes("mi-muted text-sm")
        with ui.row().classes("w-full gap-3 flex-wrap"):
            with ui.element("div").classes(
                    "mi-card mi-lift flex-1 min-w-[230px]"):
                ui.label("Overall").classes("mi-stat-label")
                ui.plotly(single_donut(d["overall"],
                                       theme["vars"]["--amber"], theme)) \
                    .classes("w-full")
            for dim in ("Completeness", "Consistency", "Uniqueness",
                        "Validity"):
                hue = theme["vars"][DIM_VAR[dim]]
                with ui.element("div").classes(
                        "mi-card mi-lift flex-1 min-w-[190px]"):
                    ui.label(dim).classes("mi-stat-label")
                    ui.plotly(single_donut(d[dim.lower()], hue, theme)) \
                        .classes("w-full")
                    n_rules = sum(1 for r in state.rules
                                  if r["dimension"] == dim)
                    ui.label(f"{n_rules} rules").classes("mi-stat-sub")
        with ui.row().classes("w-full gap-3 flex-wrap"):
            stat_card("Checks run", f"{d['checks_total']:,}",
                      tint_var="--blue", icon="fact_check", delay=0)
            stat_card("Passing", f"{d['checks_passing']:,}",
                      tint_var="--green", icon="check_circle", delay=60)
            stat_card("Failing", f"{d['checks_failing']:,}",
                      tint_var="--red", icon="cancel", delay=120)
            for sev in ("Critical", "High", "Medium", "Low"):
                stat_card(f"{sev} incidents",
                          f"{d['incidents_by_severity'].get(sev, 0)}",
                          tint_var="--amber" if sev in ("High",
                                                         "Critical")
                          else "--accent", icon="warning", delay=180)
        with ui.row().classes("w-full gap-3 flex-wrap"):
            with ui.element("div").classes(
                    "mi-card flex-1 min-w-[340px]"):
                ui.label("Top affected fields").classes("font-bold")
                if d["top_affected_fields"]:
                    ui.table(columns=[
                        {"name": n, "label": n.replace("_", " ").title(),
                         "field": n, "align": "left"}
                        for n in ("field", "issues", "records_affected",
                                  "pct_records_affected")],
                        rows=d["top_affected_fields"],
                        pagination={"rowsPerPage": 10}).classes("w-full")
                else:
                    ui.label("No affected fields.").classes("mi-muted")
            with ui.element("div").classes(
                    "mi-card flex-1 min-w-[340px]"):
                ui.label("Completeness by field").classes("font-bold")
                pf = d["per_field"]
                fig = go.Figure(go.Bar(
                    x=[p["completeness_pct"] for p in pf],
                    y=[p["field"] for p in pf], orientation="h",
                    marker=dict(color=theme["accent"])))
                fig.update_layout(xaxis=dict(range=[0, 100]))
                ui.plotly(themed(fig, theme, height=320)).classes(
                    "w-full")


# ---------------------------------------------------------------------------
# Page 7 — Quality Rules
# ---------------------------------------------------------------------------

@ui.page("/rules")
def page_rules():
    state = get_state()
    with page_frame(state, "Quality Rules", "/rules"):
        if not state.has_data:
            need_data()
            return
        rules = state.rules
        failing_rules = sum(1 for r in rules if r["status"] == "Failing")
        d = state.dims
        with ui.element("div").classes("mi-hero-band w-full"):
            with ui.row().classes("w-full items-center gap-6 flex-wrap"):
                with ui.column().classes("gap-0"):
                    ui.label("Quality Rules").classes(
                        "text-2xl font-extrabold")
                    ui.label("Define, monitor and enforce data-quality "
                             "expectations across your organised data.") \
                        .classes("mi-hero-sub")
                ui.space()
                for num, lab in ((len(rules), "TOTAL RULES"),
                                 (failing_rules, "FAILING RULES"),
                                 (d["checks_total"], "TOTAL CHECKS"),
                                 (d["checks_failing"], "FAILED CHECKS")):
                    with ui.column().classes("gap-0 items-center"):
                        ui.label(f"{num:,}").classes(
                            "text-3xl font-extrabold")
                        ui.label(lab).classes("mi-hero-sub text-xs")
        with ui.row().classes("w-full gap-3 flex-wrap items-end"):
            search = ui.input("Search rules").classes("flex-1 min-w-[200px]")
            sev = ui.select(["All", "Critical", "High", "Medium", "Low"],
                            label="Severity", value="All").classes("w-40")
            dim = ui.select(["All", "Completeness", "Consistency",
                             "Uniqueness", "Validity"],
                            label="Dimension", value="All").classes("w-44")
        box = ui.column().classes("w-full")

        def draw():
            box.clear()
            q = (search.value or "").lower()
            rows = [r for r in rules
                    if (sev.value == "All" or r["severity"] == sev.value)
                    and (dim.value == "All" or r["dimension"] == dim.value)
                    and (not q or q in r["rule"].lower())]
            with box:
                t = ui.table(columns=[
                    {"name": n, "label": n.replace("_", " ").title(),
                     "field": n, "align": "left", "sortable": True}
                    for n in ("severity", "rule", "dimension", "checked",
                              "failed", "pass_rate", "status")],
                    rows=rows, pagination={"rowsPerPage": 15}) \
                    .classes("w-full")
                t.add_slot("body-cell-status", """
                    <q-td :props="props">
                      <q-badge :color="props.value == 'Passing' ? 'green'
                                        : (props.value == 'Failing'
                                           ? 'red' : 'grey')">
                        {{ props.value }}</q-badge>
                    </q-td>""")
                t.add_slot("body-cell-severity", """
                    <q-td :props="props">
                      <q-badge :color="props.value == 'High' ? 'orange'
                                        : (props.value == 'Medium'
                                           ? 'amber' : 'grey')">
                        {{ props.value }}</q-badge>
                    </q-td>""")

        search.on_value_change(lambda e: draw())
        sev.on_value_change(lambda e: draw())
        dim.on_value_change(lambda e: draw())
        draw()


# ---------------------------------------------------------------------------
# Page 8 — Investigations
# ---------------------------------------------------------------------------

@ui.page("/investigations")
def page_investigations():
    state = get_state()
    with page_frame(state, "Investigations", "/investigations"):
        ui.label("Investigations").classes("text-2xl font-extrabold")
        if not state.has_data:
            need_data()
            return
        invs = state.investigations
        n_conf = sum(1 for i in invs if i["status"] == "Confirmed error")
        with ui.row().classes("gap-2 items-center"):
            ui.label(f"{len(invs)} investigations · {n_conf} confirmed "
                     f"errors · {len(invs) - n_conf} potential anomalies") \
                .classes("mi-chip")
            ui.space()
            panels = []
            ui.button("Expand all", icon="unfold_more",
                      on_click=lambda: [p.set_value(True)
                                        for p in panels]).props("outline")
            ui.button("Collapse all", icon="unfold_less",
                      on_click=lambda: [p.set_value(False)
                                        for p in panels]).props("outline")
        for inv in invs:
            status = inv["status"]
            with ui.expansion(
                    f"Entry {inv['entry_no']} — "
                    f"{inv['type'].replace('_', ' ')} · {status} · "
                    f"{inv['severity']} · {inv.get('rule_id', '')} · "
                    f"state: {inv.get('state', '')}",
                    icon="manage_search").classes("w-full mi-card") as ex:
                panels.append(ex)
                ui.label(inv["detail"]).classes("font-bold")
                if inv["recorded"] is not None:
                    ui.table(columns=[
                        {"name": n, "label": n.title(), "field": n,
                         "align": "left"}
                        for n in ("recorded", "calculated", "difference")],
                        rows=[{"recorded": fmt_money(inv["recorded"]),
                               "calculated": fmt_money(inv["calculated"]),
                               "difference": fmt_money(inv["difference"])}],
                        pagination={"rowsPerPage": 5}).classes("w-full")
                if inv["evidence"]:
                    ui.label("Evidence").classes("font-bold")
                    ui.label(" · ".join(f"{k}: {fmt_val(v)}"
                                        for k, v in
                                        inv["evidence"].items())) \
                        .classes("text-sm")
                ui.label("Suggested checks").classes("font-bold")
                for chk in inv["suggested_checks"]:
                    ui.label(f"• {chk}").classes("text-sm")


# ---------------------------------------------------------------------------
# Page 9 — Ask Assistant (deterministic Q&A over the organised data)
# ---------------------------------------------------------------------------

SUGGESTIONS = [
    "Summarize key takeaways",
    "What is the total amount?",
    "Which product generated the most sales?",
    "Are there suspicious transactions?",
    "What are the biggest data quality problems?",
    "Show me transactions above 5000",
]


@ui.page("/assistant")
def page_assistant():
    state = get_state()
    with page_frame(state, "Ask Assistant", "/assistant"):
        ui.label("Ask Assistant").classes("text-2xl font-extrabold")
        ui.label("Assistant answers are computed live from your organised "
                 "data by the pattern + rules engine — every number is "
                 "traceable to the records shown under the answer. "
                 "Nothing is invented and no data leaves this machine.") \
            .classes("mi-muted text-sm")
        if not state.has_data:
            need_data()
            return
        chat_box = ui.column().classes("w-full gap-2")

        def render_chat():
            chat_box.clear()
            with chat_box:
                for msg in state.chat:
                    with ui.chat_message(name=msg["name"],
                                         sent=msg["sent"]):
                        ui.markdown(msg["text"])
                    if msg.get("records") is not None:
                        with ui.element("div").classes("mi-card w-full"):
                            ui.label("Supporting records").classes(
                                "font-bold text-sm")
                            table_from_df(msg["records"], page_size=5)

        def ask(question):
            q = (question or "").strip()
            if not q:
                return
            state.chat.append({"name": "You", "sent": True, "text": q,
                               "records": None})
            res = mi.answer_question(state.df, q, issues=state.issues,
                                     summary=state.summary)
            state.chat.append({"name": "Assistant", "sent": False,
                               "text": res["answer"],
                               "records": res.get("records")})
            render_chat()

        with ui.row().classes("gap-2 flex-wrap"):
            for s in SUGGESTIONS:
                ui.button(s, on_click=lambda s=s: ask(s)).props(
                    "outline rounded")
        render_chat()
        with ui.row().classes("w-full items-end gap-2"):
            inp = ui.input("Ask a question…").classes("flex-1")
            ui.button("Ask", icon="send",
                      on_click=lambda: (ask(inp.value),
                                        inp.set_value("")))
            inp.on("keydown.enter",
                   lambda: (ask(inp.value), inp.set_value("")))


# ---------------------------------------------------------------------------
# Page 10 — Reports & Downloads
# ---------------------------------------------------------------------------

@ui.page("/reports")
def page_reports():
    state = get_state()
    with page_frame(state, "Reports & Downloads", "/reports"):
        ui.label("Reports & Downloads").classes("text-2xl font-extrabold")
        if not state.has_data:
            need_data()
            return
        k, d = state.kpis, state.dims
        with ui.row().classes("w-full gap-3 flex-wrap"):
            stat_card("Records", f"{len(state.df):,}", tint_var="--blue",
                      icon="table_chart", delay=0)
            stat_card("Total Amount", fmt_money(k.get("total_amount")),
                      tint_var="--accent", icon="payments", delay=60)
            stat_card("Discrepancies",
                      f"{state.summary.get('total', 0)}",
                      tint_var="--red", icon="warning", delay=120)
            stat_card("Capture-Evidence Index",
                      f"{state.qscore['index']:.1f}"
                      if state.qscore.get("index") is not None else "—",
                      "geometric mean, not accuracy",
                      tint_var="--amber", icon="verified", delay=180)
        report = mi.build_report(state.df, state.kpis, state.issues,
                                 state.summary, state.audit)
        cols = [c for c in DISPLAY_COLS if c in state.df.columns]
        clean_csv = state.df[cols].to_csv(index=False).encode("utf-8")
        corr_csv = pd.DataFrame(
            state.corrections,
            columns=["entry_no", "field", "old", "new"]).to_csv(
                index=False).encode("utf-8")
        with ui.row().classes("gap-2 flex-wrap"):
            ui.button("Clean CSV", icon="download",
                      on_click=lambda: ui.download(
                          clean_csv, "messy_intelligence_clean.csv"))
            ui.button("Business report (.md)", icon="summarize",
                      on_click=lambda: ui.download(
                          report.encode("utf-8"),
                          "messy_intelligence_report.md"))
            ui.button("Corrections log CSV", icon="history",
                      on_click=lambda: ui.download(
                          corr_csv, "corrections_log.csv"))
            ui.button("Data dictionary CSV", icon="menu_book",
                      on_click=lambda: ui.download(
                          mi.data_dictionary_csv(
                              state.df, state.metas).encode("utf-8"),
                          "messy_intelligence_dictionary.csv"))
            ui.button("Provenance CSV (per cell)", icon="fact_check",
                      on_click=lambda: ui.download(
                          mi.provenance_csv(
                              state.df, state.metas).encode("utf-8"),
                          "messy_intelligence_provenance.csv"))
        with ui.expansion("Report preview", icon="preview").classes(
                "w-full mi-card"):
            ui.markdown(report)


if __name__ in {"__main__", "__mp_main__"}:
    import os
    import sys
    # Desktop mode: `python main.py --native` (or MI_NATIVE=1) opens the
    # app in its own native window via pywebview instead of a browser.
    _native = "--native" in sys.argv or os.environ.get("MI_NATIVE") == "1"
    ui.run(title="Messy Intelligence", port=PORT,
           storage_secret="messy-intelligence-local-demo",
           reload=False, native=_native,
           window_size=(1400, 900) if _native else None)
