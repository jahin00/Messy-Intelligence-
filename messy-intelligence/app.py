"""
Messy Intelligence — Messy Data to Business Answers
====================================================
No pre-categorised spreadsheet needed. Paste messy entries, teach the
system your patterns, and it organises everything into a clean table —
then answers business questions about it (KPIs, data-quality scores,
quality rules, investigations, and a chat assistant whose every number
is computed live from your organised data).

Honest label: this is a PATTERN + RULES engine. The assistant is a
deterministic Q&A engine over your data — no number is ever invented.
An optional user-supplied API key can only REPHRASE a computed answer;
it can never change the facts.

Run:  streamlit run app.py --server.port 8504
"""

import io
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

try:
    import streamlit.components.v1 as components
except Exception:  # pragma: no cover - components ship with streamlit
    components = None

try:
    import requests
except Exception:  # pragma: no cover - requests ships with streamlit
    requests = None

import messy_intel as mi

HERE = os.path.dirname(os.path.abspath(__file__))
st.set_page_config(page_title="Messy Intelligence", layout="wide",
                   initial_sidebar_state="expanded")

# ---------------------------------------------------------------- themes (v1.5)
# Text colour is DRIVEN BY THE THEME, never hardcoded in widgets: every
# surface/text colour below flows into CSS variables (--mi-*) and into
# the Plotly helper constants (TEXT_DARK / TEXT_MUTED / SURFACE ...).
# Contrast rule: on light themes muted text is a DARK slate (#475569 or
# darker — never light grey); on dark themes muted text is LIGHT
# (#CBD5E1 or lighter). Headings/body always use the theme text colour;
# dark themes therefore render white text, light themes dark text.
for _k, _v in (("theme_name", "Off-White"), ("anim_mode", "Full")):
    st.session_state.setdefault(_k, _v)

# === THEME TOKEN DEFINITIONS (colour self-check whitelist region) ===
THEMES = {
    "Off-White": {
        "bg": "#F7F5F0", "surface": "#FFFFFF", "surface_alt": "#FAF8F3",
        "text": "#1F2937", "muted": "#3F4A5A", "border": "#E3DED2",
        "accent": "#0F766E", "on_accent": "#FFFFFF",
        "chart_grid": "#EDE9E0", "dark": False,
        "hero_bg": "linear-gradient(115deg, #0A3527 0%, #0B4A38 55%, "
                   "#0F766E 130%)",
        "grad": "linear-gradient(90deg, #0F766E, #14B8A6, #2563EB, "
                "#7C3AED, #0F766E)",
    },
    "Snow": {
        "bg": "#F1F5F9", "surface": "#FFFFFF", "surface_alt": "#F8FAFC",
        "text": "#0F172A", "muted": "#3F4A5A", "border": "#E2E8F0",
        "accent": "#0284C7", "on_accent": "#FFFFFF",
        "chart_grid": "#E8EEF4", "dark": False,
        "hero_bg": "linear-gradient(115deg, #0A3527 0%, #0B4A38 55%, "
                   "#0F766E 130%)",
        "grad": "linear-gradient(90deg, #0284C7, #38BDF8, #2563EB, "
                "#7C3AED, #0284C7)",
    },
    "Sand": {
        "bg": "#F5EFE3", "surface": "#FFFBF2", "surface_alt": "#FAF3E3",
        "text": "#292524", "muted": "#44403C", "border": "#E7DCC4",
        "accent": "#B45309", "on_accent": "#FFFFFF",
        "chart_grid": "#EDE4CF", "dark": False,
        "hero_bg": "linear-gradient(115deg, #0A3527 0%, #0B4A38 55%, "
                   "#0F766E 130%)",
        "grad": "linear-gradient(90deg, #B45309, #D97706, #0F766E, "
                "#7C3AED, #B45309)",
    },
    "Midnight": {
        "bg": "#0F172A", "surface": "#1E293B", "surface_alt": "#273549",
        "text": "#F8FAFC", "muted": "#CBD5E1", "border": "#334155",
        "accent": "#2DD4BF", "on_accent": "#052E2B",
        "chart_grid": "#263449", "dark": True,
        "hero_bg": "linear-gradient(115deg, #06231B 0%, #0A3527 55%, "
                   "#0F766E 130%)",
        "grad": "linear-gradient(90deg, #2DD4BF, #38BDF8, #A78BFA, "
                "#34D399, #2DD4BF)",
    },
    "Forest Dark": {
        "bg": "#0C1F1A", "surface": "#16302A", "surface_alt": "#1D3A32",
        "text": "#F0FDF9", "muted": "#C4DAD2", "border": "#2A4A41",
        "accent": "#34D399", "on_accent": "#052E22",
        "chart_grid": "#1E3D34", "dark": True,
        "hero_bg": "linear-gradient(115deg, #04150F 0%, #07271E 55%, "
                   "#0B4A38 130%)",
        "grad": "linear-gradient(90deg, #34D399, #2DD4BF, #38BDF8, "
                "#A78BFA, #34D399)",
    },
}
# Per-theme hue tokens: deeper hues on light themes, brighter on dark
# themes (dark-theme text on tinted boxes must stay readable). These
# are the ONLY definitions of box/chip hues — every CSS class and
# inline style below references var(--mi-<hue>) instead.
_HUES = {
    "light": {"blue": "#2563EB", "purple": "#7C3AED", "green": "#047857",
              "red": "#C02626", "amber": "#B45309"},
    "dark": {"blue": "#7DB4FC", "purple": "#C4B0FA", "green": "#4ADE80",
             "red": "#FCA5A5", "amber": "#FCD34D"},
}
_HEROGRAD = {
    "Off-White": "linear-gradient(90deg, #0B3D2E, #0F766E, #2563EB, #0F766E)",
    "Snow": "linear-gradient(90deg, #0C4A6E, #0284C7, #2563EB, #0284C7)",
    "Sand": "linear-gradient(90deg, #78350F, #B45309, #0F766E, #B45309)",
    "Midnight": "linear-gradient(90deg, #5EEAD4, #2DD4BF, #7DB4FC, #4ADE80)",
    "Forest Dark": "linear-gradient(90deg, #6EE7B7, #34D399, #7DD3FC, #6EE7B7)",
}
_GAUGE_STEPS = {
    "light": ["rgba(192,38,38,0.13)", "rgba(180,83,9,0.15)",
              "rgba(4,120,87,0.15)"],
    "dark": ["rgba(248,113,113,0.30)", "rgba(251,191,36,0.30)",
             "rgba(74,222,128,0.30)"],
}
for _nm, _t in THEMES.items():
    _t.update(_HUES["dark" if _t["dark"] else "light"])
    _t["herograd"] = _HEROGRAD[_nm]
    _t["gauge_steps"] = _GAUGE_STEPS["dark" if _t["dark"] else "light"]
# === END THEME TOKEN DEFINITIONS ===

THEME = THEMES.get(st.session_state["theme_name"], THEMES["Off-White"])
HERO_GRAD = THEME["herograd"]

REDUCED_CSS = """
  /* mi-anim-reduced: no gradient animation, no pulse, no counters —
     hover transitions stay. */
  .mi-band, .mi-hero-soft, .mi-grad-text, .mi-hero-value-grad,
  .mi-band-num, .mi-dot-bad { animation: none !important; }
"""

OFF_CSS = """
  /* mi-anim-off: every animation and transition disabled. */
  * { animation: none !important; transition: none !important; }
"""

