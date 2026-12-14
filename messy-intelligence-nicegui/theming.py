"""
Messy Intelligence (NiceGUI edition) — themes.

The Streamlit edition's long-running bug was text colour: boxes and chips
carried hardcoded light-theme greys, so on other themes the text stayed
grey-on-whatever and barely changed. Here EVERY surface/text colour used
by the app's own markup comes from CSS variables (--bg, --surface,
--surface-alt, --text, --muted, --border, --accent, --green, --red,
--amber, --blue, --purple). A theme is just a different set of variable
values (+ the matching Plotly colours, applied in Python when figures
are built). The only hex colours allowed outside THEMES are the two
documented brand exceptions below: the purple drawer gradient and the
dark-green Quality Rules hero band — both are dark in every theme and
always carry white text.
"""

# Brand exceptions (dark in every theme, white text on top — by design):
BRAND_GRADIENT = "linear-gradient(160deg, #2E1065 0%, #6D28D9 55%, #C026D3 100%)"
BRAND_GRADIENT_RAIL = "linear-gradient(180deg, #2E1065 0%, #6D28D9 55%, #C026D3 100%)"
HERO_BAND = "linear-gradient(120deg, #052E22 0%, #0B4A37 100%)"

THEMES = {
    "offwhite": {
        "label": "Off-White (light)",
        "dark": False,
        "accent": "#0F766E",
        "vars": {
            "--bg": "#F7F5F0", "--surface": "#FFFFFF",
            "--surface-alt": "#FBF9F4", "--text": "#1F2937",
            "--muted": "#3F4A5A", "--border": "#E3DED2",
            "--accent": "#0F766E", "--green": "#047857",
            "--red": "#C02626", "--amber": "#B45309",
            "--blue": "#2563EB", "--purple": "#7C3AED",
        },
        "plot": {"font": "#1F2937", "grid": "#E3DED2", "paper": "#FFFFFF"},
        "slices": ["#0F766E", "#2563EB", "#B45309", "#7C3AED",
                   "#047857", "#C02626", "#64748B", "#0E7490"],
    },
    "snow": {
        "label": "Snow (light)",
        "dark": False,
        "accent": "#2563EB",
        "vars": {
            "--bg": "#F2F6FA", "--surface": "#FFFFFF",
            "--surface-alt": "#F7FAFC", "--text": "#16222E",
            "--muted": "#3F4A5A", "--border": "#D8E2EC",
            "--accent": "#2563EB", "--green": "#047857",
            "--red": "#C02626", "--amber": "#B45309",
            "--blue": "#2563EB", "--purple": "#7C3AED",
        },
        "plot": {"font": "#16222E", "grid": "#D8E2EC", "paper": "#FFFFFF"},
        "slices": ["#2563EB", "#0F766E", "#B45309", "#7C3AED",
                   "#047857", "#C02626", "#64748B", "#0E7490"],
    },
    "sand": {
        "label": "Sand (light)",
        "dark": False,
        "accent": "#B45309",
        "vars": {
            "--bg": "#F5EDDD", "--surface": "#FFFDF6",
            "--surface-alt": "#FBF5E8", "--text": "#2B2118",
            "--muted": "#57493A", "--border": "#E4D7BE",
            "--accent": "#B45309", "--green": "#3F6212",
            "--red": "#B91C1C", "--amber": "#92400E",
            "--blue": "#1D4ED8", "--purple": "#6D28D9",
        },
        "plot": {"font": "#2B2118", "grid": "#E4D7BE", "paper": "#FFFDF6"},
        "slices": ["#B45309", "#3F6212", "#1D4ED8", "#6D28D9",
                   "#0F766E", "#B91C1C", "#78716C", "#0E7490"],
    },
    "midnight": {
        "label": "Midnight (dark)",
        "dark": True,
        "accent": "#2DD4BF",
        "vars": {
            "--bg": "#0B1220", "--surface": "#141F36",
            "--surface-alt": "#1A2947", "--text": "#F1F5F9",
            "--muted": "#CBD5E1", "--border": "#2A3C5E",
            "--accent": "#2DD4BF", "--green": "#4ADE80",
            "--red": "#FCA5A5", "--amber": "#FCD34D",
            "--blue": "#7DB4FC", "--purple": "#C4B0FA",
        },
        "plot": {"font": "#F1F5F9", "grid": "#2A3C5E", "paper": "#141F36"},
        "slices": ["#2DD4BF", "#7DB4FC", "#FCD34D", "#C4B0FA",
                   "#4ADE80", "#FCA5A5", "#94A3B8", "#67E8F9"],
    },
}

# Dimension -> CSS variable holding its hue (matches the Streamlit palette:
# Completeness blue, Consistency amber, Uniqueness purple, Validity green).
DIM_VAR = {"Completeness": "--blue", "Consistency": "--amber",
           "Uniqueness": "--purple", "Validity": "--green",
           "Overall": "--amber"}


