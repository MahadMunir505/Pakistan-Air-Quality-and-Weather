"""
Pakistan Air Quality and Weather — Phase 01 dashboard (ETL + EDA), built with Streamlit.

Run locally:   streamlit run streamlit_app.py
Light / dark:  switch with the "Dark mode" toggle in the sidebar.
"""
import contextlib
import io
import itertools
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

import config
from eda import analysis as an
from etl import etl_pipeline
from etl.schema import AirQualityRecord

st.set_page_config(page_title="Pakistan Air Quality and Weather", page_icon="🌫️", layout="wide")

# =============================================================================== theme
# Colour themes ("accents") and light / dark mode. Pick them in the sidebar (Appearance) or with ?theme=Ocean in the link.
ACCENTS = {   # name -> accent on light, accent on dark, banner gradient start / end (dark enough for white text)
    "Ocean":  dict(light="#0E7490", dark="#38BDF8", b1="#0E7490", b2="#1D4ED8"),
    "Forest": dict(light="#15803D", dark="#4ADE80", b1="#15803D", b2="#0F766E"),
    "Sunset": dict(light="#C2410C", dark="#FB923C", b1="#C2410C", b2="#B91C1C"),
    "Violet": dict(light="#6D28D9", dark="#A78BFA", b1="#6D28D9", b2="#4338CA"),
    "Rose":   dict(light="#BE123C", dark="#FB7185", b1="#BE123C", b2="#9D174D"),
    "Slate":  dict(light="#334155", dark="#94A3B8", b1="#334155", b2="#0F172A"),
}
MODES = ["Auto", "Light", "Dark"]
LIGHT = dict(bg="#F2F4F6", card="#FFFFFF", card2="#F7F8FA", border="#E1E5EA", text="#15202B", muted="#5F6B7A",
             hover="#EDF0F3", sidebar="#FFFFFF", shadow="0 1px 2px rgba(16,24,40,.06)", grid="#E6EAEE", ok="#2E9560")
DARK = dict(bg="#0C1218", card="#141C25", card2="#101720", border="#223040", text="#E7ECF1", muted="#8C9AAB",
            hover="#1A2430", sidebar="#0F161D", shadow="0 1px 2px rgba(0,0,0,.4)", grid="#1F2B38", ok="#5CCB8B")
BASE_COLORS = ["#C9772E", "#6C8EAD", "#B5495B", "#7BA05B", "#8E6BBF", "#D4B13E", "#4D6A6D", "#2F9E8F", "#9A5B3C"]
CAT_COLORS = {"Good": "#3FA66B", "Moderate": "#E3C23C", "Unhealthy for Sensitive Groups": "#E58A3A",
              "Unhealthy": "#D9534F", "Very Unhealthy": "#8E5BB8", "Hazardous": "#7A2E45"}


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgba(hex_color: str, alpha: float) -> str:
    r, g, b = _rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha})"


def mix(c1: str, c2: str, t: float) -> str:
    """Blend two hex colours (t=0 -> c1, t=1 -> c2)."""
    a, b = _rgb(c1), _rgb(c2)
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def system_prefers_dark() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:   # older Streamlit versions
        return False


def build_palette(accent_name: str, dark: bool) -> dict:
    p = dict(DARK if dark else LIGHT)
    a = ACCENTS[accent_name]
    accent = a["dark"] if dark else a["light"]
    p.update(accent=accent, accent_soft=rgba(accent, .16 if dark else .12), accent_solid=a["b1"],
             banner1=a["b1"], banner2=a["b2"])
    return p


STATIC_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
  background: var(--bg) !important; color: var(--text) !important;
  font-family: 'Manrope', system-ui, -apple-system, 'Segoe UI', sans-serif !important; }
[data-testid="stHeader"] { background: transparent !important; }
[data-testid="stHeader"] *, [data-testid="stToolbar"] * { color: var(--text) !important; }
.block-container { padding-top: 2.2rem; max-width: 1280px; }
[data-testid="stSidebar"] { background: var(--sidebar) !important; border-right: 1px solid var(--border); }
[data-testid="stSidebar"] * { color: var(--text); }
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp p, .stApp li, .stApp label,
.stApp [data-testid="stMarkdownContainer"] { color: var(--text); }
.stApp h1 { font-weight: 800; letter-spacing: -.02em; }
.stApp h2, .stApp h3 { font-weight: 700; letter-spacing: -.01em; }
.stApp [data-testid="stCaptionContainer"], .stApp small { color: var(--muted) !important; }
hr { border-color: var(--border) !important; }

/* inputs */
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"],
.stTextInput input, .stNumberInput input, .stDateInput input {
  background: var(--card) !important; color: var(--text) !important; border-color: var(--border) !important; }
[data-baseweb="select"] *, [data-baseweb="input"] * { color: var(--text) !important; }
[data-baseweb="popover"] > div, [data-baseweb="popover"] ul, [data-baseweb="menu"], [data-baseweb="calendar"] {
  background: var(--card) !important; color: var(--text) !important; border: 1px solid var(--border); }