# The stylesheet is built from CSS variables: BASE_CSS only ever
# references var(--mi-*); the per-theme values are injected after it
# by _dynamic_css(), followed by the animation-mode overrides
# (later rules win).
BASE_CSS = r'''
  html, body, [class*="css"] { font-family: "Segoe UI", system-ui, sans-serif;
      color: var(--mi-text); }
  .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
      background: var(--mi-bg) !important; color: var(--mi-text) !important; }
  [data-testid="stSidebar"] { background: var(--mi-surface) !important;
      border-right: 1px solid var(--mi-border);
      width: 280px !important; min-width: 280px !important; }
  [data-testid="stSidebar"] > div:first-child { width: 280px !important;
      min-width: 280px !important; }
  [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2,
  [data-testid="stSidebar"] h3, [data-testid="stSidebar"] p,
  [data-testid="stSidebar"] span, [data-testid="stSidebar"] label,
  [data-testid="stSidebar"] div { color: var(--mi-text); }
  .mi-navgroup { color: var(--mi-muted) !important; font-size: 0.72rem; font-weight: 700;
      letter-spacing: 0.12em; text-transform: uppercase; margin: 14px 0 2px 0; }
  .block-container { padding-top: 1.3rem; max-width: 98%; }
  [data-testid="stAppDeployButton"] { display: none !important; }
  #MainMenu { visibility: hidden !important; }
  footer { visibility: hidden !important; }
  h1, h2, h3, h4, p, span, label, div { color: var(--mi-text); }
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
  .stCaption { color: var(--mi-muted) !important; }
  /* white rounded cards everywhere Streamlit draws a bordered container */
  [data-testid="stVerticalBlockBorderWrapper"] {
      background: var(--mi-surface); border: 1px solid var(--mi-border) !important;
      border-radius: 18px !important;
      box-shadow: 0 4px 20px rgba(0,0,0,0.06); padding: 0.4rem 0.6rem; }
  [data-testid="stMetric"] { background: var(--mi-surface);
      border: 1px solid var(--mi-border); border-radius: 18px;
      box-shadow: 0 4px 20px rgba(0,0,0,0.06);
      padding: 0.8rem 1rem; }
  [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] p {
      color: var(--mi-muted) !important; }
  [data-testid="stMetricValue"] { font-size: 1.35rem; color: var(--mi-text) !important; }
  [data-testid="stExpander"] { background: var(--mi-surface); border: 1px solid var(--mi-border);
      border-radius: 16px; }
  [data-testid="stDataFrame"], [data-testid="stDataEditor"] {
      border: 1px solid var(--mi-border); border-radius: 14px; overflow: hidden; }
  .stButton button, .stDownloadButton button { border-radius: 999px;
      font-weight: 600; background: var(--mi-surface); color: var(--mi-text);
      border: 1px solid var(--mi-border); }
  .stButton button[kind="primary"], .stDownloadButton button {
      background: var(--mi-accent); color: var(--mi-on-accent) !important; border-color: var(--mi-accent); }
  [data-testid="stSidebar"] .stButton button { width: 100%; text-align: left;
      border-radius: 12px; font-size: 0.95rem; }
  div[role="radiogroup"] { display: flex; gap: 0.5rem; flex-wrap: wrap;
      padding-bottom: 0.35rem; }
  div[role="radiogroup"] label { background: var(--mi-surface) !important;
      border: 1px solid var(--mi-border) !important; border-radius: 999px !important;
      box-shadow: 0 2px 8px rgba(0,0,0,0.04) !important;
      padding: 0.35rem 0.85rem !important; cursor: pointer; }
  div[role="radiogroup"] label:has(input:checked) {
      background: var(--mi-accent) !important; color: var(--mi-on-accent) !important;
      border-color: var(--mi-accent) !important; font-weight: 700; }
  div[role="radiogroup"] label:has(input:checked) * { color: var(--mi-on-accent) !important; }
  div[role="radiogroup"] label > div:first-child { display: none !important; }
  /* ---- dashboard stat cards ---- */
  .mi-stat { background: var(--mi-surface); border: 1px solid var(--mi-border); border-radius: 18px;
      box-shadow: 0 4px 20px rgba(0,0,0,0.06); padding: 16px 18px;
      min-height: 118px; }
  .mi-stat .mi-label { color: var(--mi-muted); font-size: 0.82rem; font-weight: 600;
      letter-spacing: 0.04em; text-transform: uppercase; }
  .mi-stat .mi-value { color: var(--mi-text); font-size: 1.65rem; font-weight: 800;
      line-height: 1.15; margin: 4px 0 2px 0; }
  .mi-stat .mi-context { color: var(--mi-muted); font-size: 0.85rem; }
  .mi-chip { display: inline-flex; align-items: center; justify-content: center;
      width: 38px; height: 38px; border-radius: 12px;
      color: var(--mi-on-accent);
      font-size: 19px; float: right; }
  .mi-delta-up { color: var(--mi-green) !important; font-weight: 700; }
  .mi-delta-down { color: var(--mi-red) !important; font-weight: 700; }
  .mi-hero { background: linear-gradient(120deg, var(--mi-accent) 0%, color-mix(in srgb, var(--mi-accent) 65%, var(--mi-surface)) 100%);
      border-radius: 20px; box-shadow: 0 8px 28px rgba(15,118,110,0.28);
      padding: 26px 30px; text-align: center; margin: 6px 0 14px 0; }
  .mi-hero .mi-hero-label { color: #CCFBF1; font-size: 0.9rem; font-weight: 700;
      letter-spacing: 0.14em; text-transform: uppercase; }
  .mi-hero .mi-hero-value { color: #FFFFFF; font-size: 3rem; font-weight: 800;
      line-height: 1.1; }
  .mi-hero .mi-hero-sub { color: #E0F2F1; font-size: 0.95rem; }
  /* dark green hero strip (Quality Rules header) */
  .mi-hero-dark { background: var(--mi-hero-bg);
      border-radius: 20px; box-shadow: 0 8px 28px rgba(11,61,46,0.30);
      padding: 22px 28px; margin: 6px 0 14px 0; }
  .mi-hero-dark .mi-hd-title { color: #FFFFFF; font-size: 1.5rem; font-weight: 800; }
  .mi-hero-dark .mi-hd-sub { color: #A7F3D0; font-size: 0.92rem; margin-top: 2px; }
  .mi-hero-dark .mi-hd-num { color: #FFFFFF; font-size: 1.9rem; font-weight: 800;
      text-align: center; line-height: 1.05; }
  .mi-hero-dark .mi-hd-lab { color: #A7F3D0; font-size: 0.82rem; font-weight: 700;
      letter-spacing: 0.1em; text-transform: uppercase; text-align: center; }
  .mi-warn { color: var(--mi-amber) !important; }
  .mi-dim-label { text-align: center; font-weight: 700; font-size: 0.95rem;
      margin-top: -6px; }
  .mi-dim-sub { text-align: center; color: var(--mi-muted); font-size: 0.84rem; font-weight: 600; }
  /* ================= v1.3 visual redesign ================= */
  /* sidebar wordmark */
  .mi-word { display: flex; align-items: center; gap: 9px; font-size: 1.12rem;
      font-weight: 600; color: var(--mi-text); margin: 2px 0 2px 0; }
  .mi-word b { color: var(--mi-accent); font-weight: 800; }
  .mi-word-mark { width: 15px; height: 15px; border-radius: 5px; flex: none;
      background: linear-gradient(135deg, var(--mi-accent),
      color-mix(in srgb, var(--mi-accent) 55%, var(--mi-surface)));
      box-shadow: 0 2px 6px rgba(15,118,110,0.35); }
  .mi-navgroup::before { content: ""; display: inline-block; width: 7px;
      height: 7px; border-radius: 2px; background: var(--mi-accent);
      margin-right: 7px; transform: rotate(45deg); vertical-align: 1px; }
  /* breadcrumb header */
  .mi-crumb { color: var(--mi-muted); font-size: 0.85rem; font-weight: 600;
      letter-spacing: 0.02em; margin-bottom: 2px; }
  .mi-crumb .mi-crumb-sep { color: var(--mi-border); margin: 0 7px; }
  .mi-crumb b { color: var(--mi-text); font-weight: 700; }
  /* dark-green hero band with totals on the right */
  .mi-band { background: var(--mi-hero-bg); border-radius: 20px;
      box-shadow: 0 10px 30px rgba(11,61,46,0.30);
      padding: 26px 30px; margin: 6px 0 16px 0;
      display: flex; align-items: center; gap: 2rem; flex-wrap: wrap; }
  .mi-band-left { flex: 1 1 300px; min-width: 260px; }
  .mi-band-title { color: #FFFFFF !important; font-size: 1.65rem;
      font-weight: 800; line-height: 1.15; }
  .mi-band-sub { color: #A7F3D0 !important; font-size: 0.94rem;
      margin-top: 5px; max-width: 430px; }
  .mi-band-stats { display: flex; align-items: stretch; flex: none; }
  .mi-band-cell { padding: 2px 26px; text-align: center;
      border-left: 1px solid rgba(167,243,208,0.28); }
  .mi-band-cell:first-child { border-left: none; padding-left: 4px; }
  .mi-band-num { color: #FFFFFF !important; font-size: 2rem; font-weight: 800;
      line-height: 1.05; }
  .mi-band-lab { color: #A7F3D0 !important; font-size: 0.82rem; font-weight: 700;
      letter-spacing: 0.12em; text-transform: uppercase; margin-top: 3px; }
  /* donut score cards row */
  .mi-donut-wrap { background: var(--mi-surface); border: 1px solid var(--mi-border);
      border-radius: 18px; box-shadow: 0 4px 20px rgba(0,0,0,0.06);
      padding: 10px 6px 12px 6px; text-align: center; height: 100%; }
  .mi-donut-wrap-overall { border-top: 5px solid var(--mi-amber); }
  .mi-wide-card { background: var(--mi-surface); border: 1px solid var(--mi-border);
      border-radius: 18px; box-shadow: 0 4px 20px rgba(0,0,0,0.06);
      padding: 18px 10px; display: flex; align-items: center; height: 100%;
      min-height: 150px; }
  .mi-wide-cell { flex: 1; text-align: center; padding: 0 6px; }
  .mi-wide-cell + .mi-wide-cell { border-left: 2px solid var(--mi-border); }
  .mi-wide-num { font-size: 1.55rem; font-weight: 800; color: var(--mi-text);
      line-height: 1.1; }
  .mi-wide-num-red { color: var(--mi-red); }
  .mi-wide-num-amber { color: var(--mi-amber); }
  .mi-card-label { color: var(--mi-muted); font-size: 0.84rem;
      font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; }
  .mi-card-value { color: var(--mi-text); font-size: 2rem; font-weight: 800;
      line-height: 1.1; margin: 4px 0; }
  .mi-card-sub { color: var(--mi-muted); font-size: 0.86rem; font-weight: 600; }
  .mi-field-link { color: var(--mi-text); font-weight: 700;
      text-decoration: underline; text-underline-offset: 3px; }
  .mi-wide-lab { color: var(--mi-muted); font-size: 0.82rem; font-weight: 700;
      letter-spacing: 0.1em; text-transform: uppercase; margin-top: 3px; }
  /* pastel KPI cards (dashboard) */
  .mi-pastel { border-radius: 18px; padding: 17px 19px; min-height: 118px;
      box-shadow: 0 4px 18px rgba(0,0,0,0.05);
      background: color-mix(in srgb, var(--mi-hue, var(--mi-accent)) 15%,
      var(--mi-surface));
      border: 1px solid color-mix(in srgb,
      var(--mi-hue, var(--mi-accent)) 38%, var(--mi-border)); }
  .mi-pastel .mi-label { color: var(--mi-muted); font-size: 0.84rem;
      font-weight: 700; letter-spacing: 0.03em; }
  .mi-pastel .mi-value { color: var(--mi-text); font-size: 1.8rem;
      font-weight: 800; line-height: 1.15; margin: 5px 0 6px 0; }
  .mi-pastel .mi-context { color: var(--mi-muted); font-size: 0.86rem;
      font-weight: 600; }
  .mi-dchip { display: inline-block; border-radius: 999px; padding: 1px 9px;
      font-size: 0.84rem; font-weight: 700; margin-right: 6px; }
  .mi-dchip-up { background: color-mix(in srgb, var(--mi-green) 18%,
      var(--mi-surface)); color: var(--mi-green) !important; }
  .mi-dchip-down { background: color-mix(in srgb, var(--mi-red) 16%,
      var(--mi-surface)); color: var(--mi-red) !important; }
  .mi-dchip-flat { background: var(--mi-surface-alt);
      color: var(--mi-muted) !important; }
  /* softer hero total panel */
  .mi-hero-soft { background: color-mix(in srgb, var(--mi-accent) 16%,
      var(--mi-surface));
      border: 1px solid color-mix(in srgb, var(--mi-accent) 40%,
      var(--mi-border)); border-radius: 20px;
      box-shadow: 0 8px 26px rgba(0,0,0,0.10);
      padding: 24px 30px; text-align: center; margin: 6px 0 14px 0; }
  .mi-hero-soft .mi-hero-label { color: var(--mi-accent) !important;
      font-size: 0.92rem; font-weight: 700; letter-spacing: 0.14em;
      text-transform: uppercase; }
  .mi-hero-soft .mi-hero-value { color: var(--mi-text) !important;
      font-size: 3rem; font-weight: 800; line-height: 1.1; }
  .mi-hero-soft .mi-hero-sub { color: var(--mi-muted) !important;
      font-size: 0.95rem; font-weight: 600; }
  /* filter bar + styled tables */
  .mi-count-chip { display: inline-block;
      background: color-mix(in srgb, var(--mi-blue) 16%, var(--mi-surface));
      color: var(--mi-blue);
      border-radius: 999px; padding: 2px 12px; font-size: 0.84rem;
      font-weight: 700; margin-right: 6px; }
  .mi-fail-chip { display: inline-block;
      background: color-mix(in srgb, var(--mi-red) 15%, var(--mi-surface));
      color: var(--mi-red);
      border-radius: 999px; padding: 2px 12px; font-size: 0.84rem;
      font-weight: 700; }
  table.mi-table { width: 100%; border-collapse: collapse; background: var(--mi-surface);
      border: 1px solid var(--mi-border); border-radius: 14px; overflow: hidden;
      font-size: 0.88rem; }
  table.mi-table th { background: var(--mi-surface-alt); color: var(--mi-muted); text-align: left;
      font-size: 0.82rem; letter-spacing: 0.09em; text-transform: uppercase;
      padding: 10px 12px; border-bottom: 1px solid var(--mi-border); }
  table.mi-table td { padding: 10px 12px; border-bottom: 1px solid var(--mi-border);
      color: var(--mi-text); vertical-align: middle; }
  table.mi-table tr:last-child td { border-bottom: none; }
  .mi-sev { display: inline-block; border-radius: 8px; padding: 2px 9px;
      font-size: 0.82rem; font-weight: 800; letter-spacing: 0.04em; }
  .mi-sev-Critical { background: color-mix(in srgb, var(--mi-red) 20%,
      var(--mi-surface)); color: var(--mi-red); }
  .mi-sev-High { background: color-mix(in srgb, var(--mi-amber) 22%,
      var(--mi-surface)); color: var(--mi-amber); }
  .mi-sev-Medium { background: color-mix(in srgb, var(--mi-amber) 12%,
      var(--mi-surface)); color: var(--mi-amber); }
  .mi-sev-Low { background: color-mix(in srgb, var(--mi-green) 16%,
      var(--mi-surface)); color: var(--mi-green); }
  .mi-pill { display: inline-block; border-radius: 999px; padding: 2px 11px;
      font-size: 0.84rem; font-weight: 700; white-space: nowrap; }
  .mi-pill-Completeness { background: color-mix(in srgb, var(--mi-blue) 17%,
      var(--mi-surface)); color: var(--mi-blue); }
  .mi-pill-Consistency { background: color-mix(in srgb, var(--mi-amber) 18%,
      var(--mi-surface)); color: var(--mi-amber); }
  .mi-pill-Uniqueness { background: color-mix(in srgb, var(--mi-purple) 17%,
      var(--mi-surface)); color: var(--mi-purple); }
  .mi-pill-Validity { background: color-mix(in srgb, var(--mi-green) 16%,
      var(--mi-surface)); color: var(--mi-green); }
  .mi-pill-term { background: color-mix(in srgb, var(--mi-blue) 14%,
      var(--mi-surface)); color: var(--mi-blue); }
  .mi-pill-req { background: color-mix(in srgb, var(--mi-red) 14%,
      var(--mi-surface)); color: var(--mi-red); }
  .mi-pill-opt { background: var(--mi-surface-alt);
      color: var(--mi-muted); border: 1px solid var(--mi-border); }
  .mi-status-ok { color: var(--mi-green) !important; font-weight: 700; }
  .mi-status-bad { color: var(--mi-red) !important; font-weight: 700; }
  .mi-status-na { color: var(--mi-muted) !important; font-weight: 600; }
  .mi-bar { position: relative; background: var(--mi-border); border-radius: 999px;
      height: 9px; min-width: 110px; overflow: hidden; display: inline-block;
      vertical-align: middle; width: 130px; }
  .mi-bar-fill { position: absolute; left: 0; top: 0; bottom: 0;
      border-radius: 999px; }
  .mi-qbar { position: relative; border-radius: 999px;
      background: color-mix(in srgb, var(--mi-red) 32%, var(--mi-surface));
      height: 10px; width: 170px; overflow: hidden; display: inline-block;
      vertical-align: middle; }
  .mi-qbar-fill { position: absolute; left: 0; top: 0; bottom: 0;
      background: var(--mi-green); border-radius: 999px; }
  .mi-boxchip { display: inline-block; border: 1px solid var(--mi-border);
      background: var(--mi-surface-alt); border-radius: 8px; padding: 3px 10px;
      font-size: 0.84rem; font-weight: 600; color: var(--mi-text);
      white-space: nowrap; }
  .mi-boxchip b { color: var(--mi-text); }
  .mi-change { display: inline-block; border-radius: 7px; padding: 2px 8px;
      font-size: 0.84rem; font-weight: 700; }
  .mi-change-neg { background: color-mix(in srgb, var(--mi-red) 16%,
      var(--mi-surface)); color: var(--mi-red); }
  .mi-change-pos { background: color-mix(in srgb, var(--mi-green) 16%,
      var(--mi-surface)); color: var(--mi-green); }
  /* assistant side panel */
  .mi-assist { background: var(--mi-surface); border: 1px solid var(--mi-border);
      border-radius: 18px; box-shadow: 0 4px 20px rgba(0,0,0,0.06);
      padding: 16px 18px; }
  .mi-assist h4 { margin: 0 0 8px 0; }
  .mi-assist .mi-assist-sec { color: var(--mi-accent); font-weight: 800;
      font-size: 0.82rem; letter-spacing: 0.06em; text-transform: uppercase;
      margin-top: 10px; }
  .mi-assist ul { margin: 4px 0 4px 0; padding-left: 18px; }
  .mi-assist li { color: var(--mi-text); font-size: 0.88rem; margin-bottom: 3px; }
  .mi-assist-answer { background: var(--mi-surface-alt); border: 1px solid var(--mi-accent);
      border-radius: 12px; padding: 10px 12px; color: var(--mi-text);
      font-size: 0.9rem; margin-top: 10px; }

  /* ================= v1.4 — colour tokens, icons, motion =================
     Colour tokens (the single palette reused by cards, badges, bars,
     donuts and chips):
       accent  var(--mi-accent)  primary / brand
       blue    var(--mi-blue)    completeness / info
       amber   var(--mi-amber)   consistency / warning
       purple  var(--mi-purple)  uniqueness
       green   var(--mi-green)   validity / positive
       red     var(--mi-red)     failing / negative
       slate  var(--mi-muted)  neutral / muted text                                        */
  /* hue tokens (--mi-blue/--mi-purple/--mi-green/--mi-red/--mi-amber)
     are injected per-theme by _dynamic_css() — never defined here. */
  :root { --mi-slate: var(--mi-muted); }
  @keyframes mi-fade-up { from { opacity: 0; transform: translateY(14px); }
      to { opacity: 1; transform: translateY(0); } }
  @keyframes mi-grad-shift { 0% { background-position: 0% 50%; }
      50% { background-position: 100% 50%; } 100% { background-position: 0% 50%; } }
  @keyframes mi-bar-grow { from { width: 0; } to { width: var(--w, 0%); } }
  @keyframes mi-pulse { 0% { box-shadow: 0 0 0 0 rgba(220,38,38,0.45); }
      70% { box-shadow: 0 0 0 7px rgba(220,38,38,0); }
      100% { box-shadow: 0 0 0 0 rgba(220,38,38,0); } }
  @keyframes mi-glow { 0%, 100% { text-shadow: 0 0 14px rgba(45,212,191,0.35); }
      50% { text-shadow: 0 0 26px rgba(45,212,191,0.65); } }
  /* cards fade up on load, staggered inside horizontal rows */
  [data-testid="stVerticalBlockBorderWrapper"], .mi-stat, .mi-pastel,
  .mi-donut-wrap, .mi-assist, .mi-wide-card {
      animation: mi-fade-up 0.55s ease-out both; }
  [data-testid="stHorizontalBlock"] > div:nth-child(1) { animation-delay: 0.02s; }
  [data-testid="stHorizontalBlock"] > div:nth-child(2) { animation-delay: 0.09s; }
  [data-testid="stHorizontalBlock"] > div:nth-child(3) { animation-delay: 0.16s; }
  [data-testid="stHorizontalBlock"] > div:nth-child(4) { animation-delay: 0.23s; }
  [data-testid="stHorizontalBlock"] > div:nth-child(5) { animation-delay: 0.30s; }
  [data-testid="stHorizontalBlock"] > div:nth-child(6) { animation-delay: 0.37s; }
  /* hover lift on cards + buttons */
  [data-testid="stVerticalBlockBorderWrapper"], .mi-stat, .mi-pastel,
  .mi-donut-wrap, .mi-wide-card {
      transition: transform 0.25s ease, box-shadow 0.25s ease; }
  [data-testid="stVerticalBlockBorderWrapper"]:hover, .mi-stat:hover,
  .mi-pastel:hover, .mi-donut-wrap:hover, .mi-wide-card:hover {
      transform: translateY(-4px);
      box-shadow: 0 12px 30px rgba(0,0,0,0.13); }
  .stButton button, .stDownloadButton button {
      transition: transform 0.25s ease, box-shadow 0.25s ease,
                  background 0.25s ease, border-color 0.25s ease; }
  .stButton button:hover, .stDownloadButton button:hover {
      transform: translateY(-1px); border-color: var(--mi-accent);
      box-shadow: 0 6px 16px rgba(15,118,110,0.16); }
  /* hero band: slow animated gradient + glowing totals */
  .mi-band { background-size: 220% 220%;
      animation: mi-grad-shift 14s ease infinite; }
  .mi-band-num { animation: mi-glow 3.2s ease-in-out infinite; }
  .mi-hero-soft { background-size: 220% 220%;
      animation: mi-grad-shift 12s ease infinite; }
  /* animated gradient text (page titles + hero total) */
  .mi-grad-text { color: var(--mi-text); }
  .mi-hero-value-grad { color: var(--mi-text); }
  @supports ((background-clip: text) or (-webkit-background-clip: text)) {
    .mi-grad-text { background: var(--mi-grad); background-size: 220% auto;
        -webkit-background-clip: text; background-clip: text;
        color: transparent !important;
        animation: mi-grad-shift 9s linear infinite; }
    .mi-hero-value-grad { background: var(--mi-herograd);
        background-size: 220% auto;
        -webkit-background-clip: text; background-clip: text;
        color: transparent !important;
        animation: mi-grad-shift 9s linear infinite; }
  }
  /* bars grow from 0 to their --w value on load */
  .mi-bar-fill, .mi-qbar-fill { animation: mi-bar-grow 0.9s ease-out both; }
  /* status dots: steady green, pulsing red for failing */
  .mi-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%;
      margin-right: 5px; vertical-align: 1px; }
  .mi-dot-ok { background: var(--mi-green); }
  .mi-dot-bad { background: var(--mi-red); animation: mi-pulse 1.6s ease-out infinite; }
  .mi-pulse-text { color: var(--mi-red) !important; font-weight: 700; }
  /* section header: icon + title + thin gradient rule */
  .mi-sec { display: flex; align-items: center; gap: 9px; margin: 14px 0 8px 0; }
  .mi-sec .mi-sec-ic { display: inline-flex; flex: none; }
  .mi-sec .mi-sec-t { font-size: 1.06rem; font-weight: 800; color: var(--mi-text);
      white-space: nowrap; }
  .mi-sec .mi-sec-rule { flex: 1; height: 2px; border-radius: 2px;
      background: linear-gradient(90deg, var(--mi-accent), var(--mi-blue),
      transparent); }
  /* page title block */
  .mi-ptitle { display: flex; align-items: center; gap: 11px; margin: 2px 0 4px 0; }
  .mi-ptitle .mi-ptitle-ic { display: inline-flex; align-items: center;
      justify-content: center; width: 42px; height: 42px; border-radius: 13px;
      background: var(--mi-accent);
      box-shadow: 0 5px 14px rgba(0,0,0,0.22); flex: none; }
  .mi-ptitle .mi-ptitle-t { font-size: 1.45rem; font-weight: 800; line-height: 1.15; }
  .mi-ptitle .mi-ptitle-s { color: var(--mi-muted); font-size: 0.9rem; }
  /* sidebar nav icon rows */
  .mi-nav-ic { display: flex; align-items: center; justify-content: center;
      padding-top: 7px; }
  /* quick-action + chip buttons sit tighter */
  .mi-qa-note { color: var(--mi-muted); font-size: 0.82rem; margin-top: 2px; }

  /* ---- v1.5 native widget theming: Streamlit/baseweb elements that
     page CSS can reach follow the same variables. (The data-grid canvas
     and the selectbox dropdown portal are only partly reachable — see
     README limitations.) */
  [data-testid="stHeader"] { background: transparent !important; }
  [data-baseweb="input"] { background-color: var(--mi-surface) !important;
      border-color: var(--mi-border) !important; }
  [data-baseweb="input"] input, [data-baseweb="textarea"] textarea,
  textarea { color: var(--mi-text) !important; }
  [data-baseweb="textarea"] { background-color: var(--mi-surface) !important;
      border-color: var(--mi-border) !important; }
  [data-baseweb="select"] > div { background-color: var(--mi-surface)
      !important; color: var(--mi-text) !important;
      border-color: var(--mi-border) !important; }
  [data-baseweb="select"] span, [data-baseweb="select"] div {
      color: var(--mi-text) !important; }
  [data-baseweb="popover"], [role="listbox"] {
      background-color: var(--mi-surface) !important;
      color: var(--mi-text) !important; }
  [role="option"]:hover, [role="option"][aria-selected="true"] {
      background-color: var(--mi-surface-alt) !important; }
  [data-testid="stChatInput"] { background-color: var(--mi-bg) !important; }
  [data-testid="stChatInput"] textarea { color: var(--mi-text) !important; }
  [data-testid="stAlert"] { color: var(--mi-text) !important; }
  [data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {
      color: var(--mi-text) !important; }
  [data-testid="stDateInput"] input { color: var(--mi-text) !important; }

  /* ---- v1.8 sidebar: single column, proven patterns only.
     A purple-gradient header band carries the brand identity (white
     text on the gradient in EVERY theme — named whitelist in
     check_colours.py); everything below it is theme-driven. ---- */
  .mi-side-head { background: linear-gradient(135deg, #2E1065, #6D28D9, #C026D3);
      border-radius: 16px; padding: 14px 16px 12px 16px; margin: 2px 0 6px 0; }
  .mi-side-head .mi-sh-row { display: flex; align-items: center; gap: 10px; }
  .mi-side-logo { color: #FFFFFF !important; width: 38px; height: 38px;
      flex: none; border-radius: 12px;
      background: rgba(255,255,255,0.16);
      border: 1px solid rgba(255,255,255,0.45);
      font-size: 1.15rem; font-weight: 800;
      display: flex; align-items: center; justify-content: center; }
  .mi-side-name { color: #FFFFFF !important; font-size: 1.05rem;
      font-weight: 800; white-space: nowrap; letter-spacing: 0.01em; }
  .mi-side-sub { color: rgba(255,255,255,0.85) !important;
      font-size: 0.8rem; margin-top: 8px; }
  .mi-grp-label { display: flex; align-items: center; gap: 8px;
      color: var(--mi-muted); font-size: 0.78rem; font-weight: 700;
      letter-spacing: 0.12em; text-transform: uppercase; padding-top: 9px; }
  .mi-menu-active { display: flex; align-items: center; gap: 8px;
      background: color-mix(in srgb, var(--mi-accent) 13%, var(--mi-surface));
      border-radius: 10px; padding: 8px 10px; font-weight: 700;
      color: var(--mi-text); font-size: 0.95rem; margin: 1px 0; }
'''