def build_css(theme_key: str, anim: bool = True) -> str:
    """Full <style> payload for one page render: theme variables + the
    app's component classes. If anim is False, a kill-switch block turns
    every animation/transition off."""
    t = THEMES[theme_key]
    var_lines = "\n    ".join(f"{k}: {v};" for k, v in t["vars"].items())
    anim_kill = "" if anim else """
  * { animation: none !important; transition: none !important; }"""
    return f"""
  :root {{
    {var_lines}
  }}
  body, .q-page {{ background: var(--bg); color: var(--text); }}
  .mi-header {{ background: var(--surface); color: var(--text);
      border-bottom: 1px solid var(--border); }}
  .mi-header .q-btn, .mi-header .q-field {{ color: var(--text); }}
  .mi-muted {{ color: var(--muted); }}
  .mi-card {{ background: var(--surface); color: var(--text);
      border: 1px solid var(--border); border-radius: 16px;
      padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.06);
      animation: mi-fade-up .45s ease both;
      transition: transform .25s ease, box-shadow .25s ease; }}
  .mi-lift:hover {{ transform: translateY(-3px);
      box-shadow: 0 10px 24px rgba(0,0,0,0.13); }}
  .mi-stat-label {{ color: var(--muted); font-size: .82rem; font-weight: 600;
      letter-spacing: .02em; }}
  .mi-stat-value {{ color: var(--text); font-size: 1.7rem; font-weight: 800;
      line-height: 1.15; }}
  .mi-stat-sub {{ color: var(--muted); font-size: .85rem; }}
  .mi-tint {{ background: color-mix(in srgb, var(--tint) 15%, var(--surface)); }}
  .mi-chip {{ display: inline-flex; align-items: center; gap: 4px;
      border: 1px solid var(--border); background: var(--surface-alt);
      color: var(--text); border-radius: 8px; padding: 2px 10px;
      font-size: .82rem; font-weight: 600; white-space: nowrap; }}
  .mi-pill {{ display: inline-flex; align-items: center;
      border-radius: 999px; padding: 2px 10px; font-size: .8rem;
      font-weight: 700; color: var(--text); white-space: nowrap;
      background: color-mix(in srgb, var(--pill, var(--accent)) 18%, var(--surface));
      border: 1px solid color-mix(in srgb, var(--pill, var(--accent)) 45%, var(--surface)); }}
  .mi-qbar {{ display: flex; height: 10px; border-radius: 999px;
      overflow: hidden; min-width: 110px;
      background: color-mix(in srgb, var(--red) 55%, var(--surface)); }}
  .mi-qbar > .mi-qbar-fill {{ background: var(--green); height: 100%; }}
  .mi-grad-text {{ background: linear-gradient(90deg, var(--accent),
      var(--blue), var(--purple), var(--accent)); background-size: 220% 100%;
      -webkit-background-clip: text; background-clip: text;
      color: transparent; animation: mi-grad-shift 7s linear infinite; }}
  @supports not ((background-clip: text) or (-webkit-background-clip: text)) {{
    .mi-grad-text {{ color: var(--text); background: none; }} }}
  .mi-hero-band {{ background: {HERO_BAND}; color: #FFFFFF;
      border-radius: 18px; padding: 20px 22px; animation: mi-fade-up .45s ease both; }}
  .mi-hero-band .mi-hero-sub {{ color: #A7F3D0; }}
  .mi-drawer-head {{ background: {BRAND_GRADIENT}; color: #FFFFFF;
      border-radius: 14px; padding: 14px; }}
  .mi-rail-mode {{ background: {BRAND_GRADIENT_RAIL} !important; }}
  .mi-rail-mode .mi-navbtn {{ color: #FFFFFF !important; }}
  .mi-navbtn {{ color: var(--text); border-radius: 10px; }}
  .mi-nav-active {{ background: color-mix(in srgb, var(--accent) 16%, var(--surface));
      color: var(--text); font-weight: 700; border-radius: 10px; }}
  .mi-avatar {{ width: 34px; height: 34px; border-radius: 999px;
      background: {BRAND_GRADIENT}; color: #FFFFFF; font-weight: 800;
      display: flex; align-items: center; justify-content: center; }}
  .q-drawer {{ background: var(--surface); color: var(--text); }}
  .q-table {{ color: var(--text); background: var(--surface); }}
  .q-table th {{ color: var(--muted); font-weight: 700; }}
  .q-table tbody td {{ border-color: var(--border); }}
  .q-expansion-item {{ color: var(--text); }}
  /* Phase 3 accessibility: visible keyboard focus, source-span
     highlight that is not colour-only (bold + underline + mark),
     narrow-screen review/KPI cards wrap instead of overflowing. */
  :focus-visible {{ outline: 3px solid var(--accent);
      outline-offset: 2px; }}
  .mi-span {{ background: color-mix(in srgb, var(--amber) 35%, var(--surface));
      color: var(--text); font-weight: 700; text-decoration: underline;
      border-radius: 3px; padding: 0 2px; }}
  .mi-raw {{ white-space: pre-wrap; word-break: break-word; }}
  @media (max-width: 640px) {{
    .mi-card {{ padding: 12px; }}
    .q-table {{ display: block; overflow-x: auto; }}
  }}
  @keyframes mi-fade-up {{ from {{ opacity: 0; transform: translateY(8px); }}
      to {{ opacity: 1; transform: translateY(0); }} }}
  @keyframes mi-grad-shift {{ from {{ background-position: 0% 50%; }}
      to {{ background-position: 220% 50%; }} }}
  {anim_kill}
"""