[data-baseweb="popover"] li, [data-baseweb="popover"] [role="option"], [data-baseweb="calendar"] * {
  background-color: transparent !important; color: var(--text) !important; }
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] [role="option"]:hover { background-color: var(--hover) !important; }
[data-baseweb="calendar"] [aria-selected="true"], [data-baseweb="calendar"] [aria-selected="true"] * {
  background-color: var(--accent_solid) !important; color: #fff !important; }
[data-baseweb="tag"] { background: var(--accent_soft) !important; }
[data-baseweb="tag"] span, [data-baseweb="tag"] svg { color: var(--accent) !important; fill: var(--accent) !important; }
.stButton > button, .stDownloadButton > button {
  background: var(--accent_solid) !important; color: #fff !important; border: 0 !important;
  border-radius: 10px !important; font-weight: 600 !important; padding: .45rem 1rem; }
.stButton > button *, .stDownloadButton > button * { color: #fff !important; }
.stButton > button:hover, .stDownloadButton > button:hover { filter: brightness(1.1); }
[data-testid="stExpander"] { background: var(--card2); border: 1px solid var(--border) !important; border-radius: 12px; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: var(--text) !important; }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: .4rem .7rem; border-radius: 10px; width: 100%; border-left: 3px solid transparent; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: var(--hover); }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
  background: var(--accent_soft); border-left-color: var(--accent); font-weight: 700; }
code, pre { background: var(--card2) !important; color: var(--text) !important; border-radius: 8px; }

/* cards */
[class*="st-key-card_"] { background: var(--card); border: 1px solid var(--border); border-radius: 14px;
  padding: 1rem 1.15rem .6rem; box-shadow: var(--shadow); }
.kpi { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px 18px;
  box-shadow: var(--shadow); height: 100%; }