def _dynamic_css():
    t = THEME
    parts = [
        ':root { --mi-bg: ' + t['bg'] + '; --mi-surface: ' + t['surface']
        + '; --mi-surface-alt: ' + t['surface_alt'] + '; --mi-text: '
        + t['text'] + '; --mi-muted: ' + t['muted'] + '; --mi-border: '
        + t['border'] + '; --mi-accent: ' + t['accent']
        + '; --mi-blue: ' + t['blue'] + '; --mi-purple: ' + t['purple']
        + '; --mi-green: ' + t['green'] + '; --mi-red: ' + t['red']
        + '; --mi-amber: ' + t['amber']
        + '; --mi-on-accent: ' + t['on_accent'] + '; --mi-hero-bg: '
        + t['hero_bg'] + '; --mi-grad: ' + t['grad']
        + '; --mi-herograd: ' + HERO_GRAD + '; --mi-anim-mode: '
        + st.session_state['anim_mode'].lower() + '; }'
    ]
    mode = st.session_state['anim_mode']
    if mode == 'Reduced':
        parts.append(REDUCED_CSS)
    elif mode == 'Off':
        parts.append(OFF_CSS)
    return '\n'.join(parts)


st.markdown("<style>" + BASE_CSS + _dynamic_css() + "</style>",
            unsafe_allow_html=True)


# ---------------------------------------------------------------- theme helpers
TEXT_DARK = THEME["text"]
TEXT_MUTED = THEME["muted"]
GRID_LIGHT = THEME["chart_grid"]
SURFACE = THEME["surface"]
BORDER_C = THEME["border"]
PALETTE = [THEME["accent"], THEME["blue"], THEME["amber"],
           THEME["purple"], THEME["green"], THEME["red"],
           THEME["muted"], THEME["accent"], THEME["blue"],
           THEME["amber"]]
DIM_COLORS = {"Overall": THEME["amber"], "Completeness": THEME["blue"],
              "Consistency": THEME["amber"], "Uniqueness": THEME["purple"],
              "Validity": THEME["green"]}


def themed(fig, title=None):
    """Force a Plotly figure onto the off-white theme: every text slot
    (title, axes, ticks, legend) is explicitly dark-on-light."""
    fig.update_layout(
        template=None,
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font=dict(color=TEXT_DARK, family="Segoe UI, system-ui, sans-serif"),
        title=dict(text=title or (fig.layout.title.text if fig.layout.title else ""),
                   font=dict(color=TEXT_DARK, size=15)),
        legend=dict(font=dict(color=TEXT_DARK), title=dict(font=dict(color=TEXT_DARK)),
                    bgcolor="rgba(0,0,0,0)"),
        margin=dict(l=10, r=10, t=48, b=10),
    )
    fig.update_xaxes(color=TEXT_DARK, tickfont=dict(color=TEXT_DARK),
                     title_font=dict(color=TEXT_DARK), gridcolor=GRID_LIGHT,
                     linecolor=GRID_LIGHT, zerolinecolor=GRID_LIGHT)
    fig.update_yaxes(color=TEXT_DARK, tickfont=dict(color=TEXT_DARK),
                     title_font=dict(color=TEXT_DARK), gridcolor=GRID_LIGHT,
                     linecolor=GRID_LIGHT, zerolinecolor=GRID_LIGHT)
    return fig


def donut_fig(score, color, size=170):
    """Small donut with the score in the centre (0..100 or None)."""
    val = 0 if score is None else float(score)
    _pull = [0.05, 0] if val >= 50 else [0, 0.05]
    fig = go.Figure(go.Pie(
        values=[val, max(0.0, 100.0 - val)], hole=0.72, pull=_pull,
        marker=dict(colors=[color, BORDER_C]),
        textinfo="none", hoverinfo="skip", showlegend=False,
        sort=False))
    fig.add_annotation(text=f"{val:.0f}%", x=0.5, y=0.5, showarrow=False,
                       font=dict(size=22, color=TEXT_DARK, family="Segoe UI"))
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      margin=dict(l=4, r=4, t=4, b=4), height=size, width=size,
                      font=dict(color=TEXT_DARK))
    return fig


def gauge_fig(score):
    val = 0 if score is None else float(score)
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=val,
        number=dict(suffix="%", font=dict(color=TEXT_DARK, size=34)),
        title=dict(text="Overall data quality score",
                   font=dict(color=TEXT_DARK, size=14)),
        gauge=dict(axis=dict(range=[0, 100], tickcolor=TEXT_DARK,
                             tickfont=dict(color=TEXT_DARK)),
                   bar=dict(color=THEME["accent"]), bgcolor=SURFACE,
                   bordercolor=BORDER_C,
                   steps=[dict(range=[0, 50], color=THEME["gauge_steps"][0]),
                          dict(range=[50, 80], color=THEME["gauge_steps"][1]),
                          dict(range=[80, 100], color=THEME["gauge_steps"][2])])))
    fig.update_layout(paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
                      font=dict(color=TEXT_DARK), height=260,
                      margin=dict(l=20, r=20, t=50, b=10))
    return fig



# ---------------------------------------------------------------- icons
# Inline SVG icons (Lucide-style, hand-written stroke paths, 24x24 grid,
# stroke = currentColor). No external CDN — the app stays offline-capable.
_ICON_PATHS = {
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
              '<polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
    "sliders": '<line x1="21" y1="6" x2="11" y2="6"/><circle cx="8" cy="6" r="2.2"/>'
               '<line x1="3" y1="12" x2="13" y2="12"/><circle cx="16" cy="12" r="2.2"/>'
               '<line x1="21" y1="18" x2="9" y2="18"/><circle cx="6" cy="18" r="2.2"/>',
    "table": '<rect x="3" y="3" width="18" height="18" rx="2"/>'
             '<line x1="3" y1="9" x2="21" y2="9"/><line x1="3" y1="15" x2="21" y2="15"/>'
             '<line x1="9" y1="3" x2="9" y2="21"/><line x1="15" y1="3" x2="15" y2="21"/>',
    "chart": '<line x1="4" y1="20" x2="20" y2="20"/>'
             '<line x1="7" y1="20" x2="7" y2="13"/><line x1="12" y1="20" x2="12" y2="5"/>'
             '<line x1="17" y1="20" x2="17" y2="10"/>',
    "shield": '<path d="M12 22s8-3.6 8-10V5l-8-3-8 3v7c0 6.4 8 10 8 10z"/>'
              '<polyline points="9 11.5 11.2 13.7 15.2 9.7"/>',
    "list": '<line x1="9" y1="6" x2="21" y2="6"/><line x1="9" y1="12" x2="21" y2="12"/>'
            '<line x1="9" y1="18" x2="21" y2="18"/>'
            '<circle cx="4.5" cy="6" r="1.1"/><circle cx="4.5" cy="12" r="1.1"/>'
            '<circle cx="4.5" cy="18" r="1.1"/>',
    "search": '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
                '<polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "money": '<rect x="2" y="6" width="20" height="12" rx="2"/>'
             '<circle cx="12" cy="12" r="2.4"/>'
             '<line x1="6" y1="12" x2="6.01" y2="12"/><line x1="18" y1="12" x2="18.01" y2="12"/>',
    "layers": '<polygon points="12 2 2 7.5 12 13 22 7.5"/>'
              '<polyline points="2 12.5 12 18 22 12.5"/>'
              '<polyline points="2 17.5 12 23 22 17.5" transform="translate(0,-5)"/>',
    "percent": '<line x1="19" y1="5" x2="5" y2="19"/>'
               '<circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
    "package": '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/>'
               '<polyline points="3 8 12 13 21 8"/><line x1="12" y1="13" x2="12" y2="21"/>',
    "alert": '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>'
             '<line x1="12" y1="9" x2="12" y2="13.5"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "arrow": '<line x1="4" y1="12" x2="20" y2="12"/>'
             '<polyline points="13 5 20 12 13 19"/>',
    "zap": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
            '<polyline points="14 2 14 8 20 8"/>'
            '<line x1="9" y1="13" x2="15" y2="13"/><line x1="9" y1="17" x2="13" y2="17"/>',
    "refresh": '<polyline points="23 4 23 10 17 10"/>'
               '<path d="M20.5 15a9 9 0 1 1-1.3-8.4L23 10"/>',
    "plus": '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/>'
                '<path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5"/>'
                '<path d="M3 12c0 1.7 4 3 9 3s9-1.3 9-3"/>',
    "send": '<line x1="22" y1="2" x2="11" y2="13"/>'
            '<polygon points="22 2 15 22 11 13 2 9 22 2"/>',
    "expand": '<polyline points="7 14 12 19 17 14"/><polyline points="7 10 12 5 17 10"/>',
    "trend": '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/>'
             '<polyline points="16 7 22 7 22 13"/>',
    "filter": '<polygon points="22 3 2 3 10 12.5 10 19 14 21 14 12.5 22 3"/>',
    "info": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="11" x2="12" y2="16"/>'
            '<line x1="12" y1="8" x2="12.01" y2="8"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/>'
            '<rect x="14" y="3" width="7" height="7" rx="1.5"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1.5"/>'
            '<rect x="14" y="14" width="7" height="7" rx="1.5"/>',
}


def icon(name, color=None, size=18):
    if color is None:
        color = THEME["accent"]
    """Inline SVG icon string (stroke icon, currentColor-style)."""
    body = _ICON_PATHS.get(name, _ICON_PATHS["info"])
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round" style="vertical-align:-3px;">{body}</svg>')


def section_header(icon_name, title, color=None):
    if color is None:
        color = THEME["accent"]
    """Icon + title + thin gradient rule — the standard section header."""
    return (f'<div class="mi-sec"><span class="mi-sec-ic">'
            f'{icon(icon_name, color, 19)}</span>'
            f'<span class="mi-sec-t">{_esc(title)}</span>'
            f'<span class="mi-sec-rule"></span></div>')


def page_title(icon_name, title, subtitle=""):
    """Page title block: gradient icon tile + animated-gradient title."""
    sub = (f'<div class="mi-ptitle-s">{_esc(subtitle)}</div>'
           if subtitle else "")
    return (f'<div class="mi-ptitle"><span class="mi-ptitle-ic">'
            f'{icon(icon_name, "#FFFFFF", 21)}</span>'
            f'<span><span class="mi-ptitle-t mi-grad-text">{_esc(title)}</span>'
            f'{sub}</span></div>')


def counter_script(element_id, target, decimals=0):
    """Cosmetic count-up: a tiny script that rewrites the text of the
    static value element (by id) with an ease-out count to the EXACT
    computed target. The static rendered value is the source of truth —
    if components/JS are unavailable, the correct number simply stays.
    Never raises."""
    if st.session_state.get("anim_mode", "Full") != "Full":
        return  # counters are a Full-mode-only cosmetic enhancement
    try:
        if components is None or target is None:
            return
        t = float(target)
        js = (
            "<script>\n"
            f"const el = window.parent.document.getElementById('{element_id}');\n"
            "if (el) {\n"
            f"  const target = {t!r}; const dec = {int(decimals)}; const dur = 900;\n"
            "  const fmt = v => v.toLocaleString('en-US',"
            "{minimumFractionDigits: dec, maximumFractionDigits: dec});\n"
            "  const t0 = performance.now();\n"
            "  function step(t) { const p = Math.min(1, (t - t0) / dur);\n"
            "    const e = 1 - Math.pow(1 - p, 3);\n"
            "    el.textContent = fmt(target * e);\n"
            "    if (p < 1) requestAnimationFrame(step);"
            " else el.textContent = fmt(target); }\n"
            "  requestAnimationFrame(step);\n"
            "}\n</script>")
        components.html(js, height=0)
    except Exception:
        pass


# ---- v1.3 reusable visual helpers (hero band, pastel cards, styled tables)
import html as _html


def _esc(v):
    return _html.escape("" if v is None else str(v))


def hero_band(title, sub, stats):
    """Dark-green hero band: title + description left, big totals right
    separated by thin dividers. stats = [(number, label), ...]."""
    cells = "".join(
        f'<div class="mi-band-cell"><div class="mi-band-num">{_esc(n)}</div>'
        f'<div class="mi-band-lab">{_esc(lab)}</div></div>'
        for n, lab in stats)
    return (f'<div class="mi-band"><div class="mi-band-left">'
            f'<div class="mi-band-title">{_esc(title)}</div>'
            f'<div class="mi-band-sub">{_esc(sub)}</div></div>'
            f'<div class="mi-band-stats">{cells}</div></div>')


# Pastel card hues are CSS variable NAMES (theme tokens), never hex:
# the .mi-pastel background is color-mix(hue, var(--mi-surface)).
PASTEL_TINTS = ["var(--mi-blue)", "var(--mi-green)", "var(--mi-accent)",
                "var(--mi-purple)", "var(--mi-amber)", "var(--mi-red)"]


PASTEL_ICONS = {"Total Amount": ("money", "var(--mi-green)"),
                "Entries": ("layers", "var(--mi-blue)"),
                "Avg Amount": ("percent", "var(--mi-purple)"),
                "Total Quantity": ("package", "var(--mi-amber)"),
                "Discrepancies": ("alert", "var(--mi-red)")}


def pastel_stat_card(label, value, context, tint, chip_html="", vid=None):
    """Soft pastel-tinted KPI card (dashboard reference style).
    vid: optional element id wrapped around the value so the cosmetic
    count-up script can animate it (static value stays if JS is off)."""
    val_html = (f'<span id="{vid}">{_esc(value)}</span>' if vid
                else _esc(value))
    ic = ""
    if label in PASTEL_ICONS:
        nm, col = PASTEL_ICONS[label]
        ic = (f'<span class="mi-chip" style="background:color-mix(in srgb, '
              f'{col} 18%, var(--mi-surface));color:{col};">'
              f'{icon(nm, "currentColor", 19)}</span>')
    return (f'<div class="mi-pastel" style="--mi-hue:{tint};">{ic}'
            f'<div class="mi-label">{_esc(label)}</div>'
            f'<div class="mi-value">{val_html}</div>'
            f'<div class="mi-context">{chip_html}{_esc(context)}</div></div>')


def delta_chip(pct, suffix=""):
    """Small up/down chip for an honestly computed % change."""
    if pct is None:
        return ""
    if pct > 0.05:
        return (f'<span class="mi-dchip mi-dchip-up">▲ {pct:.1f}%</span>'
                if not suffix else
                f'<span class="mi-dchip mi-dchip-up">▲ {pct:.1f}% {suffix}</span>')
    if pct < -0.05:
        return (f'<span class="mi-dchip mi-dchip-down">▼ {abs(pct):.1f}%</span>'
                if not suffix else
                f'<span class="mi-dchip mi-dchip-down">▼ {abs(pct):.1f}% '
                f'{suffix}</span>')
    return f'<span class="mi-dchip mi-dchip-flat">— 0.0%</span>'