.kpi .l { font-size: .82rem; color: var(--muted); font-weight: 600; }
.kpi .v { font-size: 1.75rem; font-weight: 800; letter-spacing: -.02em; line-height: 1.25; }
.kpi .s { font-size: .78rem; color: var(--muted); }
.kpi.accent { background: linear-gradient(135deg, var(--banner1), var(--banner2)); border: 0; }
.stApp .kpi.accent .l, .stApp .kpi.accent .v, .stApp .kpi.accent .s { color: #fff !important; }
.stApp .kpi.accent .l, .stApp .kpi.accent .s { opacity: .85; }

/* page header banner with chips */
.banner { background: linear-gradient(135deg, var(--banner1), var(--banner2)); border-radius: 18px;
  padding: 24px 28px 22px; margin-bottom: 1.1rem; box-shadow: var(--shadow); }
.stApp .banner h1 { color: #fff !important; margin: 0; padding: 0; font-size: 1.9rem; }
.stApp .banner .sub { color: rgba(255,255,255,.86) !important; font-size: .95rem; margin-top: .2rem; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.stApp .chip-h { background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.3); color: #fff !important;
  border-radius: 999px; padding: 4px 13px; font-size: .78rem; }
.stApp .chip-h b { font-weight: 800; color: inherit; }
.stApp .chip-h.hl { background: #fff; color: var(--banner1) !important; border-color: #fff; }
.banner .scale { margin-top: 18px; opacity: .95; }
.stApp .banner .scale-labels { color: rgba(255,255,255,.85) !important; }
.scale { display: flex; height: 9px; border-radius: 6px; overflow: hidden; }
.scale div { flex: 1; }
.scale-labels { display: flex; justify-content: space-between; font-size: .72rem; margin-top: 5px; }

/* pipeline stepper */
.stepper { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: .2rem 0 1.1rem; }
.step { position: relative; background: var(--card); border: 1px solid var(--border); border-radius: 14px;
  padding: 14px 16px; box-shadow: var(--shadow); }
.step:not(:last-child)::after { content: "\\203A"; position: absolute; right: -12px; top: 50%; transform: translateY(-50%);
  font-size: 1.4rem; color: var(--muted); }
.step .n { width: 26px; height: 26px; border-radius: 50%; background: var(--accent_solid); color: #fff !important;
  display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: .8rem; }
.step .t { font-weight: 800; margin-top: 8px; }
.step .m { font-size: 1.45rem; font-weight: 800; letter-spacing: -.02em; line-height: 1.2; }
.step .s { font-size: .78rem; color: var(--muted); }
@media (max-width: 900px) { .stepper { grid-template-columns: repeat(2, 1fr); } .step::after { display: none; } }

/* section titles, findings, empty state, chips */
.section { margin: 1.3rem 0 .5rem; }
.section h3 { margin: 0; font-size: 1.15rem; font-weight: 800; }
.stApp .section p { color: var(--muted); margin: .15rem 0 0; font-size: .88rem; }
.callout { border-left: 4px solid var(--accent); background: var(--accent_soft); padding: 10px 14px;
  border-radius: 0 10px 10px 0; margin: .4rem 0 .6rem; font-size: .95rem; }
.empty { border: 1.5px dashed var(--border); background: var(--card); border-radius: 16px; padding: 40px 24px;
  text-align: center; margin-top: 1rem; }
.empty .ic { font-size: 2rem; }
.empty .tt { font-size: 1.15rem; font-weight: 800; margin: .3rem 0; }
.empty .tx { color: var(--muted); max-width: 640px; margin: 0 auto; }
.chip { display: inline-block; padding: 3px 11px; border-radius: 999px; font-size: .75rem; font-weight: 700;
  background: var(--hover); color: var(--muted); }
.stApp .chip.ok { background: rgba(63,166,107,.16); color: var(--ok); }
.pill { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .75rem; font-weight: 700;
  background: var(--accent_soft); color: var(--accent); }
.tbl-wrap { overflow: auto; max-height: 460px; border: 1px solid var(--border); border-radius: 12px; background: var(--card); }
table.tbl { width: 100%; border-collapse: collapse; font-size: .84rem; }
.tbl th { position: sticky; top: 0; background: var(--card2); color: var(--muted); text-align: left !important;
  padding: 8px 12px; font-weight: 700; white-space: nowrap; border-bottom: 1px solid var(--border); }
.tbl td { padding: 7px 12px; border-top: 1px solid var(--border); color: var(--text); white-space: nowrap; }
.tbl tr:hover td { background: var(--hover); }
"""

# ---- session state: accent from ?theme=..., mode Auto/Light/Dark
if "accent" not in st.session_state:
    wanted = str(st.query_params.get("theme", "")).capitalize()
    st.session_state["accent"] = wanted if wanted in ACCENTS else "Ocean"
if "mode" not in st.session_state:
    st.session_state["mode"] = "Auto"
ACCENT = st.session_state["accent"] if st.session_state["accent"] in ACCENTS else "Ocean"
DARK_MODE = st.session_state["mode"] == "Dark" or (st.session_state["mode"] == "Auto" and system_prefers_dark())
P = build_palette(ACCENT, DARK_MODE)
COLORWAY = [P["accent"], *BASE_COLORS]
_vars = ";".join(f"--{k}:{v}" for k, v in P.items())
st.markdown(f"<style>:root{{{_vars}}}{STATIC_CSS}</style>", unsafe_allow_html=True)
try:
    st.logo(str(config.BASE_DIR / "assets" / "logo.svg"), size="large")
except Exception:       # older Streamlit versions have no st.logo, or the file is missing
    pass

_ids = itertools.count()   # unique widget / chart keys, restarts on every script run


# =============================================================================== data
def ensure_data() -> None:
    """On a fresh machine there is no cleaned CSV yet: run the ETL (live API call)."""
    if config.PROCESSED_PATH.exists() and config.ETL_REPORT_PATH.exists():
        return
    with st.spinner("No processed data yet — running the ETL pipeline (live API calls, about a minute)…"):
        try:
            etl_pipeline.run("api", config.settings.past_days)
        except Exception as exc:
            empty_state("No data yet", f"Could not build the dataset: {exc}. Add your free OpenWeather key to .env "
                        "(see README), check the internet connection, or run python etl/etl_pipeline.py in a terminal and reload.")
            st.stop()


@st.cache_data(show_spinner="Loading data…")
def load_data(_mtime: float) -> pd.DataFrame:
    return an.load_clean_data()


@st.cache_data
def load_report(_mtime: float) -> dict:
    return json.loads(config.ETL_REPORT_PATH.read_text(encoding="utf-8"))




# =============================================================================== UI helpers
def card():
    return st.container(key=f"card_{next(_ids)}")


def kpi(col, label: str, value, sub: str = "", accent: bool = False) -> None:
    col.markdown(f'<div class="kpi{" accent" if accent else ""}"><div class="l">{label}</div><div class="v">{value}</div>'
                 f'<div class="s">{sub or "&nbsp;"}</div></div>', unsafe_allow_html=True)


def callout(text: str) -> None:
    st.markdown(f'<div class="callout">{text}</div>', unsafe_allow_html=True)


def html_table(df: pd.DataFrame, max_rows: int | None = None) -> None:
    view = (df.head(max_rows) if max_rows else df).copy()
    for col in view.select_dtypes("floating").columns:
        view[col] = view[col].round(2)
    st.markdown(f'<div class="tbl-wrap">{view.to_html(classes="tbl", index=False, border=0, na_rep="–")}</div>',
                unsafe_allow_html=True)


def section(title: str, caption: str = "") -> None:
    cap = f"<p>{caption}</p>" if caption else ""
    st.markdown(f'<div class="section"><h3>{title}</h3>{cap}</div>', unsafe_allow_html=True)


def finding(text: str) -> None:
    callout(f"<b>Finding.</b> {text}")


def empty_state(title: str, text: str, icon: str = "🌫️") -> None:
    st.markdown(f'<div class="empty"><div class="ic">{icon}</div><div class="tt">{title}</div>'
                f'<div class="tx">{text}</div></div>', unsafe_allow_html=True)


def chip(text: str, ok: bool = False) -> str:
    return f'<span class="chip{" ok" if ok else ""}">{text}</span>'


def std_chips() -> list[tuple[str, str, bool]]:
    """Header chips shown on every page: (label, value, highlighted)."""
    d = DF
    return [("Cities", str(d["city"].nunique()), True), ("Records", f"{len(d):,}", False),
            ("Period", f"{d['timestamp'].min():%d %b} – {d['timestamp'].max():%d %b %Y}", False),
            ("Last run", f"{pd.Timestamp(ETL['generated_at']):%d %b, %H:%M}", False)]


def page_header(title: str, subtitle: str = "", chips: list | None = None, scale: bool = False) -> None:
    """Gradient banner with the page title, a subtitle and small info chips (chips=[] hides them)."""
    chips = std_chips() if chips is None else chips
    chip_html = "".join(f'<span class="chip-h{" hl" if hl else ""}">{lab} <b>{val}</b></span>' for lab, val, hl in chips)
    scale_html = ""
    if scale:
        bars = "".join(f'<div style="background:{c}"></div>' for c in CAT_COLORS.values())
        scale_html = (f'<div class="scale">{bars}</div><div class="scale-labels"><span>Good</span><span>Moderate</span>'
                      f'<span>Sensitive groups</span><span>Unhealthy</span><span>Very unhealthy</span><span>Hazardous</span></div>')
    st.markdown(f'<div class="banner"><h1>{title}</h1><div class="sub">{subtitle}</div>'
                f'<div class="chips">{chip_html}</div>{scale_html}</div>', unsafe_allow_html=True)


def stepper(report: dict) -> None:
    """The four ETL steps with the row counts of the last run."""
    ex, tr, ld = report["extract"], report["transform"], report["load"]
    v = tr["validation"]
    steps = [
        ("Extract", f"{tr['rows_in']:,}", f"rows · {ex['origin']}"),
        ("Transform", f"{tr['duplicates']['removed']:,}", f"duplicates removed · {tr['missing_before_total']:,} gaps filled"),
        ("Validate", f"{v['rows_valid']:,}", f"passed · {v['rows_rejected']:,} rejected"),
        ("Load", f"{ld['final_rows']:,}", "rows in the CSV" + (" and SQLite" if ld.get("sqlite_table") else "")),
    ]
    html = "".join(f'<div class="step"><div class="n">{i}</div><div class="t">{t}</div><div class="m">{m}</div>'
                   f'<div class="s">{sub}</div></div>' for i, (t, m, sub) in enumerate(steps, 1))
    st.markdown(f'<div class="stepper">{html}</div>', unsafe_allow_html=True)


def heat_ramp() -> list[str]:
    """Three-stop colour ramp built from the current accent (for heat-maps)."""
    return [mix(P["card"], P["accent"], .1), mix(P["card"], P["accent"], .55), P["accent"]]


def label(v: str) -> str:
    return an.LABELS.get(v, v)


def style(fig: go.Figure, height: int = 340) -> go.Figure:
    fig.update_layout(
        template="plotly_dark" if DARK_MODE else "plotly_white", height=height, colorway=COLORWAY,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Manrope, system-ui, sans-serif", color=P["text"], size=12),
        margin=dict(l=8, r=8, t=28, b=8), legend_title_text="",
        hoverlabel=dict(bgcolor=P["card"], font_color=P["text"], bordercolor=P["border"]))
    fig.update_xaxes(gridcolor=P["grid"], zerolinecolor=P["grid"], linecolor=P["border"], title_text="")
    fig.update_yaxes(gridcolor=P["grid"], zerolinecolor=P["grid"], linecolor=P["border"])
    return fig


def show(fig: go.Figure, height: int = 340) -> None:
    st.plotly_chart(style(fig, height), width="stretch", theme=None, config={"displayModeBar": False},
                    key=f"chart{next(_ids)}")


def line_fig(s: pd.Series, ylabel: str = "", color: str | None = None) -> go.Figure:
    fig = px.line(x=s.index, y=s.values, labels={"y": ylabel})
    fig.update_traces(line=dict(color=color or P["accent"], width=2.4))
    return fig


def bar_fig(s: pd.Series, ylabel: str = "", horizontal: bool = False, color: str | None = None) -> go.Figure:
    color = color or P["accent"]
    if horizontal:
        fig = px.bar(x=s.values, y=s.index.astype(str), orientation="h", labels={"x": ylabel, "y": ""})
        fig.update_xaxes(title_text=ylabel)
    else:
        fig = px.bar(x=s.index.astype(str), y=s.values, labels={"y": ylabel})
    fig.update_traces(marker_color=color)
    return fig


def titled(title: str, note: str = "") -> None:
    st.markdown(f"**{title}**")
    if note:
        st.caption(note)


def temporal(d: pd.DataFrame, var: str, by: str) -> pd.Series:
    if by == "hour":
        return d.groupby("hour")[var].mean()
    if by == "dow":
        return d.groupby("day_of_week")[var].mean().reindex(an.DAY_ORDER).dropna()
    return d.groupby("date")[var].mean()


# data is loaded here (after the UI helpers, because a failure shows the empty-state card)
ensure_data()
DF = load_data(config.PROCESSED_PATH.stat().st_mtime)
ETL = load_report(config.ETL_REPORT_PATH.stat().st_mtime)


# =============================================================================== sidebar
PAGES = ["Overview", "ETL pipeline", "EDA", "Air quality", "Weather", "Cities", "Data", "About"]
ICONS = {"Overview": "dashboard", "ETL pipeline": "account_tree", "EDA": "insights", "Air quality": "air",
         "Weather": "partly_cloudy_day", "Cities": "location_city", "Data": "table_view", "About": "info"}
page = st.sidebar.radio("Page", PAGES, format_func=lambda p: f":material/{ICONS[p]}: {p}", label_visibility="collapsed")

if page in ("ETL pipeline", "About"):
    df, df_dates, var = DF, DF, "aqi"
else:
    st.sidebar.divider()
    st.sidebar.markdown("**Filters**")
    all_cities = sorted(DF["city"].unique())
    sel_cities = st.sidebar.multiselect("Cities", all_cities, default=all_cities)
    d_min, d_max = DF["date"].min().date(), DF["date"].max().date()
    date_range = st.sidebar.date_input("Date range", value=(d_min, d_max), min_value=d_min, max_value=d_max)
    var = st.sidebar.selectbox("Pollutant", an.available(DF, list(config.POLLUTANTS)), format_func=label)
    df_dates = DF
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        df_dates = DF[(DF["date"] >= pd.Timestamp(date_range[0])) & (DF["date"] <= pd.Timestamp(date_range[1]))]
    df = df_dates[df_dates["city"].isin(sel_cities)]
    st.sidebar.caption(f"{len(df):,} of {len(DF):,} hourly records selected")
    if df.empty:
        st.warning("No records match the current filters. Choose at least one city and a valid date range.")
        st.stop()


# ---- Appearance options (visible on every page)
st.sidebar.divider()
st.sidebar.markdown("**Appearance**")
st.sidebar.selectbox("Colour theme", list(ACCENTS), key="accent",
                     help="Changes the accent colour of the banner, buttons, cards and charts. "
                          "It can also come from the link, e.g. http://localhost:8501/?theme=Forest")
st.sidebar.radio("Mode", MODES, key="mode", horizontal=True,
                 help="Auto follows Streamlit's own setting (top-right menu > Settings > Theme). Light and Dark force a mode.")
st.sidebar.markdown(chip("API key loaded", ok=True) if config.openweather_key() else chip("Keyless provider"),
                    unsafe_allow_html=True)


# =============================================================================== pages
def page_overview() -> None:
    page_header("Pakistan air quality and weather",
                "Hourly pollution and weather for Pakistani cities. Phase 01: ETL and exploratory analysis.", scale=True)
    stepper(ETL)
    by_city = df.groupby("city")["aqi"].mean()
    c = st.columns(4)
    kpi(c[0], "Hourly records", f"{len(df):,}", f"{df['city'].nunique()} cities", accent=True)
    kpi(c[1], "Average AQI", f"{df['aqi'].mean():.0f}", "from PM2.5, US EPA scale")
    kpi(c[2], "Highest AQI", f"{df['aqi'].max():.0f}", f"{df.loc[df['aqi'].idxmax(), 'city']}")
    kpi(c[3], "Unhealthy hours", f"{100 * (df['aqi'] >= 151).mean():.1f}%", "AQI 151 or more")
    st.write("")
    c = st.columns(4)
    kpi(c[0], "Most polluted city", by_city.idxmax(), f"mean AQI {by_city.max():.0f}")
    kpi(c[1], "Cleanest city", by_city.idxmin(), f"mean AQI {by_city.min():.0f}")
    kpi(c[2], "Average PM2.5", f"{df['pm2_5'].mean():.1f}", "µg/m³")
    kpi(c[3], "Average temperature", f"{df['temperature'].mean():.1f} °C", f"humidity {df['humidity'].mean():.0f}%")
    st.write("")

    with card():
        titled("Daily average AQI by city")
        s = df.groupby(["date", "city"])["aqi"].mean().reset_index()
        show(px.line(s, x="date", y="aqi", color="city", labels={"aqi": "AQI"}), 360)

    a, b = st.columns(2)
    with a, card():
        titled("Share of hours in each AQI category")
        cats = df["aqi_category"].value_counts().reindex(config.AQI_CATEGORIES).fillna(0).reset_index()
        cats.columns = ["category", "hours"]
        fig = px.pie(cats, names="category", values="hours", hole=.58, color="category", color_discrete_map=CAT_COLORS)
        fig.update_traces(textinfo="percent", marker=dict(line=dict(color=P["card"], width=2)))
        show(fig, 320)
    with b, card():
        titled("Mean AQI by city")
        show(bar_fig(by_city.sort_values(), "AQI", horizontal=True), 320)

    a, b = st.columns(2)
    with a, card():
        titled(f"{label(var)} — daily average")
        show(line_fig(temporal(df, var, "date"), label(var)), 300)
    with b, card():
        titled(f"{label(var)} — by hour of day")
        show(line_fig(temporal(df, var, "hour"), label(var)), 300)

    with card():
        titled("Latest reading per city")
        last = df.sort_values("timestamp").groupby("city").tail(1)
        t = last[["city", "timestamp", "aqi", "aqi_category", "pm2_5", "pm10", "temperature", "humidity", "wind_speed"]]
        html_table(t.sort_values("aqi", ascending=False))
        st.write("")


def page_etl() -> None:
    page_header("ETL pipeline", "Extract from the API, transform and validate with pandas and Pydantic, load to CSV.",
                [("Source", ETL["extract"]["origin"], True), ("Rows", f"{ETL['transform']['rows_in']:,} → {ETL['load']['final_rows']:,}", False),
                 ("Last run", f"{pd.Timestamp(ETL['generated_at']):%d %b, %H:%M}", False)])
    ex, tr, ld, q = ETL["extract"], ETL["transform"], ETL["load"], ETL["quality"]
    v, dup = tr["validation"], tr["duplicates"]

    stepper(ETL)
    st.caption(f"Report generated {ETL['generated_at']} · data from {ETL['date_range']['start']} to {ETL['date_range']['end']}")
    st.write("")

    with card():
        titled("Run the pipeline now", "Calls the APIs live, then re-cleans and re-loads. Safe to repeat: the CSV is overwritten, never appended.")
        a, b, c3 = st.columns([2, 2, 1])
        mode = a.radio("Source", ["Live API call", "Saved raw copy"], horizontal=True, label_visibility="collapsed")
        days = b.slider("Days of history", 1, config.MAX_PAST_DAYS, config.settings.past_days)
        if c3.button("Run ETL"):
            buf = io.StringIO()
            with st.spinner("Running ETL…"), contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try:
                    etl_pipeline.run("api" if mode == "Live API call" else "saved", days)
                except Exception as exc:
                    print(f"ERROR: {exc}")
            st.session_state["etl_log"] = buf.getvalue()
            st.cache_data.clear()
            st.rerun()
        if st.session_state.get("etl_log"):
            st.code(st.session_state["etl_log"], language="text")
        st.write("")

    a, b = st.columns(2)
    with a, card():
        titled("1 · Extract")
        key_txt = ("configured (OPENWEATHER_API_KEY, read from .env by pydantic-settings)" if ex["api_key_configured"]
                   else "not set (keyless provider in use)")
        items = [("Source", ex["origin"]), ("Air-quality provider", ex["air_provider"]),
                 ("Weather provider", ex["weather_provider"])]
        items += [(f"{k} endpoint", v) for k, v in ex.get("endpoints", {}).items()]
        items += [("Cities", ", ".join(ex["cities"])), ("API key", key_txt),
                  ("Rows × columns", f"{ex['original_rows']:,} × {ex['original_columns']}")]
        html_table(pd.DataFrame(items, columns=["Item", "Value"]))
        st.write("")
        if ex.get("query_parameters"):
            titled("Query parameters")
            html_table(pd.DataFrame({"Parameter": list(ex["query_parameters"]),
                                     "Meaning / value": [str(x) for x in ex["query_parameters"].values()]}))
        if ex.get("fallback_reason"):
            st.warning(f"The API was unavailable, so the saved raw copy was used: {ex['fallback_reason']}")
        st.caption(ex["attribution"])
        st.write("")
    with b, card():
        titled("2 · Transform — what was done")
        for i, t in enumerate(tr["transformations"], 1):
            st.markdown(f"{i}. {t}")
        st.write("")
        titled("Rows before and after")
        fig = px.bar(x=[tr["rows_in"], dup["remaining"], v["rows_valid"], ld["final_rows"]],
                     y=["Extracted", "After duplicates", "After validation", "Loaded"], orientation="h")
        fig.update_traces(marker_color=P["accent"])
        fig.update_yaxes(autorange="reversed", title_text="")
        show(fig, 220)

    a, b = st.columns(2)
    with a, card():
        titled("Missing values before and after cleaning")
        miss = pd.DataFrame({"column": list(tr["missing_before"]), "before": list(tr["missing_before"].values())})
        miss["after"] = miss["column"].map(tr["missing_after"])
        html_table(miss[(miss["before"] > 0) | (miss["after"] > 0)] if (miss[["before", "after"]].sum().sum() > 0)
                   else pd.DataFrame({"result": ["No missing values in this run"]}))
        if tr["missing_decisions"]:
            st.caption("; ".join(f"{k}: {v_}" for k, v_ in tr["missing_decisions"].items()))
        st.write("")
    with b, card():
        titled("Data-quality scores")
        for name, key in [("Completeness", "completeness_pct"), ("Validity", "validity_pct"),
                          ("Uniqueness", "uniqueness_pct"), ("Overall", "overall_quality_pct")]:
            st.progress(min(max(q[key] / 100, 0.0), 1.0), text=f"{name}: {q[key]:.2f}%")

    with card():
        titled("3 · Validate with Pydantic", "Constraints declared in etl/schema.py (AirQualityRecord).")
        html_table(pd.DataFrame({"Field": list(v["rules"]), "Constraint": list(v["rules"].values()),
                                 "Rejections": [sum(n for k, n in v["errors_by_constraint"].items() if k.startswith(f + ":")) for f in v["rules"]]}))
        st.write("")
        titled("Rejected records")
        if config.REJECTED_PATH.exists():
            rej = pd.read_csv(config.REJECTED_PATH)
            html_table(rej[["city", "timestamp", "rejection_reason", "failed_constraint"]], 50)
        else:
            callout("No rows were rejected in this run. Try the validator below to see a record being rejected.")
        st.write("")

    with card():
        titled("Try the validator", "Change a value and see whether the model accepts the record and which constraint it breaks.")
        c = st.columns(4)
        humidity = c[0].number_input("Humidity (%)", value=60.0, step=5.0)
        wind_dir = c[1].number_input("Wind direction (°)", value=180.0, step=10.0)
        temp = c[2].number_input("Temperature (°C)", value=18.0, step=1.0)
        pm25 = c[3].number_input("PM2.5 (µg/m³)", value=85.0, step=5.0)
        rec = {"timestamp": pd.Timestamp("2026-12-01 08:00"), "city": "Lahore", "latitude": 31.52, "longitude": 74.36,
               "pm10": 140.0, "pm2_5": pm25, "carbon_monoxide": 700.0, "nitrogen_dioxide": 40.0, "sulphur_dioxide": 12.0,
               "ozone": 55.0, "dust": 20.0, "temperature": temp, "humidity": humidity, "precipitation": 0.0,
               "wind_speed": 6.0, "wind_direction": wind_dir, "pressure": 1016.0}
        try:
            AirQualityRecord.model_validate(rec)
            callout("Accepted: every field is inside its allowed range.")
        except ValidationError as exc:
            for e in exc.errors():
                callout(f"Rejected: <b>{e['loc'][0]}</b> — {e['msg']} (got {e['input']}); constraint type <code>{e['type']}</code>")
        st.write("")

    with card():
        titled("4 · Load")
        rows = [("Cleaned CSV", ld["csv_path"]), ("Rows written", f"{ld['final_rows']:,}"),
                ("Rows after read_csv reload", f"{ld['reloaded_rows']:,}"),
                ("Duplicate (city, timestamp) keys after reload", ld["duplicate_keys_after_reload"])]
        if ld.get("sqlite_table"):
            rows.append((f"SQLite table '{ld['sqlite_table']}'", f"{ld['sqlite_rows']:,} rows"))
        rows.append(("Status", ld["status"]))
        html_table(pd.DataFrame(rows, columns=["Item", "Value"]))
        st.caption("to_csv(index=False) overwrites the file, the SQLite table is replaced, and rows are unique per city and hour, so a rerun cannot add duplicates.")
        st.write("")

    with card():
        titled("Outlier analysis (IQR and Z-score) — extremes kept as genuine events")
        html_table(pd.DataFrame(tr["outliers"]))
        st.write("")


def page_eda() -> None:
    page_header("Exploratory data analysis", "Each question is answered with a statistic or plot and a finding computed from the data.",
                [("Records", f"{len(df):,}", True), ("Cities", str(df["city"].nunique()), False),
                 ("Period", f"{df['timestamp'].min():%d %b} – {df['timestamp'].max():%d %b}", False)])
    c = st.columns(4)
    kpi(c[0], "Records", f"{len(df):,}", accent=True)
    kpi(c[1], "Features", df.shape[1])
    kpi(c[2], "Cities", df["city"].nunique())
    kpi(c[3], "Period", f"{df['timestamp'].min():%d %b} – {df['timestamp'].max():%d %b}")
    st.write("")

    section("Five questions", "Each one has a chart and a finding written from the numbers.")
    for i, q in enumerate(an.key_questions(df), 1):
        with card():
            titled(f"Question {i}: {q.question}")
            if q.kind == "line":
                show(line_fig(q.data, q.ylabel), 280)
            else:
                show(bar_fig(q.data, q.ylabel, horizontal=(q.kind == "bar_h")), 280)
            callout(f"<b>Finding.</b> {q.finding}")
            with st.expander("The pandas behind this"):
                st.code(q.pandas_code, language="python")
        st.write("")

    section("Distribution and statistics")
    a, b = st.columns(2)
    with a, card():
        titled(f"Distribution of {label(var)}")
        h = an.histogram(df[var])
        fig = px.bar(x=h["centers"], y=h["counts"], labels={"y": "hours"})
        fig.update_traces(marker_color=P["accent"])
        show(fig, 300)
        skew = "mean above median: right-skewed, a tail of severe episodes" if h["mean"] > h["median"] else "mean at or below median"
        st.caption(f"Mean {h['mean']:.1f} · median {h['median']:.1f} ({skew}).")
    with b, card():
        titled(f"Box-plot statistics for {label(var)}")
        box = an.boxplot_stats(df[var])
        html_table(pd.DataFrame({"Statistic": [k.replace("_", " ").capitalize() for k in box], "Value": [round(x, 2) for x in box.values()]}))
        st.write("")
    with card():
        titled("Descriptive statistics")
        html_table(an.descriptive_statistics(df))
        st.write("")

    with card():
        titled("Correlation matrix")
        corr = an.correlation_matrix(df)
        fig = px.imshow(corr.rename(index=label, columns=label), text_auto=".2f", zmin=-1, zmax=1, aspect="auto",
                        color_continuous_scale=["#B5495B", P["card"], P["accent"]])
        fig.update_xaxes(tickangle=-40, side="bottom")
        show(fig, 620)
        for t in an.correlation_insights(corr):
            st.markdown(f"- {t}")
        st.write("")

    with card():
        titled("Ask your own question", "Group any column and see the pandas line that produces the answer.")
        c = st.columns(4)
        grp = c[0].selectbox("Group by", ["city", "hour", "day_of_week", "is_weekend", "season", "aqi_category"])
        what = c[1].selectbox("Measure", an.available(df), format_func=label)
        agg = c[2].selectbox("Statistic", ["mean", "max", "min", "median", "count"])
        city = c[3].selectbox("City", ["All cities"] + sorted(df["city"].unique()))
        res, code = an.custom_query(df, grp, what, agg, city)
        show(bar_fig(res.round(2), f"{agg} of {label(what)}"), 300)
        st.code(code, language="python")

    with card():
        titled("Missing values in the current selection")
        html_table(an.missing_summary(df))
        st.write("")


def page_air() -> None:
    page_header("Air quality", "Pollutant levels by city, category and time of day.")
    with card():
        titled("Pollutants by city", "Each pollutant as a percentage of its highest city average, so different units can share one chart.")
        cols = [c for c in an.available(df, list(config.POLLUTANTS)) if c != "aqi"]
        means = df.groupby("city")[cols].mean()
        pct = (means / means.max() * 100).round(1)
        pct.columns = [label(c) for c in pct.columns]
        long = pct.reset_index().melt(id_vars="city", var_name="pollutant", value_name="% of highest city mean")
        show(px.bar(long, x="city", y="% of highest city mean", color="pollutant", barmode="group"), 400)
    with card():
        titled("AQI category mix by city", "Share of hours in each category.")
        mix = pd.crosstab(df["city"], df["aqi_category"], normalize="index").reindex(columns=config.AQI_CATEGORIES, fill_value=0) * 100
        long = mix.reset_index().melt(id_vars="city", var_name="category", value_name="% of hours")
        show(px.bar(long, x="city", y="% of hours", color="category", color_discrete_map=CAT_COLORS,
                    category_orders={"category": config.AQI_CATEGORIES}), 380)
    a, b = st.columns(2)
    with a, card():
        titled(f"{label(var)} — by hour of day")
        show(line_fig(temporal(df, var, "hour"), label(var)), 300)
    with b, card():
        titled(f"{label(var)} — by weekday")
        show(bar_fig(temporal(df, var, "dow"), label(var)), 300)
    with card():
        titled(f"{label(var)} — daily average")
        show(line_fig(temporal(df, var, "date"), label(var)), 320)


def page_weather() -> None:
    page_header("Weather", "Temperature, humidity, wind and pressure, and how they relate to air quality.")
    wvar = st.selectbox("Weather variable", an.available(df, list(config.WEATHER)), format_func=label)
    with card():
        titled(f"{label(wvar)} — daily average")
        show(line_fig(temporal(df, wvar, "date"), label(wvar)), 340)
    a, b = st.columns(2)
    with a, card():
        titled(f"{label(wvar)} — by city")
        show(bar_fig(df.groupby("city")[wvar].mean().sort_values(), label(wvar), horizontal=True), 320)
    with b, card():
        titled(f"{label(wvar)} — by hour of day")
        show(line_fig(temporal(df, wvar, "hour"), label(wvar)), 320)
    with card():
        titled(f"AQI against {label(wvar)}", "Random sample of up to 800 hourly records.")
        sample = df.sample(min(800, len(df)), random_state=1)
        show(px.scatter(sample, x=wvar, y="aqi", color="city", opacity=.7, labels={wvar: label(wvar), "aqi": "AQI"}), 420)


def page_cities() -> None:
    page_header("Cities", "Ranking and comparison. The ranking uses all cities in the chosen date range.")
    with card():
        titled("City ranking by mean AQI")
        html_table(an.city_ranking(df_dates).rename(columns=label))
        st.write("")
    a, b = st.columns(2)
    with a, card():
        titled(f"{label(var)} by city")
        show(bar_fig(df_dates.groupby("city")[var].mean().sort_values(), label(var), horizontal=True), 340)
    with b, card():
        titled("Mean temperature by city")
        show(bar_fig(df_dates.groupby("city")["temperature"].mean().sort_values(), "°C", horizontal=True, color="#C9772E"), 340)
    with card():
        titled(f"{label(var)} — city by hour of day", "Darker cells mean higher values.")
        heat = df_dates.pivot_table(index="city", columns="hour", values=var, aggfunc="mean")
        fig = px.imshow(heat, aspect="auto", labels={"x": "Hour", "y": "", "color": label(var)},
                        color_continuous_scale=heat_ramp())
        show(fig, 360)
    with card():
        titled(f"Weekly {label(var)} by city")
        wk = df.assign(week_start=df["date"].dt.to_period("W-SUN").dt.start_time).groupby(["week_start", "city"])[var].mean().reset_index()
        show(px.line(wk, x="week_start", y=var, color="city", labels={var: label(var)}), 380)


def page_data() -> None:
    page_header("Cleaned dataset", "The CSV written by the ETL, filtered by the sidebar selections.")
    a, b, c = st.columns([3, 3, 1])
    search = a.text_input("Search", placeholder="City, season, category, weekday or date…").strip().lower()
    cols = b.multiselect("Columns", list(DF.columns), default=list(DF.columns))
    n = c.number_input("Rows", min_value=10, max_value=2000, value=200, step=50)
    view = df
    if search:
        mask = pd.Series(False, index=view.index)
        for col in ["city", "season", "aqi_category", "month_name", "day_of_week"]:
            mask |= view[col].astype(str).str.lower().str.contains(search, regex=False)
        mask |= view["timestamp"].dt.strftime("%Y-%m-%d %H:%M").str.contains(search, regex=False)
        view = view[mask]
    view = view[cols] if cols else view
    st.caption(f"{len(view):,} matching rows · showing the first {min(int(n), len(view)):,}")
    html_table(view, int(n))
    st.write("")
    st.download_button("Download filtered data (CSV)", view.to_csv(index=False).encode("utf-8"),
                       file_name="air_quality_filtered.csv", mime="text/csv")


def page_about() -> None:
    page_header("About", "What this project does and where the data comes from.", [])
    st.markdown(f"""
**Project.** Phase 01 of *Pakistan Air Quality and Weather*: an ETL pipeline followed by a structured exploratory analysis.
Machine learning, prediction and MLflow belong to later phases.

**Extract.** Hourly pollutants from the OpenWeather Air Pollution API (free key, read from `.env` with pydantic-settings)
and hourly weather from Open-Meteo (no key). Without a key the pipeline uses Open-Meteo's keyless air-quality API instead.

**Transform.** Duplicates removed, types fixed, gaps filled per city (interpolation, then median), every row checked by
a Pydantic model, calendar features added, outliers analysed but kept.

**Load.** `data/processed/cleaned_dataset.csv` (written with `index=False`, overwritten on each run) and a SQLite table.

**AQI.** The API gives concentrations, not an index, so a numeric AQI is derived from PM2.5 using the US EPA breakpoints.
It reflects PM2.5 only.

**Limits.** Air-quality values are CAMS model estimates on a coarse grid, not ground-station readings.
The data covers only the recent past, so seasonal conclusions are limited.

**Stack.** Python · pandas · NumPy · Pydantic · pydantic-settings · requests · SQLite · Streamlit · Plotly
""")
    st.caption("Data: OpenWeather (air pollution, ODbL) and Open-Meteo.com (weather, CC BY 4.0).")


{"Overview": page_overview, "ETL pipeline": page_etl, "EDA": page_eda, "Air quality": page_air,
 "Weather": page_weather, "Cities": page_cities, "Data": page_data, "About": page_about}[page]()