def rules_table_html(view):
    """Styled rules table: severity badge, rule, dimension pill,
    pass-rate bar + %, status."""
    rows = []
    for r in view.to_dict("records"):
        rate = r.get("pass_rate")
        if rate is None or (isinstance(rate, float) and pd.isna(rate)):
            bar = '<span class="mi-status-na">—</span>'
            status = '<span class="mi-status-na">Not applicable</span>'
        else:
            color = ("var(--mi-green)" if rate >= 95 else
                     ("var(--mi-amber)" if rate >= 80 else "var(--mi-red)"))
            bar = (f'<span class="mi-bar"><span class="mi-bar-fill" '
                   f'style="--w:{rate:.0f}%;width:{rate:.0f}%;'
                   f'background:{color};"></span>'
                   f'</span>&nbsp; <b>{rate:.1f}%</b>')
            status = ('<span class="mi-status-ok"><span class="mi-dot '
                      'mi-dot-ok"></span>Passing</span>'
                      if r["status"] == "Passing"
                      else '<span class="mi-status-bad"><span class="mi-dot '
                      'mi-dot-bad"></span>Failing</span>')
        sev = _esc(r["severity"])
        rows.append(
            f'<tr><td><span class="mi-sev mi-sev-{sev}">{sev.upper()}</span></td>'
            f'<td><b>{_esc(r["rule"])}</b></td>'
            f'<td><span class="mi-pill mi-pill-{_esc(r["dimension"])}">'
            f'{_esc(r["dimension"])}</span></td>'
            f'<td>{int(r["checked"])}</td><td>{int(r["failed"])}</td>'
            f'<td style="white-space:nowrap;">{bar}</td>'
            f'<td>{status}</td></tr>')
    return ('<table class="mi-table"><thead><tr><th>Severity</th><th>Rule</th>'
            '<th>Dimension</th><th>Checked</th><th>Failed</th>'
            '<th>Pass rate</th><th>Status</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table>")


def render_donut_row(dims, rules):
    """Circular donut score cards (Overall + the four dimensions, each
    with its rule count) followed by the wide Checked / Failed /
    Fail-rate card — the score row from the quality references."""
    def _rc(dim):
        return sum(1 for r in rules if r["dimension"] == dim)

    dim_cards = [("Overall", dims["overall"], len(rules)),
                 ("Completeness", dims["completeness"], _rc("Completeness")),
                 ("Consistency", dims["consistency"], _rc("Consistency")),
                 ("Uniqueness", dims["uniqueness"], _rc("Uniqueness")),
                 ("Validity", dims["validity"], _rc("Validity"))]
    fail_rate = (100.0 * dims["checks_failing"] / dims["checks_total"]
                 if dims["checks_total"] else 0.0)
    dcols = st.columns([1.1, 1, 1, 1, 1, 2.0])
    for col, (label, score, cnt) in zip(dcols[:5], dim_cards):
        with col:
            with st.container(border=True):
                st.plotly_chart(
                    donut_fig(score, DIM_COLORS[label],
                              size=185 if label == "Overall" else 160),
                    use_container_width=True)
                lab_style = (' style="color:var(--mi-amber);"'
                             if label == "Overall" else "")
                st.markdown(
                    f'<div class="mi-dim-label"{lab_style}>{label}</div>'
                    f'<div class="mi-dim-sub">{cnt} rules</div>',
                    unsafe_allow_html=True)

                def _view_rules(dim=label):
                    ss["rules_dim_filter"] = ("All" if dim == "Overall"
                                              else dim)
                    ss.page = "Quality Rules"
                st.button("View rules", key=f"dim_rules_{label}_{ss.page}",
                          on_click=_view_rules, use_container_width=True)
    with dcols[5]:
        st.markdown(
            f'<div class="mi-wide-card">'
            f'<div class="mi-wide-cell"><div class="mi-wide-num">'
            f'{dims["checks_total"]:,}</div>'
            f'<div class="mi-wide-lab">Checked</div></div>'
            f'<div class="mi-wide-cell"><div class="mi-wide-num '
            f'mi-wide-num-red">{dims["checks_failing"]:,}</div>'
            f'<div class="mi-wide-lab">Failed</div></div>'
            f'<div class="mi-wide-cell"><div class="mi-wide-num '
            f'mi-wide-num-amber">{fail_rate:.1f}%</div>'
            f'<div class="mi-wide-lab">Fail rate</div></div></div>',
            unsafe_allow_html=True)


FIELD_TERMS = {
    "date": "Date", "person_name": "Person name", "phone": "Phone",
    "email": "E-mail", "order_id": "Order ID", "product": "Product",
    "category": "Category", "quantity": "Quantity",
    "unit_price": "Unit price", "amount": "Amount", "percent": "Percent",
    "city": "City", "payment_method": "Payment method",
    "paid_status": "Paid status", "url": "URL"}


def field_quality_table_html(per_field_rows):
    """Per-field quality table (catalog reference style): field name,
    term pill, green quality bar with red failing segment, change chip,
    boxed validity chip, boxed completeness / uniqueness chips."""
    rows = []
    for p in per_field_rows:
        comp = p.get("completeness_pct")
        valid = p.get("validity_pct")
        uniq = p.get("uniqueness_pct")
        score = valid if valid is not None else comp
        if score is None:
            bar = '<span class="mi-status-na">no values found</span>'
            change = ""
        else:
            bar = (f'<span class="mi-qbar"><span class="mi-qbar-fill" '
                   f'style="--w:{score:.0f}%;width:{score:.0f}%;"></span></span>')
            gap = 100.0 - score
            if gap > 0.05:
                change = (f'&nbsp; <span class="mi-change mi-change-neg">'
                          f'↘ {gap:.0f}%</span>')
            else:
                change = ('&nbsp; <span class="mi-change mi-change-pos">'
                          '↗ 0%</span>')
        def box(label, v):
            txt = "—" if v is None else f"{v:.0f}%"
            return (f'<span class="mi-boxchip">{label} <b>{txt}</b></span>')
        rows.append(
            f'<tr><td><b>{_esc(p["field"])}</b></td>'
            f'<td><span class="mi-pill mi-pill-term">'
            f'{_esc(FIELD_TERMS.get(p["field"], p["field"].replace("_", " ").title()))}'
            f'</span></td>'
            f'<td style="white-space:nowrap;">{bar}{change}</td>'
            f'<td>{box("Validity", valid)}</td>'
            f'<td>{box("Completeness", comp)}&nbsp; {box("Uniqueness", uniq)}</td>'
            f'</tr>')
    return ('<table class="mi-table"><thead><tr><th>Field</th><th>Term</th>'
            '<th>Data quality</th><th>Validity check</th>'
            '<th>Other dimensions</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table>")

def records_table_html(df, cols, max_rows=None):
    """Theme-driven HTML records table (table.mi-table: every cell uses
    var(--mi-text) on var(--mi-surface), so it follows the theme —
    unlike the native data grid, which Streamlit draws itself)."""
    use = df if max_rows is None else df.head(max_rows)
    head = "".join(f"<th>{_esc(FIELD_TERMS.get(c, c.replace('_', ' ').title()))}</th>"
                   for c in cols)
    body = []
    for rec in use.to_dict("records"):
        tds = []
        for c in cols:
            v = rec.get(c)
            if v is None or (isinstance(v, float) and pd.isna(v)):
                tds.append('<td><span class="mi-status-na">—</span></td>')
            else:
                tds.append(f"<td>{_esc(v)}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    return ('<div style="overflow-x:auto;"><table class="mi-table"><thead><tr>'
            + head + "</tr></thead><tbody>" + "".join(body)
            + "</tbody></table></div>")


_TYPE_PILL = {"date": "mi-pill-Completeness",
              "person_name": "mi-pill-Uniqueness",
              "phone": "mi-pill-Validity", "email": "mi-pill-Validity",
              "amount": "mi-pill-Validity",
              "order_id": "mi-pill-Uniqueness",
              "quantity": "mi-pill-Consistency",
              "unit_price": "mi-pill-Consistency",
              "percent": "mi-pill-Consistency",
              "paid_status": "mi-pill-Consistency"}


def dataset_table_html(per_field_rows):
    """The Dataset Quality attribute table (catalog-style layout):
    field name (link style) | type pill + Required/Optional pill |
    quality bar + change chip | boxed validity chip | boxed
    completeness / uniqueness chips. All colours are theme tokens."""
    rows = []
    for p in per_field_rows:
        f = p["field"]
        term = FIELD_TERMS.get(f, f.replace("_", " ").title())
        comp, valid, uniq = (p.get("completeness_pct"),
                             p.get("validity_pct"), p.get("uniqueness_pct"))
        score = valid if valid is not None else comp
        if score is None:
            bar = '<span class="mi-status-na">no values found</span>'
            change = ""
        else:
            bar = (f'<span class="mi-qbar"><span class="mi-qbar-fill" '
                   f'style="--w:{score:.0f}%;width:{score:.0f}%;"></span></span>')
            gap = 100.0 - score
            change = (f'&nbsp; <span class="mi-change mi-change-neg">'
                      f'↘ {gap:.0f}%</span>' if gap > 0.05 else
                      '&nbsp; <span class="mi-change mi-change-pos">↗ 0%</span>')

        def box(label, v):
            txt = "—" if v is None else f"{v:.0f}%"
            return f'<span class="mi-boxchip">{label} <b>{txt}</b></span>'

        req = f in mi.REQUIRED_FIELDS
        req_pill = ('<span class="mi-pill mi-pill-req">Required</span>'
                    if req else
                    '<span class="mi-pill mi-pill-opt">Optional</span>')
        vtxt = "—" if valid is None else f"{valid:.0f}%"
        rows.append(
            f'<tr><td>{icon("file", THEME["accent"], 15)} '
            f'<span class="mi-field-link">{_esc(f)}</span></td>'
            f'<td><span class="mi-pill '
            f'{_TYPE_PILL.get(f, "mi-pill-term")}">{_esc(term)}</span> '
            f'{req_pill}</td>'
            f'<td style="white-space:nowrap;">{bar}{change}</td>'
            f'<td><span class="mi-boxchip">{_esc(term)} Valid '
            f'<b>{vtxt}</b></span></td>'
            f'<td>{box("Completeness", comp)}&nbsp; '
            f'{box("Uniqueness", uniq)}</td></tr>')
    return ('<div style="overflow-x:auto;"><table class="mi-table">'
            '<thead><tr><th>Field</th><th>Type</th><th>Data Quality</th>'
            '<th>Validity Checks</th><th>Other Dimensions</th></tr></thead>'
            '<tbody>' + "".join(rows) + "</tbody></table></div>")


# ---------------------------------------------------------------- state
ss = st.session_state
ss.setdefault("raw_text", "")
ss.setdefault("patterns", [])          # list of mi.CustomPattern
ss.setdefault("df", None)
ss.setdefault("confs", [])
ss.setdefault("metas", [])             # per-field triple confidence
ss.setdefault("typed_lines", [])
ss.setdefault("corrections", [])       # human-in-the-loop log
ss.setdefault("reference_date", pd.Timestamp.now().date())
ss.setdefault("page", "Messy Input")
ss.setdefault("nav_open", {"Input": True, "Data": False,
                           "Insights": False, "Export": False})
ss.setdefault("inv_expand_all", None)
ss.setdefault("chat", [])              # assistant history [{role, text, records}]
ss.setdefault("api_key", "")

SAMPLE_PATH = os.path.join(HERE, "sample_messy.txt")

NAV_GROUPS = [
    ("Input", ["Messy Input", "Patterns"]),
    ("Data", ["Organised Data", "Dataset Quality"]),
    ("Insights", ["KPI Dashboard", "Quality Overview", "Quality Rules",
                  "Investigations", "Ask Assistant"]),
    ("Export", ["Reports & Downloads"]),
]
PAGE_ICONS = {"Messy Input": "upload", "Patterns": "sliders",
              "Organised Data": "table", "Dataset Quality": "database",
              "KPI Dashboard": "chart",
              "Quality Overview": "shield", "Quality Rules": "list",
              "Investigations": "search", "Ask Assistant": "chat",
              "Reports & Downloads": "download"}


def goto(page):
    ss.page = page
    for _g, _pages in NAV_GROUPS:
        if page in _pages:
            ss.nav_open[_g] = True


def nav_to(page):
    """In-page navigation: move the sidebar-driven page state and rerun,
    so the sidebar selection updates together with the page."""
    goto(page)
    st.rerun()


def _appearance_controls():
    """Theme picker + animation mode (v1.5). Both use on_change
    callbacks, which run BEFORE the script body, so the CSS variables
    and Plotly colours at the top of this file already use the new
    choice in the same rerun."""
    st.markdown('<div class="mi-navgroup">Appearance</div>',
                unsafe_allow_html=True)

    def _sync_theme():
        ss.theme_name = ss.theme_picker

    def _sync_anim():
        ss.anim_mode = ss.anim_picker

    st.selectbox(
        "Theme", list(THEMES.keys()),
        index=list(THEMES.keys()).index(ss.theme_name),
        key="theme_picker", on_change=_sync_theme,
        help="Text colour follows the theme: dark themes render white "
             "text, light themes dark text. Muted text is never light "
             "grey on a light theme and never dark on a dark theme.")
    st.radio(
        "Animations", ["Full", "Reduced", "Off"],
        index=["Full", "Reduced", "Off"].index(ss.anim_mode),
        key="anim_picker", on_change=_sync_anim, horizontal=True,
        help="Full: gradient motion, pulses and count-up numbers. "
             "Reduced: hover transitions only — no gradient animation, "
             "no pulse, no counters. Off: all animation and transitions "
             "disabled.")


# ---------------------------------------------------------- v1.8 sidebar
# Single column, proven patterns only (the v1.4 nav family, which
# rendered correctly in a real browser). v1.7's two-tier columns,
# button-over-icon overlays and hidden-text buttons are GONE: they
# squeezed full-label buttons into a ~60px column and broke in
# Jahin's browser. The purple identity of the reference rail now
# lives in a gradient HEADER BAND; below it, nav is a readable
# icon-column + full-text-button layout at a fixed 280px width.
# Collapsing is left to Streamlit's native sidebar arrow.
GROUP_ICONS = {"Input": "upload", "Data": "database",
               "Insights": "chart", "Export": "download"}


def _toggle_group(g):
    ss.nav_open[g] = not ss.nav_open.get(g, False)


def _nav_item(p, label=None, key=None):
    """One nav row: active page = highlighted markdown row (icon +
    label); other pages = an 18px SVG icon in a ~30px column beside
    a full-width, readable text button. No button ever sits in a
    column narrower than 200px. `key` overrides the default
    nav_<page> key (the Overview shortcut needs its own key: KPI
    Dashboard also appears inside the Insights group)."""
    label = label or p
    key = key or f"nav_{p}"
    if ss.page == p:
        st.markdown(
            f'<div class="mi-menu-active">'
            f'{icon(PAGE_ICONS.get(p, "info"), THEME["accent"], 18)}'
            f'<span>{label}</span></div>', unsafe_allow_html=True)
    else:
        ic_col, btn_col = st.columns([0.13, 0.87], gap="small")
        ic_col.markdown(
            f'<div class="mi-nav-ic">'
            f'{icon(PAGE_ICONS.get(p, "info"), THEME["muted"], 18)}</div>',
            unsafe_allow_html=True)
        btn_col.button(label, key=key, on_click=goto, args=(p,),
                       use_container_width=True)


def _nav_group_header(group):
    """Group header row: icon + letterspaced group name on the left,
    a small chevron text button toggling the group on the right."""
    head_col, chev_col = st.columns([0.85, 0.15])
    head_col.markdown(
        f'<div class="mi-grp-label">'
        f'{icon(GROUP_ICONS.get(group, "info"), THEME["muted"], 16)}'
        f'<span>{group}</span></div>', unsafe_allow_html=True)
    is_open = ss.nav_open.get(group, False)
    chev_col.button("\u25be" if is_open else "\u25b8",
                    key=f"grp_{group}",
                    help=f"{'Collapse' if is_open else 'Expand'} "
                         f"{group} group",
                    on_click=_toggle_group, args=(group,))


with st.sidebar:
    # ---- gradient header band: logo tile + one-line wordmark ----
    st.markdown(
        '<div class="mi-side-head"><div class="mi-sh-row">'
        '<div class="mi-side-logo">M</div>'
        '<div class="mi-side-name">Messy Intelligence</div></div>'
        '<div class="mi-side-sub">Messy data to business answers</div>'
        '</div>', unsafe_allow_html=True)
    # Overview item (= KPI Dashboard), above the groups.
    _nav_item("KPI Dashboard", label="Overview", key="nav_Overview")
    for group, pages in NAV_GROUPS:
        _nav_group_header(group)
        if ss.nav_open.get(group, False):
            for p in pages:
                _nav_item(p)
    st.divider()
    if ss.df is not None:
        st.success(f"{len(ss.df)} records organised \u2014 available "
                   "on every page.")
    elif ss.raw_text.strip():
        st.info("Messy data loaded \u2014 organise it from the "
                "Messy Input page.")
    else:
        st.info("Start on **Messy Input** \u2014 or load the bundled "
                "sample there to see the whole flow.")
    st.divider()
    _appearance_controls()
    st.divider()
    st.markdown("#### Assistant phrasing (optional)")
    ss.api_key = st.text_input(
        "OpenAI-compatible API key \u2014 only used to rephrase "
        "computed answers, never to compute them",
        value=ss.api_key, type="password",
        help="Leave empty: the assistant works fully without a "
             "key. When a key is present, the computed answer is "
             "sent to the API for rephrasing only; any API "
             "failure falls back to the computed answer "
             "unchanged.")
    st.caption("Key is kept in this session only and is never "
               "saved.")


PAGE = ss.page
st.markdown(f'<div class="mi-crumb">Messy Intelligence'
            f'<span class="mi-crumb-sep">/</span><b>{_esc(PAGE)}</b></div>',
            unsafe_allow_html=True)
st.caption("Pattern + rules engine. Every score and answer on these pages "
           "is computed from your organised data.")


def run_parse():
    df, confs, metas = mi.parse_text_detailed(
        ss.raw_text, custom_patterns=ss.patterns,
        reference_date=ss.reference_date)
    ss.df, ss.confs, ss.metas = df, confs, metas
    return df


def ensure_data():
    """Return the organised df, parsing first if needed. Stops the page
    with a friendly message when there is nothing to show."""
    if ss.df is None:
        if ss.raw_text.strip():
            run_parse()
        else:
            st.info("No data yet — go to **Messy Input** in the sidebar "
                    "and add messy data (or load the bundled sample) first.")
            st.stop()
    return ss.df


def _vals_equal(a, b):
    try:
        if pd.isna(a) and pd.isna(b):
            return True
    except (TypeError, ValueError):
        pass
    return str(a) == str(b)


def _rule_note(field_name):
    """Suggestion ONLY — a correction never changes a rule by itself."""
    if field_name == "product":
        return ("Suggestion only: if product corrections repeat, add the "
                "correct product names as a custom pattern in Patterns.")
    if field_name in ("date", "phone", "amount"):
        return (f"Suggestion only: if {field_name} corrections repeat, "
                "add a custom pattern for this format in Patterns.")
    return (f"Suggestion only: if {field_name} corrections repeat, "
            "consider a custom pattern in Patterns. No rule was changed.")


def next_hint(text):
    st.divider()
    st.caption(f"→ Next step: {text}")


def per_field_table(df, issues):
    dims = mi.dq_dimensions(df, issues=issues)
    pf = pd.DataFrame(dims["per_field"])
    if not len(pf):
        return dims, pf
    pf = pf.rename(columns={
        "field": "Field", "completeness_pct": "Completeness %",
        "validity_pct": "Validity %", "uniqueness_pct": "Uniqueness %",
        "filled": "Values found", "records": "Records"})
    return dims, pf

# ================================================================ MESSY INPUT
if PAGE == "Messy Input":
    st.markdown(page_title("upload", "Messy Input",
                           "No categories, no columns — just type it"),
                unsafe_allow_html=True)
    st.caption("Step 1 of the guided flow. When you are done here, the "
               "sidebar takes you to Patterns (optional), then Organised Data.")
    mode = st.radio("How do you want to enter data?",
                    ["Paste a messy block", "Upload a messy file",
                     "Type entries line by line"],
                    horizontal=True)

    ss.reference_date = st.date_input(
        "Reference date — words like 'yesterday' / 'today' in your entries "
        "are resolved against this date (and marked inferred, never "
        "extracted)", value=ss.reference_date)

    if mode == "Paste a messy block":
        ss.raw_text = st.text_area(
            "Paste anything — notebook notes, chat messages, receipt lines. "
            "A paragraph can contain several transactions; they are split "
            "automatically:",
            value=ss.raw_text, height=300,
            placeholder="Rahim Uddin, 12/03/2026 paid 4,500tk for 3x Wireless Mouse "
                        "order #A-1023 phone 01712-345678")
    elif mode == "Upload a messy file":
        ups = st.file_uploader(
            "Upload one or more files — .txt, .csv or .xlsx (all sheets "
            "are read; batch upload is fine, messy is fine)",
            type=["txt", "csv", "xlsx"], accept_multiple_files=True)
        if ups:
            parts = []
            for up in ups:
                try:
                    parts.append(mi.entries_from_upload(up.name, up.read()))
                except Exception as exc:
                    st.error(f"Could not read {up.name}: {exc}")
            combined = "\n".join(p for p in parts if p.strip())
            if combined:
                ss.raw_text = combined
        st.text_area("File contents (editable):", value=ss.raw_text,
                     height=260, key="upload_preview",
                     on_change=lambda: ss.update(
                         raw_text=ss.upload_preview))
    else:
        st.write("Type one entry, press **Add entry**, repeat. "
                 "Blank-line blocks and indented label lines are joined "
                 "automatically when you paste instead.")
        new_line = st.text_input("New entry",
                                 placeholder="Fatema Akter 14/03/2026 2x Speaker 3,600tk 01819-223344")
        if st.button("Add entry") and new_line.strip():
            ss.typed_lines.append(new_line.strip())
        if ss.typed_lines:
            st.write(f"**{len(ss.typed_lines)} entries typed:**")
            for i, ln in enumerate(ss.typed_lines, 1):
                st.text(f"{i}. {ln}")
            if st.button("Clear typed entries"):
                ss.typed_lines = []
        ss.raw_text = "\n".join(ss.typed_lines) if ss.typed_lines else ss.raw_text

    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Load the bundled sample (30 messy entries)"):
            with open(SAMPLE_PATH, encoding="utf-8") as f:
                ss.raw_text = f.read()
            st.rerun()
    with c2:
        if st.button("Organise this data →", type="primary"):
            df = run_parse()
            st.success(f"Organised {len(df)} entries. Review them under "
                       "**Organised Data** in the sidebar.")
    with c3:
        if ss.df is not None and st.button("Go to Organised Data →"):
            goto("Organised Data")
            st.rerun()

    n = mi.count_records(ss.raw_text)
    st.info(f"Records detected in the current input: **{n}** "
            "(multi-transaction paragraphs are split automatically) · "
            f"Custom patterns active: **{len(ss.patterns)}**")
    next_hint("optionally teach your own formats under **Patterns**, then "
              "review the result under **Organised Data**.")

# ================================================================ PATTERNS
elif PAGE == "Patterns":
    st.markdown(page_title("sliders", "Patterns",
                           "Tell the system what your data looks like"),
                unsafe_allow_html=True)
    st.write("The engine already knows common formats. Add your own when your "
             "data has a house style — the custom pattern is tried **before** "
             "the built-ins for that field.")

    with st.expander("Built-in patterns", expanded=False):
        rows = [{"Field": k, "What it matches": v["description"],
                 "Example": v["example"], "Compiled regex": v["regex"]}
                for k, v in mi.BUILTIN_PATTERNS.items()]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown("#### Add a custom pattern")
    fcol, mcol = st.columns(2)
    field = fcol.selectbox("This pattern describes which field?",
                           mi.FIELD_COLUMNS)
    method = mcol.radio("Define it by…",
                        ["Format tokens", "Example", "Raw regex (advanced)"],
                        horizontal=True)
    if method == "Format tokens":
        src_label = ("Format — tokens: DD MM YYYY YY · First Last Name · "
                     "9999 (any number) · AAAA (any word). "
                     "Example: DD/MM/YYYY, +880 99999-999999, First Last, 9999 Tk")
        src_default = "DD/MM/YYYY" if field == "date" else ""
    elif method == "Example":
        src_label = "Type ONE real example — the engine generalises digits and letters from it"
        src_default = ""
    else:
        src_label = "Raw regular expression (Python re syntax)"
        src_default = ""
    name = st.text_input("Pattern name", value=f"My {field} pattern")
    source_text = st.text_input(src_label, value=src_default)
    test_sample = st.text_input("Test it on a sample string",
                                value="Rahim Uddin, 12/03/2026 paid 4,500tk phone 01712-345678")

    compiled = None
    if source_text.strip():
        try:
            src_key = {"Format tokens": "format", "Example": "example",
                       "Raw regex (advanced)": "regex"}[method]
            cand = mi.make_custom_pattern(name, field, src_key, source_text)
            compiled = cand
            st.code(f"Compiled pattern:  {cand.regex}", language="text")
            res = cand.test(test_sample)
            if res["matched"]:
                st.success(f"Matches test string → extracted: **{res['match']}**"
                           + (f" · groups: {res['groups']}" if res["groups"] else ""))
            else:
                st.warning("No match on the test string — adjust the pattern or the test string.")
        except Exception as exc:
            st.error(f"Pattern does not compile: {exc}")

    if compiled is not None and ss.raw_text.strip():
        # Phase 2 (minimal Streamlit wiring): preview + replay gate
        _prev = mi.preview_pattern(compiled, ss.raw_text, ss.patterns)
        _c = _prev["counts"]
        st.info(f"Preview on current text: {_c['matches']} match(es), "
                f"{_c['new_fills']} new fill(s), "
                f"{_c['accepted_conflicts']} accepted-field conflict(s), "
                f"{_c['near_misses']} near-miss(es).")
        _gate = mi.replay_gate(compiled, ss.raw_text, ss.patterns,
                               corrections=ss.corrections)
        if _gate["verdict"] == "blocked":
            st.error(f"Replay gate: this pattern would change "
                     f"{_gate['counts']['regressions']} previously-filled "
                     "field(s). It will not be added.")
            compiled = None

    if compiled is not None and st.button("Add this pattern", type="primary"):
        ss.patterns.append(compiled)
        st.success(f"Pattern '{name}' added for field '{field}'. "
                   "Re-run Organise to apply it.")
        st.rerun()

    if ss.patterns:
        st.markdown("#### Your custom patterns")
        for i, p in enumerate(ss.patterns):
            cc1, cc2 = st.columns([5, 1])
            cc1.write(f"**{p.name}** → field `{p.field}` · from {p.source}: "
                      f"`{p.source_text}` · regex `{p.regex}`")
            if cc2.button("Remove", key=f"rm_{i}"):
                ss.patterns.pop(i)
                st.rerun()
    else:
        st.info("No custom patterns yet — the built-ins are active.")

    st.markdown("#### Try the single-value type detector")
    probe = st.text_input("Type any single value", value="01712-345678")
    t, c = mi.detect_type(probe)
    st.write(f"Detected type: **{t}** · confidence **{c:.2f}**")
    next_hint("go to **Organised Data** and press Organise / re-organise "
              "to apply your patterns.")

# ================================================================ ORGANISED DATA
elif PAGE == "Organised Data":
    st.markdown(page_title("table", "Organised Data", "Check it, fix it"),
                unsafe_allow_html=True)
    if st.button("Organise / re-organise with current patterns"):
        run_parse()
    df = ensure_data()

    audit = mi.data_quality_audit(df, ss.confs)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Entries organised", audit["record_count"])
    m2.metric("Avg extraction confidence", audit.get("avg_confidence"))
    m3.metric("Entries with low-confidence fields",
              audit["entries_with_low_confidence"])
    m4.metric("Field types detected", len(audit["detected_types"]))

    st.write("**Low-confidence extractions (below 0.80) — confirm or correct "
             "them in the table below:**")
    low_rows = []
    for c, row in zip(ss.confs, df.to_dict("records")):
        for f, v in c.items():
            if v < 0.8:
                low_rows.append({"Entry": row["entry_no"], "Field": f,
                                 "Extracted value": row.get(f),
                                 "Confidence": v})
    if low_rows:
        st.dataframe(pd.DataFrame(low_rows), use_container_width=True,
                     hide_index=True)
    else:
        st.success("Nothing below 0.80 confidence in this run.")

    st.write("**Clean table — editable.** Edit any cell to correct it; "
             "dashboards, quality scores and the assistant all use your "
             "edited values. Every correction is recorded in the log "
             "below — corrections never change a pattern or rule by "
             "themselves.")
    show_cols = [c for c in df.columns if c not in ("raw_text",)]
    edited = st.data_editor(df[show_cols], use_container_width=True,
                            hide_index=True, num_rows="fixed",
                            key="clean_editor")
    if not edited.equals(df[show_cols]):
        old_records = df.set_index("entry_no") if "entry_no" in df.columns else df
        new_records = edited.set_index("entry_no") \
            if "entry_no" in edited.columns else edited
        for eno in new_records.index:
            if eno not in old_records.index:
                continue
            for c in show_cols:
                if c == "entry_no":
                    continue
                old_v, new_v = old_records.loc[eno, c], new_records.loc[eno, c]
                if not _vals_equal(old_v, new_v):
                    ss.corrections.append({
                        "entry_no": eno, "field": c,
                        "old_value": None if pd.isna(old_v) else old_v,
                        "new_value": None if pd.isna(new_v) else new_v,
                        "suggested_rule_note": _rule_note(c)})
        new_df = df.copy()
        for c in show_cols:
            new_df[c] = edited[c]
        ss.df = new_df
        df = new_df

    st.markdown(section_header("table", "Records preview — themed HTML "
                               "table"), unsafe_allow_html=True)
    st.markdown(records_table_html(df, show_cols), unsafe_allow_html=True)
    st.caption("This preview table is theme-driven HTML: switch the theme "
               "in the sidebar and every cell follows it. The editable "
               "grid above is drawn by Streamlit itself and only partly "
               "recolours on dark themes — see the README limitations.")

    with st.expander("Per-field detail for one entry — extraction / "
                     "validation / contextual confidence, reason, source text"):
        if ss.metas:
            eno = st.selectbox("Entry", list(df["entry_no"]), key="detail_entry")
            idx = list(df["entry_no"]).index(eno)
            meta = ss.metas[idx] if idx < len(ss.metas) else {}
            row_rec = df.iloc[idx]
            detail_rows = []
            for f, fm in meta.items():
                detail_rows.append({
                    "Field": f, "Value": row_rec.get(f),
                    "Status": fm.get("status", "extracted"),
                    "Extraction": fm.get("extraction_confidence"),
                    "Validation": fm.get("validation_confidence"),
                    "Contextual": fm.get("contextual_confidence"),
                    "Why this score": fm.get("reason", ""),
                    "Source text (provenance)": fm.get("provenance", ""),
                    "Source span (chars)": (
                        f"{fm['span_start']}-{fm['span_end']}"
                        if fm.get("span_start") is not None else "")})
            if detail_rows:
                st.dataframe(pd.DataFrame(detail_rows),
                             use_container_width=True, hide_index=True)
            st.caption("Status: **extracted** = read directly from the "
                       "source · **inferred** = derived by a deterministic "
                       "conversion (4.5k → 4500, 'three' → 3, 'yesterday' "
                       "→ a date) · names are never expanded from initials.")
        else:
            st.info("Organise data first — field detail appears here.")

    # per-field quality (field, completeness / validity / uniqueness %)
    _issues_now, _summary_now = mi.find_discrepancies(df)
    with st.expander("Per-field quality — completeness, validity and "
                     "uniqueness for every field"):
        _dims, pf = per_field_table(df, _issues_now)
        if _dims.get("per_field"):
            st.markdown(field_quality_table_html(_dims["per_field"]),
                        unsafe_allow_html=True)
        st.caption("The green bar is the field's validity score (or "
                   "completeness when no value was found to validate); "
                   "the red segment is the failing share. Validity % = "
                   "share of found values passing format/range checks · "
                   "Uniqueness % = distinct values among found values · "
                   "Completeness % = records where the field was found. "
                   "Full scores live under **Quality Overview**.")

    with st.expander(f"Corrections log ({len(ss.corrections)} recorded)"):
        if ss.corrections:
            corr_df = pd.DataFrame(ss.corrections)
            st.dataframe(corr_df, use_container_width=True, hide_index=True)
            st.download_button(
                "Download corrections log (CSV)",
                corr_df.to_csv(index=False),
                file_name="messy_intelligence_corrections.csv",
                mime="text/csv")
            st.caption("Suggestions are notes only — no pattern or rule "
                       "changes until you add one yourself in Patterns.")
        else:
            st.info("No corrections yet — edit any cell in the clean "
                    "table and it will be logged here.")

    with st.expander("See the raw messy text behind each entry"):
        st.dataframe(df[["entry_no", "raw_text"]], use_container_width=True,
                     hide_index=True)

    with st.expander("Check against an extraction template "
                     "(contacts / supplier invoices / service requests)"):
        _tpl_key = st.selectbox(
            "Template", mi.template_names(),
            format_func=lambda k: mi.TEMPLATES[k]["label"],
            key="template_choice")
        _rep = mi.apply_template(df, _tpl_key)
        st.caption(_rep["description"])
        st.metric("Records with every required field",
                  f"{_rep['required_complete_records']}/{_rep['records']} "
                  f"({_rep['required_complete_pct']:.1f}%)")
        st.dataframe(pd.DataFrame([{
            "Field": f["label"], "Type": f["type"],
            "Required": "yes" if f["required"] else "no",
            "Present": f"{f['present']} ({f['present_pct']:.1f}%)",
            "Missing in entries": ", ".join(
                str(e) for e in f["missing_entries"]) or "-",
            "Invalid in entries": ", ".join(
                str(e) for e in f["invalid_entries"]) or "-",
            "Validation": f["validation"]} for f in _rep["fields"]]),
            use_container_width=True, hide_index=True)
        if _rep["issues"]:
            st.caption(f"{len(_rep['issues'])} template issue(s) — "
                       "missing required fields and values failing "
                       "validation. Nothing was filled in for you; "
                       "recover the values from the source entries.")
        else:
            st.success("Every record satisfies this template.")

    st.markdown(section_header("download", "Export"),
                unsafe_allow_html=True)
    st.download_button("Download clean CSV",
                       df.drop(columns=["raw_text"]).to_csv(index=False),
                       file_name="messy_intelligence_clean.csv",
                       mime="text/csv")
    st.download_button("Download IntegrityIQ-ready CSV",
                       mi.integrityiq_csv(df, ss.metas),
                       file_name="messy_intelligence_integrityiq.csv",
                       mime="text/csv")
    st.caption(mi.INTEGRITYIQ_HANDOFF)
    next_hint("see the numbers under **KPI Dashboard**, or the quality "
              "scores under **Quality Overview**.")

# ================================================================ DATASET QUALITY
elif PAGE == "Dataset Quality":
    df = ensure_data()
    issues, summary = mi.find_discrepancies(df)
    dims = mi.dq_dimensions(df, issues=issues)
    audit = mi.data_quality_audit(df, ss.confs)
    kpis_dq = mi.compute_kpis(df)
    per_field = dims.get("per_field") or []

    st.markdown(
        '<div class="mi-crumb">Home<span class="mi-crumb-sep">›</span>'
        'Datasets<span class="mi-crumb-sep">›</span>'
        '<b>Organised Records</b></div>', unsafe_allow_html=True)
    st.markdown(page_title("database", "Organised Records",
                           "Profile and data quality for the current dataset"),
                unsafe_allow_html=True)

    dq_tab = st.radio(
        "Dataset view",
        ["Overview", "Profile", "Data Quality", "Data Preview",
         "Provenance"],
        index=2, horizontal=True, key="dq_tab",
        label_visibility="collapsed")

    def _dq_cards():
        """The four top cards: Data Quality (sparkline + overall),
        Anomaly Detection, Records, Attributes."""
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            with st.container(border=True):
                st.markdown('<div class="mi-card-label">Data Quality</div>',
                            unsafe_allow_html=True)
                dates = pd.to_datetime(df["date"], errors="coerce") \
                    if "date" in df.columns else pd.Series(dtype="datetime64[ns]")
                if (dates.notna().sum() >= 3 and dates.nunique() >= 3
                        and "avg_confidence" in df.columns):
                    tmp = df.assign(_d=dates).dropna(subset=["_d"])
                    trend = (tmp.groupby(tmp["_d"].dt.strftime("%Y-%m-%d"))
                             ["avg_confidence"].mean().reset_index())
                    sfig = px.line(trend, x="_d", y="avg_confidence")
                    sfig.update_traces(line=dict(color=THEME["accent"],
                                                 width=2))
                    sfig.update_layout(height=86, margin=dict(
                        l=2, r=2, t=4, b=2), xaxis=dict(visible=False),
                        yaxis=dict(visible=False), showlegend=False)
                    st.plotly_chart(themed(sfig), use_container_width=True,
                                    key="dq_spark")
                    spark_note = "sparkline: avg extraction confidence by date"
                else:
                    spark_note = "not enough dated records for a sparkline"
                overall = dims["overall"]
                st.markdown(
                    f'<div class="mi-card-value">'
                    f'{overall:.0f}%</div>' if overall is not None else
                    '<div class="mi-card-value">—</div>',
                    unsafe_allow_html=True)
                st.markdown(
                    f'<div class="mi-card-sub">{dims["checks_passing"]} of '
                    f'{dims["checks_total"]} checks passing · '
                    f'{spark_note}</div>', unsafe_allow_html=True)
        with c2:
            with st.container(border=True):
                st.markdown('<div class="mi-card-label">Anomaly '
                            'Detection</div>', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="mi-card-value">'
                    f'{icon("alert", THEME["amber"], 26)} '
                    f'{summary.get("total", 0)} Issues</div>',
                    unsafe_allow_html=True)
                if st.button("Open Investigations →", key="dq_open_inv",
                             use_container_width=True):
                    nav_to("Investigations")
                st.markdown('<div class="mi-card-sub">Every issue is '
                            'explained there, with evidence and suggested '
                            'checks.</div>', unsafe_allow_html=True)
        with c3:
            with st.container(border=True):
                st.markdown('<div class="mi-card-label">Records</div>',
                            unsafe_allow_html=True)
                st.markdown(f'<div class="mi-card-value">{len(df):,}</div>',
                            unsafe_allow_html=True)
                st.markdown(
                    f'<div class="mi-card-sub">'
                    f'{audit.get("entries_with_low_confidence", 0)} records '
                    f'have a low-confidence field · avg confidence '
                    f'{audit.get("avg_confidence")}</div>',
                    unsafe_allow_html=True)
        with c4:
            with st.container(border=True):
                st.markdown('<div class="mi-card-label">Attributes</div>',
                            unsafe_allow_html=True)
                st.markdown(
                    f'<div class="mi-card-value">{len(per_field)}</div>',
                    unsafe_allow_html=True)
                st.markdown(
                    f'<div class="mi-card-sub">tracked fields profiled '
                    f'below · {len(mi.REQUIRED_FIELDS)} of them are '
                    f'required</div>', unsafe_allow_html=True)

    if dq_tab == "Data Quality":
        _dq_cards()
        dq_search = st.text_input(
            "Search attributes", key="dq_search",
            placeholder="Type to filter fields — e.g. amount, date, phone")
        rows = per_field
        if dq_search.strip():
            q = dq_search.strip().lower()
            rows = [r for r in rows if q in r["field"].lower()
                    or q in FIELD_TERMS.get(r["field"], "").lower()]
        if rows:
            st.markdown(dataset_table_html(rows), unsafe_allow_html=True)
        else:
            st.info("No attributes match that search.")
        st.caption("Data Quality bar = the field's validity score (or "
                   "completeness when nothing was found to validate); the "
                   "red segment is the failing share. All colours come "
                   "from the active theme's tokens — switch themes in "
                   "the sidebar and this whole table follows.")
    elif dq_tab == "Overview":
        _dq_cards()
        oc = st.columns(4)
        oc[0].metric("Total amount",
                     f"{kpis_dq['total_amount']:,.0f}"
                     if "total_amount" in kpis_dq else "—")
        oc[1].metric("Avg extraction confidence",
                     audit.get("avg_confidence"))
        oc[2].metric("Completeness", f"{dims['completeness']}%")
        oc[3].metric("Validity", f"{dims['validity']}%")
        st.caption("Overview of the current organised dataset. Open the "
                   "**Data Quality** tab for the full attribute table, "
                   "**Profile** for per-field statistics, **Data "
                   "Preview** for the records themselves and "
                   "**Provenance** for where every value came from.")
    elif dq_tab == "Profile":
        pf = pd.DataFrame(per_field)
        if len(pf):
            pf = pf.rename(columns={
                "field": "Field", "filled": "Values found",
                "records": "Records", "completeness_pct": "Completeness %",
                "validity_pct": "Validity %",
                "uniqueness_pct": "Uniqueness %"})
            st.dataframe(pf, use_container_width=True, hide_index=True)
        st.caption("Per-field statistics computed from the organised "
                   "records: how many values were found, and what share "
                   "pass validation / are distinct.")
    elif dq_tab == "Data Preview":
        show_cols = [c for c in df.columns if c != "raw_text"]
        st.markdown(records_table_html(df, show_cols),
                    unsafe_allow_html=True)
        st.caption("Theme-driven HTML table — every cell follows the "
                   "active theme (the native grid on Organised Data is "
                   "drawn by Streamlit and only partly recolours).")
    else:  # Provenance
        if ss.metas:
            eno = st.selectbox("Entry", list(df["entry_no"]),
                               key="dq_prov_entry")
            idx = list(df["entry_no"]).index(eno)
            meta = ss.metas[idx] if idx < len(ss.metas) else {}
            row_rec = df.iloc[idx]
            prov_rows = [{
                "Field": f, "Value": row_rec.get(f),
                "Status": fm.get("status", "extracted"),
                "Source text (provenance)": fm.get("provenance", ""),
                "Source span (chars)": (
                    f"{fm['span_start']}-{fm['span_end']}"
                    if fm.get("span_start") is not None else ""),
                "Why this score": fm.get("reason", "")}
                for f, fm in meta.items()]
            if prov_rows:
                st.dataframe(pd.DataFrame(prov_rows),
                             use_container_width=True, hide_index=True)
            st.download_button(
                "Download full traceability table (CSV)",
                mi.traceability_table(df, ss.metas).to_csv(index=False),
                file_name="messy_intelligence_traceability.csv",
                mime="text/csv")
            st.caption("Provenance: the exact source text each value was "
                       "extracted or inferred from. Inferred values are "
                       "deterministic conversions (4.5k → 4500, "
                       "'yesterday' → a date); names are never expanded "
                       "from initials.")
        else:
            st.info("Organise data first — provenance appears here.")
    next_hint("work through the issues under **Investigations**, or see "
              "the scores in context under **Quality Overview**.")

# ================================================================ KPI DASHBOARD
elif PAGE == "KPI Dashboard":
    st.markdown(page_title("chart", "KPI Dashboard",
                           "The numbers that matter, computed from your records"),
                unsafe_allow_html=True)
    df = ensure_data()
    kpis = mi.compute_kpis(df)
    issues, summary = mi.find_discrepancies(df)

    n_issues = summary.get("total", 0)
    has_money = "total_amount" in kpis
    # month-over-month chip, only when >= 2 months of data honestly exist
    mom_pct, mom_note = None, ""
    months = sorted((kpis.get("amount_by_month") or {}).items())
    if len(months) >= 2:
        (pm, pv), (lm, lv) = months[-2], months[-1]
        if pv:
            mom_pct = 100.0 * (lv - pv) / pv
            mom_note = f"{lm} vs {pm} (month totals)"
    n_cats = df["category"].nunique(dropna=True) if "category" in df.columns else 0
    n_prods = df["product"].nunique(dropna=True) if "product" in df.columns else 0
    # pastel KPI cards: (label, value, context, chip_html, value_id,
    # count-up target) — the rendered static value is the source of
    # truth; the count-up script only animates the same number.
    cards = []
    if has_money:
        cards.append(("Total Amount", f"{kpis['total_amount']:,.0f}",
                      f"from {kpis.get('amount_count', 0)} entries with an amount",
                      delta_chip(mom_pct) + (f" {mom_note}" if mom_pct is not None
                                             else ""),
                      "mi-cnt-total", kpis["total_amount"]))
    cards.append(("Entries", f"{kpis.get('record_count', 0):,}",
                  f"messy entries organised · across {n_cats} categories "
                  f"and {n_prods} products", "",
                  "mi-cnt-entries", kpis.get("record_count", 0)))
    if has_money:
        cards.append(("Avg Amount", f"{kpis['avg_amount']:,.0f}",
                      f"largest {kpis.get('max_amount', 0):,.0f} · "
                      f"smallest {kpis.get('min_amount', 0):,.0f}", "",
                      "mi-cnt-avg", kpis["avg_amount"]))
    if "total_quantity" in kpis:
        cards.append(("Total Quantity", f"{kpis['total_quantity']:,.0f}",
                      "units across all entries", "",
                      "mi-cnt-qty", kpis["total_quantity"]))
    disc_chip = ('<span class="mi-dot mi-dot-bad"></span>'
                 '<span class="mi-pulse-text">needs review</span>'
                 if n_issues else "")
    cards.append(("Discrepancies", f"{n_issues:,}",
                  "issues found — see Investigations" if n_issues
                  else "none found in this data", disc_chip,
                  "mi-cnt-disc", n_issues))

    main_col, assist_col = st.columns([2, 1], gap="large")
    with main_col:
        cols = st.columns(len(cards))
        for i, (col, (label, value, ctx, chip, vid, _tgt)) in enumerate(
                zip(cols, cards)):
            col.markdown(pastel_stat_card(label, value, ctx,
                                          PASTEL_TINTS[i % len(PASTEL_TINTS)],
                                          chip, vid=vid),
                         unsafe_allow_html=True)
        # cosmetic count-up enhancement (static values remain correct
        # if the script never runs)
        for (_lab, _val, _ctx, _chip, _vid, _tgt) in cards:
            if _vid and _tgt is not None:
                counter_script(_vid, _tgt)

        # quick actions — jump from a number to the page behind it
        qa = st.columns(3)
        if qa[0].button("Investigate →", key="qa_investigate",
                        use_container_width=True):
            nav_to("Investigations")
        if qa[1].button("See rules →", key="qa_rules",
                        use_container_width=True):
            nav_to("Quality Rules")
        if qa[2].button("Ask assistant →", key="qa_ask",
                        use_container_width=True):
            nav_to("Ask Assistant")
        st.markdown('<div class="mi-qa-note">Quick actions — jump straight '
                    'to the page behind each number.</div>',
                    unsafe_allow_html=True)

        if has_money:
            tops = " · ".join(
                f"Top {lbl.lower()}: {kpis[k]} ({kpis.get(k + '_count', '')} entries)"
                for k, lbl in (("top_product", "Product"),
                               ("top_category", "Category"),
                               ("top_person", "Person"), ("top_city", "City"))
                if k in kpis)
            st.markdown(
                f'<div class="mi-hero-soft"><div class="mi-hero-label">'
                f'Total Amount</div>'
                f'<div class="mi-hero-value mi-hero-value-grad">'
                f'<span id="mi-cnt-hero">{kpis["total_amount"]:,.0f}</span></div>'
                f'<div class="mi-hero-sub">{tops}</div></div>',
                unsafe_allow_html=True)
            counter_script("mi-cnt-hero", kpis["total_amount"])
        else:
            st.info("No money amounts were detected, so money KPIs are not "
                    "available for this data. Count-based KPIs are shown above.")

    # ---- assistant side panel (dashboard reference layout): key
    # takeaways computed from this data + a compact in-panel chat.
    with assist_col:
        take = mi.answer_question(df, "Summarize key takeaways",
                                  issues, summary)
        body = take["answer"]
        s_part, _, c_part = body.partition("**Concerns**")
        s_part = s_part.replace("**Key takeaways**", "") \
                       .replace("**Strengths**", "").strip()
        s_items = [ln[2:].strip() for ln in s_part.splitlines()
                   if ln.strip().startswith("- ")]
        c_items = [ln[2:].strip() for ln in c_part.splitlines()
                   if ln.strip().startswith("- ")]
        panel = [f'<div class="mi-assist"><h4>{icon("zap", THEME["accent"], 18)} '
                 'Assistant — Key Takeaways</h4>']
        panel.append('<div class="mi-assist-sec">Strengths</div><ul>')
        panel += [f"<li>{_esc(s)}</li>" for s in s_items] or ["<li>—</li>"]
        panel.append('</ul><div class="mi-assist-sec">Concerns</div><ul>')
        panel += [f"<li>{_esc(c)}</li>" for c in c_items] or ["<li>—</li>"]
        panel.append("</ul>")
        if ss.get("dash_answer"):
            panel.append(f'<div class="mi-assist-answer">'
                         f'<b>You asked:</b> {_esc(ss.dash_question)}<br>'
                         f'{_esc(ss.dash_answer)}</div>')
        panel.append("</div>")
        st.markdown("".join(panel), unsafe_allow_html=True)
        with st.form("dash_ask_form", clear_on_submit=True):
            dq = st.text_input("Ask the assistant",
                               placeholder="e.g. What is the total amount?")
            sent = st.form_submit_button("Ask", use_container_width=True)
        if sent and dq.strip():
            res = mi.answer_question(df, dq.strip(), issues, summary)
            ss.dash_question = dq.strip()
            ss.dash_answer = res["answer"]
            st.rerun()
        st.markdown("**Try one:**")
        _panel_qs = ["What is the total amount?",
                     "Which product generated the most sales?",
                     "Are there suspicious transactions?"]
        for i, cq in enumerate(_panel_qs):
            if st.button(cq, key=f"panel_chip_{i}",
                         use_container_width=True):
                _res = mi.answer_question(df, cq, issues, summary)
                ss.dash_question = cq
                ss.dash_answer = _res["answer"]
                st.rerun()
        st.caption("Short answers here — open **Ask Assistant** in the "
                   "sidebar for full answers with supporting records. "
                   "Answers are computed from your data, never invented.")

    def chart_card(title, fig, tabs=None, key=None):
        with st.container(border=True):
            tab_html = ""
            if tabs:
                spans = "".join(
                    f'<span style="color:'
                    f'{"var(--mi-text)" if i == 0 else "var(--mi-muted)"};'
                    f'font-weight:{700 if i == 0 else 600};margin-left:'
                    f'{0 if i == 0 else 16}px;">{t}</span>'
                    for i, t in enumerate(tabs))
                tab_html = (f'<div style="border-bottom:1px solid '
                            f'var(--mi-border);'
                            f'padding-bottom:7px;margin-bottom:6px;'
                            f'font-size:0.92rem;">{spans}</div>')
            st.markdown(section_header("chart", title) + tab_html,
                        unsafe_allow_html=True)
            st.plotly_chart(themed(fig), use_container_width=True, key=key)

    row1 = st.columns(2)
    donut_done = False
    _donut_views = [v for v in ("category", "product")
                    if kpis.get(f"amount_by_{v}")]
    if _donut_views:
        _name_map = {"category": "Category", "product": "Product"}
        with row1[0]:
            if len(_donut_views) > 1:
                _choice = st.selectbox(
                    "Donut breakdown",
                    [_name_map[v] for v in _donut_views],
                    key="dash_donut_view")
                _vkey = _donut_views[
                    [_name_map[v] for v in _donut_views].index(_choice)]
            else:
                _vkey = _donut_views[0]
            name = _name_map[_vkey]
            src = kpis[f"amount_by_{_vkey}"]
            top = dict(list(src.items())[:8])
            cdf = pd.DataFrame({name: list(top.keys()),
                                "Amount": list(top.values())})
            fig = px.pie(cdf, names=name, values="Amount", hole=0.55,
                         color_discrete_sequence=PALETTE)
            fig.update_traces(textfont=dict(color=TEXT_DARK),
                              pull=[0.05] + [0] * (len(cdf) - 1))
            chart_card(f"Amount by {name.lower()} (donut)", fig,
                       tabs=[name, "Top 8", "Share of total"],
                       key="chart_donut")
        donut_done = True
    _time_views = ((["Daily"] if kpis.get("amount_by_date") else [])
                   + (["Monthly"] if kpis.get("amount_by_month") else []))
    if _time_views:
        with row1[1 if donut_done else 0]:
            if len(_time_views) > 1:
                _tchoice = st.selectbox("Time view", _time_views,
                                        key="dash_time_view")
            else:
                _tchoice = _time_views[0]
            if _tchoice == "Daily":
                adf = pd.DataFrame(
                    {"Date": list(kpis["amount_by_date"].keys()),
                     "Amount": list(kpis["amount_by_date"].values())})
                fig = px.area(adf, x="Date", y="Amount")
                fig.update_traces(line=dict(color=THEME["accent"], width=2),
                                  fillcolor="rgba(127,127,127,0.16)")
                chart_card("Amount over time", fig,
                           tabs=["By date", "Daily totals"],
                           key="chart_time")
            else:
                mdf_t = pd.DataFrame(
                    {"Month": list(kpis["amount_by_month"].keys()),
                     "Amount": list(kpis["amount_by_month"].values())})
                fig = px.bar(mdf_t, x="Month", y="Amount",
                             color_discrete_sequence=[THEME["accent"]])
                chart_card("Amount over time", fig,
                           tabs=["By month", "Monthly totals"],
                           key="chart_time")

    row2 = st.columns(2)
    if kpis.get("amount_by_person"):
        top = dict(list(kpis["amount_by_person"].items())[:8])
        pdf_ = pd.DataFrame({"Person": list(top.keys()),
                             "Amount": list(top.values())})
        fig = px.bar(pdf_, x="Amount", y="Person", orientation="h",
                     color_discrete_sequence=[THEME["accent"]])
        fig.update_layout(yaxis=dict(autorange="reversed"))
        with row2[0]:
            chart_card("Amount by person (top 8)", fig,
                       tabs=["Person", "Top 8"])
    elif "payment_method" in df.columns and df["payment_method"].notna().any():
        pm = (df.dropna(subset=["payment_method"])
              .assign(amount_n=pd.to_numeric(df["amount"], errors="coerce"))
              .groupby("payment_method")["amount_n"].sum()
              .sort_values(ascending=False))
        if len(pm):
            fig = px.bar(pm.reset_index(), x="payment_method", y="amount_n",
                         labels={"payment_method": "Channel", "amount_n": "Amount"},
                         color_discrete_sequence=[THEME["accent"]])
            with row2[0]:
                chart_card("Amount by payment channel", fig)
    stages = [("Entries organised", int(len(df)))]
    for colname, lbl in (("amount", "With amount"), ("quantity", "With quantity"),
                         ("phone", "With phone"), ("order_id", "With order ID")):
        if colname in df.columns:
            filled = int((df[colname].notna()
                          & (df[colname].astype(str).str.strip() != "")).sum())
            if 0 < filled < len(df):
                stages.append((lbl, filled))
    if len(stages) >= 3:
        fdf2 = pd.DataFrame(stages, columns=["Stage", "Entries"])
        fig = px.funnel(fdf2, x="Entries", y="Stage",
                        color_discrete_sequence=PALETTE)
        fig.update_traces(textfont=dict(color="#FFFFFF"))
        with row2[1]:
            chart_card("Entry completeness funnel", fig,
                       tabs=["Stages", "Records remaining"])

    if kpis.get("amount_by_month"):
        mdf = pd.DataFrame({"Month": list(kpis["amount_by_month"].keys()),
                            "Amount": list(kpis["amount_by_month"].values())})
        chart_card("Amount by month",
                   px.bar(mdf, x="Month", y="Amount",
                          color_discrete_sequence=[THEME["accent"]]))

    with st.container(border=True):
        st.markdown(section_header("filter", "Ask with a filter phrase (rule-based, no AI)"), unsafe_allow_html=True)
        nlq = st.text_input(
            "Try: 'above 5000', 'below 2000', 'in March', "
            "'involving Rahim', 'product mouse' — phrases can combine",
            key="nl_query",
            placeholder="Show me all transactions above 5,000 from March involving Rahim")
        if nlq.strip():
            fdf, applied, ferr = mi.parse_nl_filter(df, nlq)
            if ferr:
                st.warning(ferr)
            else:
                st.success(f"**{len(fdf)}** of {len(df)} records match: "
                           + " · ".join(applied))
                showf = [c for c in ("entry_no", "date", "person_name",
                                     "product", "quantity", "amount",
                                     "source_type") if c in fdf.columns]
                st.dataframe(fdf[showf], use_container_width=True,
                             hide_index=True)

    with st.container(border=True):
        st.markdown(section_header("table", "Recent entries"), unsafe_allow_html=True)
        show = [c for c in ("entry_no", "date", "person_name", "product",
                            "quantity", "amount", "city", "payment_method",
                            "source_type")
                if c in df.columns]
        st.dataframe(df[show].tail(10).iloc[::-1], use_container_width=True,
                     hide_index=True)

    with st.container(border=True):
        st.markdown(section_header("money", "Sales / money summary"), unsafe_allow_html=True)
        if "total_amount" in kpis:
            c = st.columns(4)
            c[0].metric("Total amount", f"{kpis['total_amount']:,.0f}")
            c[1].metric("Average amount", f"{kpis['avg_amount']:,.2f}")
            c[2].metric("Largest amount", f"{kpis['max_amount']:,.0f}")
            c[3].metric("Smallest amount", f"{kpis['min_amount']:,.0f}")
            for key, title in (("amount_by_month", "Amount by month"),
                               ("amount_by_product", "Amount by product"),
                               ("amount_by_person", "Amount by person"),
                               ("amount_by_category", "Amount by category")):
                if kpis.get(key):
                    chart = pd.DataFrame({title.split()[-1]: list(kpis[key].keys()),
                                          "Amount": list(kpis[key].values())})
                    st.plotly_chart(themed(px.bar(chart, x=chart.columns[0],
                                                  y="Amount",
                                                  color_discrete_sequence=[THEME["accent"]]),
                                           title=title),
                                    use_container_width=True)
        else:
            st.info("No money amounts detected in this data.")
    next_hint("check the **Quality Overview** for data-quality scores, "
              "then **Investigations** for anything that looks wrong.")

# ================================================================ QUALITY OVERVIEW
elif PAGE == "Quality Overview":
    st.markdown(page_title("shield", "Quality Overview",
                           "How trustworthy is this data?"),
                unsafe_allow_html=True)
    df = ensure_data()
    issues, summary = mi.find_discrepancies(df)
    dims = mi.dq_dimensions(df, issues=issues)
    audit = mi.data_quality_audit(df, ss.confs)
    rules = dims["rules"]

    st.caption("How the scores are defined — **Completeness**: filled cells "
               "out of all tracked-field cells · **Consistency**: records "
               "with no cross-field failure (arithmetic, date order/range, "
               "invalid values) · **Uniqueness**: records that are not part "
               "of any duplicate group · **Validity**: extracted values "
               "passing format/range validation · **Overall** = the mean "
               "of the four dimensions.")

    n_failing_rules = int(sum(1 for r in rules if r["status"] == "Failing"))
    fail_rate = (100.0 * dims["checks_failing"] / dims["checks_total"]
                 if dims["checks_total"] else 0.0)
    st.markdown(hero_band(
        "Quality Overview",
        "How trustworthy this organised data is — every score here is "
        "computed from the records and the checks that ran on them.",
        [(f"{len(rules)}", "Total rules"),
         (f"{n_failing_rules}", "Failing rules"),
         (f"{dims['checks_total']}", "Total checks"),
         (f"{dims['checks_failing']}", "Failed checks")]),
        unsafe_allow_html=True)

    render_donut_row(dims, rules)
    st.caption(f"Checks passing: {dims['checks_passing']} of "
               f"{dims['checks_total']} · Average extraction confidence: "
               f"{audit.get('avg_confidence')} · "
               f"{audit.get('entries_with_low_confidence')} of "
               f"{audit.get('record_count')} entries have a low-confidence "
               "field.")
    st.markdown(section_header("alert", "Active incidents by severity", THEME["red"]), unsafe_allow_html=True)
    sev = dims["incidents_by_severity"]
    sc = st.columns(4)
    for col, label in zip(sc, ["Critical", "High", "Medium", "Low"]):
        col.metric(label, sev.get(label, 0))

    with st.container(border=True):
        dates = pd.to_datetime(df["date"], errors="coerce") \
            if "date" in df.columns else pd.Series(dtype="datetime64[ns]")
        if dates.notna().sum() >= 3 and dates.nunique() >= 3:
            st.markdown(section_header("trend", "Extraction confidence by entry date"), unsafe_allow_html=True)
            tmp = df.assign(_d=dates).dropna(subset=["_d"])
            trend = (tmp.groupby(tmp["_d"].dt.strftime("%Y-%m-%d"))
                     .agg(Records=("entry_no", "count"),
                          **{"Avg confidence": ("avg_confidence", "mean")})
                     .reset_index().rename(columns={"_d": "Date"}))
            fig = px.line(trend, x="Date", y="Avg confidence", markers=True)
            fig.update_traces(line=dict(color=THEME["accent"], width=2))
            st.plotly_chart(themed(fig), use_container_width=True)
            st.dataframe(trend, use_container_width=True, hide_index=True)
        else:
            st.markdown(section_header("chart", "Field completeness (%)"), unsafe_allow_html=True)
            comp = pd.DataFrame(
                [{"Field": k, "Filled %": v}
                 for k, v in (audit.get("completeness_pct") or {}).items()])
            if len(comp):
                st.plotly_chart(themed(px.bar(comp, x="Field", y="Filled %",
                                              color_discrete_sequence=[THEME["accent"]]),
                                       title="Field completeness (%)"),
                                use_container_width=True)

    with st.container(border=True):
        st.markdown(section_header("list", "Top affected fields"), unsafe_allow_html=True)
        taf = pd.DataFrame(dims["top_affected_fields"])
        if len(taf):
            taf = taf.rename(columns={
                "field": "Field", "issues": "Issues",
                "records_affected": "Records affected",
                "pct_records_affected": "% of records affected"})
            st.dataframe(taf, use_container_width=True, hide_index=True)
        else:
            st.success("No field is affected by any issue.")

    with st.container(border=True):
        st.markdown(section_header("table", "Per-field quality"), unsafe_allow_html=True)
        if dims.get("per_field"):
            st.markdown(field_quality_table_html(dims["per_field"]),
                        unsafe_allow_html=True)
        st.caption("The green bar is the field's validity score (or "
                   "completeness when no value was found to validate); "
                   "the red segment is the failing share. Validity % = "
                   "share of found values passing format/range checks · "
                   "Uniqueness % = distinct values among found values.")
    next_hint("see every individual check under **Quality Rules**, or the "
              "affected records under **Investigations**.")

# ================================================================ QUALITY RULES
elif PAGE == "Quality Rules":
    df = ensure_data()
    issues, summary = mi.find_discrepancies(df)
    dims = mi.dq_dimensions(df, issues=issues)
    rules = dims["rules"]
    rules_df = pd.DataFrame(rules)
    n_failing_rules = int((rules_df["status"] == "Failing").sum()) \
        if len(rules_df) else 0

    st.markdown(hero_band(
        "Quality Rules",
        "Define, monitor and enforce data quality expectations across "
        "your organised records — every rule below ran on this data "
        "just now.",
        [(f"{len(rules)}", "Total rules"),
         (f"{n_failing_rules}", "Failing rules"),
         (f"{dims['checks_total']}", "Total checks"),
         (f"{dims['checks_failing']}", "Failed checks")]),
        unsafe_allow_html=True)

    render_donut_row(dims, rules)

    # ---- filter bar: search + count chips, severity chips, dimension
    # segmented control (pill radios)
    st.markdown(
        f'<span class="mi-count-chip">{len(rules_df)} rules</span>'
        f'<span class="mi-fail-chip">{n_failing_rules} failing</span>',
        unsafe_allow_html=True)
    search = st.text_input("Search rules",
                           placeholder="e.g. duplicate, date, amount")
    fc1, fc2 = st.columns(2)
    with fc1:
        st.caption("SEVERITY")
        sev_sel = st.radio("Severity", ["All", "Critical", "High", "Medium",
                                        "Low"], horizontal=True,
                           label_visibility="collapsed")
    with fc2:
        st.caption("DIMENSION")
        _pending_dim = ss.pop("rules_dim_filter", None)
        if _pending_dim in ("All", "Completeness", "Consistency",
                            "Uniqueness", "Validity"):
            ss["qr_dim_radio"] = _pending_dim
        dim_sel = st.radio("Dimension", ["All", "Completeness", "Consistency",
                                         "Uniqueness", "Validity"],
                           horizontal=True, label_visibility="collapsed",
                           key="qr_dim_radio")

    view = rules_df.copy()
    if search.strip():
        view = view[view["rule"].str.contains(search.strip(), case=False,
                                              na=False)]
    if sev_sel != "All":
        view = view[view["severity"] == sev_sel]
    if dim_sel != "All":
        view = view[view["dimension"] == dim_sel]

    if len(view):
        st.markdown(rules_table_html(view), unsafe_allow_html=True)
    else:
        st.info("No rules match the current search/filters.")
    st.caption(f"Showing {len(view)} of {len(rules_df)} rules. A rule's "
               "failed count is exactly the number of matching discrepancies "
               "found in the current data — open **Investigations** to see "
               "the records behind any failing rule.")
    next_hint("open **Investigations** to work through the failing "
              "records one by one.")

# ================================================================ INVESTIGATIONS
elif PAGE == "Investigations":
    st.markdown(page_title("search", "Investigations",
                           "Every discrepancy, explained"),
                unsafe_allow_html=True)
    df = ensure_data()
    issues, summary = mi.find_discrepancies(df)
    issues_df = pd.DataFrame(issues) if issues else pd.DataFrame(
        columns=["entry_no", "type", "severity", "detail"])

    st.metric("Total issues found", summary.get("total", 0))
    if summary:
        chips = " · ".join(f"**{t}**: {n}" for t, n in summary.items()
                           if t != "total")
        st.markdown(chips)
    if len(issues_df):
        st.dataframe(issues_df, use_container_width=True, hide_index=True)
        st.markdown(section_header("search", "Investigation panels"), unsafe_allow_html=True)
        st.caption("**Confirmed error** = the record itself proves it "
                   "(arithmetic, invalid date, duplicate ID). "
                   "**Potential anomaly — review** = unusual, but it "
                   "may be legitimate; an anomaly is not automatically "
                   "an error or fraud.")
        _ec = st.columns([1, 1, 3])
        if _ec[0].button("Expand all", key="inv_expand_all_btn",
                         use_container_width=True):
            ss.inv_expand_all = True
            st.rerun()
        if _ec[1].button("Collapse all", key="inv_collapse_all_btn",
                         use_container_width=True):
            ss.inv_expand_all = False
            st.rerun()

        def _inv_body(inv):
            st.write(inv["detail"])
            if inv["recorded"] is not None:
                ic = st.columns(3)
                ic[0].metric("Recorded", f"{inv['recorded']:,.0f}")
                ic[1].metric("Calculated", f"{inv['calculated']:,.0f}")
                ic[2].metric("Difference", f"{inv['difference']:,.0f}")
            if inv["evidence"]:
                st.write("**Evidence from the record:** "
                         + " · ".join(f"{k}: {v}" for k, v in
                                      inv["evidence"].items()))
            st.write("**Suggested checks:**")
            for chk in inv["suggested_checks"]:
                st.write(f"- {chk}")

        for inv in mi.build_investigations(df, issues):
            where = (f"Entry {inv['entry_no']}" if inv["entry_no"]
                     else "Dataset totals")
            _title = (f"{where} — {inv['type']} · "
                      f"{inv['status']} · {inv['severity']}")
            if ss.inv_expand_all:
                with st.container(border=True):
                    st.markdown(f"**{_title}**")
                    _inv_body(inv)
            else:
                with st.expander(_title):
                    _inv_body(inv)
    else:
        st.success("No discrepancies found in this data.")

    st.divider()
    st.markdown("#### Duplicate & missing check")
    dup = issues_df[issues_df["type"] == "duplicate"] \
        if len(issues_df) else issues_df
    miss = issues_df[issues_df["type"] == "missing_field"] \
        if len(issues_df) else issues_df
    c = st.columns(2)
    c[0].metric("Duplicate issues", len(dup))
    c[1].metric("Missing-field issues", len(miss))
    st.write("**Duplicates**")
    if len(dup):
        st.dataframe(dup, use_container_width=True, hide_index=True)
    else:
        st.success("No duplicates found.")
    st.write("**Missing required fields** (required: "
             + ", ".join(mi.REQUIRED_FIELDS) + ")")
    if len(miss):
        st.dataframe(miss, use_container_width=True, hide_index=True)
    else:
        st.success("No missing required fields.")
    next_hint("ask the **Ask Assistant** to summarise what matters, or "
              "export everything under **Reports & Downloads**.")

# ================================================================ ASK ASSISTANT
elif PAGE == "Ask Assistant":
    st.markdown(page_title("chat", "Ask Assistant",
                           "Questions answered from your data"),
                unsafe_allow_html=True)
    st.info("Assistant answers are computed live from your organised data — "
            "every number is traceable to records below. This is a "
            "deterministic Q&A engine, not a generative model: if it "
            "cannot answer, it says so instead of guessing.")
    df = ensure_data()
    issues, summary = mi.find_discrepancies(df)

    SUGGESTED = ["Summarize key takeaways",
                 "What is the total amount?",
                 "Which product generated the most sales?",
                 "Which customers have not purchased recently?",
                 "Are there suspicious transactions?",
                 "What are the biggest data quality problems?"]

    def llm_rephrase(text):
        """OPTIONAL: rephrase a computed answer with the user's own API
        key. Facts are passed as ground truth; any failure returns the
        original text. (Untested without a real key — see README.)"""
        if not ss.api_key or requests is None:
            return text, False
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {ss.api_key}"},
                json={"model": "gpt-4o-mini",
                      "messages": [
                          {"role": "system",
                           "content": "Rephrase the user's data answer in "
                                      "clearer words. Do NOT change, add "
                                      "or remove any number, name, date or "
                                      "fact. Keep the markdown structure."},
                          {"role": "user", "content": text}]},
                timeout=20)
            resp.raise_for_status()
            out = resp.json()["choices"][0]["message"]["content"].strip()
            return (out, True) if out else (text, False)
        except Exception:
            return text, False

    def ask(question):
        res = mi.answer_question(df, question, issues, summary)
        text = res["answer"]
        note = None
        if ss.api_key:
            new_text, ok = llm_rephrase(text)
            if ok:
                text = new_text
                note = ("Wording polished by the API using your key — the "
                        "numbers are the computed ones, unchanged.")
            else:
                note = ("API rephrase unavailable — showing the computed "
                        "answer unchanged.")
        ss.chat.append({"role": "user", "text": question, "records": None,
                        "note": None})
        ss.chat.append({"role": "assistant", "text": text,
                        "records": res.get("records"), "note": note})

    st.write("**Suggested questions:**")
    chip_cols = st.columns(3)
    for i, qtext in enumerate(SUGGESTED):
        if chip_cols[i % 3].button(qtext, key=f"chip_{i}"):
            ask(qtext)
            st.rerun()

    for msg in ss.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["text"])
            if msg.get("note"):
                st.caption(msg["note"])
            if msg.get("records") is not None and len(msg["records"]):
                st.caption("Supporting records:")
                st.dataframe(msg["records"], use_container_width=True,
                             hide_index=True)

    typed = st.chat_input("Ask about your data — e.g. 'What is the total "
                          "amount?' or 'Show transactions above 5000'")
    if typed:
        ask(typed)
        st.rerun()
    if not ss.chat:
        st.caption("No questions yet — tap a suggested question above or "
                   "type your own. The assistant can also filter: try "
                   "'Show transactions above 5000 in March'.")
    next_hint("export the clean data and the full report under "
              "**Reports & Downloads**.")

# ================================================================ REPORTS
elif PAGE == "Reports & Downloads":
    st.markdown(page_title("download", "Reports & Downloads",
                           "Clean data, the business report and the corrections log"),
                unsafe_allow_html=True)
    df = ensure_data()
    kpis = mi.compute_kpis(df)
    issues, summary = mi.find_discrepancies(df)
    audit = mi.data_quality_audit(df, ss.confs)
    dims = mi.dq_dimensions(df, issues=issues)

    c = st.columns(4)
    c[0].metric("Records", kpis.get("record_count", 0))
    c[1].metric("Total amount",
                f"{kpis['total_amount']:,.0f}" if "total_amount" in kpis else "—")
    c[2].metric("Discrepancies", summary.get("total", 0))
    c[3].metric("Overall DQ score",
                f"{dims['overall']:.0f}%" if dims["overall"] is not None else "—")

    report = mi.build_report(df, kpis, issues, summary, audit)
    report += ("\n\n## Data quality dimensions (v1.2)\n"
               f"- Completeness: {dims['completeness']}%\n"
               f"- Consistency: {dims['consistency']}%\n"
               f"- Uniqueness: {dims['uniqueness']}%\n"
               f"- Validity: {dims['validity']}%\n"
               f"- Overall (mean of the four): {dims['overall']}%\n"
               f"- Checks run: {dims['checks_total']} · passing: "
               f"{dims['checks_passing']} · failing: {dims['checks_failing']}\n")
    report += "\n## Quality rules\n"
    for r in dims["rules"]:
        rate = "n/a" if r["pass_rate"] is None else f"{r['pass_rate']:.1f}%"
        report += (f"- [{r['dimension']} · {r['severity']}] {r['rule']}: "
                   f"{r['failed']} failed of {r['checked']} checked "
                   f"(pass rate {rate}) — {r['status']}\n")

    st.markdown(section_header("download", "Export files"),
                unsafe_allow_html=True)
    r1, r2, r3 = st.columns(3)
    r1.download_button("Download clean CSV",
                       df.drop(columns=["raw_text"]).to_csv(index=False),
                       file_name="messy_intelligence_clean.csv",
                       mime="text/csv")
    r2.download_button("Download business report (.md)", report,
                       file_name="messy_intelligence_report.md",
                       mime="text/markdown")
    if ss.corrections:
        r3.download_button(
            "Download corrections log (CSV)",
            pd.DataFrame(ss.corrections).to_csv(index=False),
            file_name="messy_intelligence_corrections.csv",
            mime="text/csv")
    else:
        r3.caption("Corrections log is empty — it appears here once you "
                   "edit a cell under Organised Data.")
    st.download_button("Download IntegrityIQ-ready CSV",
                       mi.integrityiq_csv(df, ss.metas),
                       file_name="messy_intelligence_integrityiq.csv",
                       mime="text/csv")
    st.caption(mi.INTEGRITYIQ_HANDOFF)
    st.caption("The report includes KPIs, data quality, every discrepancy "
               "with its investigation panel, the v1.2 dimension scores "
               "and the full quality-rules table.")
    next_hint("start a new dataset any time under **Messy Input** — the "
              "old one is replaced when you organise new data.")
