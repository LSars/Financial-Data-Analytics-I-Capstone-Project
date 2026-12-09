"""Where should a finance graduate live? A county fit finder.

Flow: a quiz with one question per screen -> Submit -> results (ranking, charts, comparison)
-> "How this works" at the end (weights, sources, method, caveats).
Run locally:  streamlit run app.py
"""
import json
import urllib.parse
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

from lib import proximity, theme
from lib.scoring import (BY_KEY, CAREER_STYLES, DISTANCE_BANDS, FACTORS, IMPORTANCE, MPH, SETTINGS, factor_scores,
                         fit_score, weights)

DATA = Path(__file__).resolve().parent / "data"
st.set_page_config(page_title="County Fit Finder", page_icon="🚀", layout="wide")
theme.inject()
LEVELS = list(IMPORTANCE)
COLOR_A, COLOR_B = "#00e5ff", "#ffd23f"


@st.cache_data
def load():
    d = pd.read_csv(DATA / "counties.csv", dtype={"fips": str})
    d["rucc"] = d.rucc.astype(int)
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    shapes = json.loads((DATA / "county_shapes.geojson").read_text(encoding="utf-8"))
    states = json.loads((DATA / "state_shapes.geojson").read_text(encoding="utf-8"))
    return d, meta, shapes, states


d, meta, SHAPES, STATES = load()

# ---------------------------------------------------------------- session state
ss = st.session_state
ss.setdefault("view", "quiz")
ss.setdefault("step", 0)
ss.setdefault("ans", {**{f.key: "Somewhat" for f in FACTORS},
                      "career": "No preference", "place": "No preference", "band": "No preference", "home": None})
A = ss.ans


def steps():
    """The quiz questions, in order. Follow-up questions appear only when they apply."""
    s = [("imp", "rent"), ("imp", "col"), ("imp", "crime"), ("imp", "unemployment"), ("imp", "pay"),
         ("imp", "labor_force"), ("pref", "career")]
    if CAREER_STYLES[A["career"]]:
        s.append(("imp", "job_change"))
    s.append(("pref", "place"))
    if SETTINGS[A["place"]]:
        s.append(("imp", "setting"))
    s.append(("pref", "band"))
    if DISTANCE_BANDS[A["band"]]:
        s.append(("home", "home"))
        if A["home"]:
            s.append(("imp", "distance"))
    s.append(("review", "review"))
    return s


PREF_Q = {
    "career": ("How do you plan to grow your career?", CAREER_STYLES,
               "Steady job markets suit climbing one ladder; fast-changing ones suit moving between jobs."),
    "place": ("What kind of place do you want to live in?", SETTINGS, None),
    "band": (f"How far from home do you want to live? (driving time at {MPH} mph)", DISTANCE_BANDS, None),
}


def go(delta):
    ss.step = max(0, min(ss.step + delta, len(steps()) - 1))


def submit():
    ss.view = "results"


def retake():
    ss.view, ss.step = "quiz", 0


# ---------------------------------------------------------------- scoring (from the saved answers)
def effective_answers():
    eff = {f.key: A[f.key] for f in FACTORS}
    if not CAREER_STYLES[A["career"]]:
        eff["job_change"] = "Not important"
    if not SETTINGS[A["place"]]:
        eff["setting"] = "Not important"
    if not DISTANCE_BANDS[A["band"]] or not A["home"]:
        eff["distance"] = "Not important"
    return eff


def compute():
    eff = effective_answers()
    w = weights(eff)
    data = d.copy()
    band = DISTANCE_BANDS[A["band"]] if A["home"] else None
    if A["home"] and band:
        dist = proximity.distances_miles(A["home"]["lat"], A["home"]["lon"]).set_index("fips").distance_mi
        data["distance_mi"] = data.fips.map(dist)
        data["drive_hours"] = data.distance_mi / MPH
    sc = factor_scores(data, CAREER_STYLES[A["career"]], SETTINGS[A["place"]], band)
    data["fit_score"] = fit_score(sc, w) if w.sum() > 0 else np.nan
    ranked = data.assign(**{f"score_{k}": sc[k] for k in sc}).sort_values(
        ["fit_score", "fips"], ascending=[False, True]).reset_index(drop=True)
    ranked.index = ranked.index + 1
    ranked.index.name = "Rank"
    return eff, w, ranked


def weights_table(eff, w):
    t = pd.DataFrame({
        "Factor": [f.label for f in FACTORS],
        "Your answer": [eff[f.key] for f in FACTORS],
        "Points": [IMPORTANCE[eff[f.key]] for f in FACTORS],
        "Weight (%)": [round(w[f.key] * 100, 1) for f in FACTORS],
        "Better when": [{"lower": "lower", "higher": "higher"}.get(f.direction, "closer to your choice")
                        for f in FACTORS],
    })
    if CAREER_STYLES[A["career"]]:
        t.loc[t.Factor == "Job change", "Better when"] = {"lower": "lower (steady)", "higher": "higher (hopping)"}[
            CAREER_STYLES[A["career"]]]
    return t


VALUE_COLS = {  # column -> header with unit
    "rent": "Rent ($/month)", "violent_rate": "Violent crime (per 100k)", "property_rate": "Property crime (per 100k)",
    "col_index": "Cost of living (index, US = 100)", "unemployment_rate": "Unemployment (%)",
    "avg_pay": "Average pay ($/year)", "labor_force_change": "Labor force change 2018-23 (%)",
    "job_change": "Job change 2024-25 (%)", "rucc": "Rural-urban code (1-9)",
    "distance_mi": "Distance from home (miles)", "drive_hours": "Drive time (hours at 65 mph)",
}
FORMATS = {"rent": "$%.0f", "violent_rate": "%.0f", "property_rate": "%.0f", "col_index": "%.1f",
           "unemployment_rate": "%.1f", "avg_pay": "$%.0f", "labor_force_change": "%.1f", "job_change": "%.1f",
           "rucc": "%d", "distance_mi": "%.0f", "drive_hours": "%.1f"}


def fmt(col, v):
    if pd.isna(v):
        return "—"
    f = FORMATS.get(col, "%.1f")
    if f == "%d":
        return f"{int(v)}"
    dec = int(f.split(".")[1][0])
    return ("$" if f.startswith("$") else "") + f"{v:,.{dec}f}"


def shade(t):
    """0 -> deep indigo, 1 -> neon magenta (a sequential scale: brighter = better fit)."""
    lo, hi = np.array([30, 22, 78]), np.array([255, 79, 216])
    return [int(c) for c in lo + (hi - lo) * t] + [220]


N_PINS = 10
PIN_GOLD, PIN_SILVER, PIN_BRONZE = "#FFC83D", "#C9D1D9", "#CD7F32"
BLUE_DARK, BLUE_LIGHT = np.array([12, 44, 110]), np.array([150, 200, 255])


def pin_color(rank):
    """Gold #1, silver #2, bronze #3; ranks 4..N_PINS run from dark blue (better) to light blue."""
    if rank <= 3:
        return [PIN_GOLD, PIN_SILVER, PIN_BRONZE][rank - 1]
    t = (rank - 4) / max(N_PINS - 4, 1)
    r, g, b = (BLUE_DARK + (BLUE_LIGHT - BLUE_DARK) * t).astype(int)
    return f"#{r:02x}{g:02x}{b:02x}"


def pin_url(rank):
    """A map pin with its rank number drawn inside the pin head, so the number never drifts off the pin."""
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='48' height='64' viewBox='0 0 48 64'>"
           f"<path d='M24 2C12 2 3 11 3 23c0 16 21 38 21 38s21-22 21-38C45 11 36 2 24 2z' fill='{pin_color(rank)}' "
           f"stroke='#0b0b1e' stroke-width='3'/><circle cx='24' cy='23' r='13' fill='white'/>"
           f"<text x='24' y='29' text-anchor='middle' font-family='Arial, sans-serif' font-weight='700' "
           f"font-size='{17 if rank < 10 else 14}' fill='#0b0b1e'>{rank}</text></svg>")
    return "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(svg)


STAT_NAMES = {"rent": "Rent", "crime": "Crime (per 100k)", "col": "Cost of living", "unemployment": "Unemployment",
              "pay": "Average pay", "labor_force": "Labor force 2018-23", "job_change": "Job change 2024-25",
              "setting": "Rural-urban code", "distance": "Distance from home"}
STAT_UNITS = {"rent": "/month", "col": " (US = 100)", "unemployment": "%", "pay": "/year", "labor_force": "%",
              "job_change": "%", "setting": " (1-9)", "distance": " mi"}


def stat_value(r, key):
    """One factor's value for a county, with its unit, for the map tooltip table."""
    if key == "crime":
        return f"{r.violent_rate:,.0f} violent · {r.property_rate:,.0f} property"
    col = BY_KEY[key].columns[0]
    return f"{fmt(col, r[col])}{STAT_UNITS[key]}"


TD = "padding:2px 10px 2px 0;color:#9aa4c7;white-space:nowrap"
TV = "padding:2px 0;text-align:right;font-weight:600;white-space:nowrap"
TOOLTIP_HTML = (
    "<div style='font-family:Arial,sans-serif;font-size:12px;min-width:220px'>"
    "<div style='font-weight:700;font-size:13px;margin-bottom:4px'>{t_title}</div>"
    "<table style='border-collapse:collapse;width:100%'>"
    f"<tr><td style='{TD}'>Rank</td><td style='{TV}'>{{t_rank}}</td></tr>"
    f"<tr><td style='{TD}'>Fit score</td><td style='{TV}'>{{t_fit}}</td></tr>"
    f"<tr><td colspan='2' style='padding-top:4px;color:#9aa4c7;font-size:11px'>{{t_note}}</td></tr>"
    + "".join(f"<tr><td style='{TD}'>{{k{i}}}</td><td style='{TV}'>{{v{i}}}</td></tr>" for i in (1, 2, 3))
    + "</table></div>")
TOOLTIP_STYLE = {"backgroundColor": "rgba(14,14,40,0.95)", "color": "#ffffff", "border": "1px solid #3a3f7a",
                 "borderRadius": "6px", "padding": "8px 10px"}


def tip_fields(r, rank, top3):
    t = {"t_title": r.label, "t_rank": f"#{rank:,}", "t_fit": f"{r.fit_score:.1f} / 100",
         "t_note": "Your top weighted factors" if len(top3) else ""}
    for i in (1, 2, 3):
        k = top3[i - 1] if i <= len(top3) else None
        t[f"k{i}"] = STAT_NAMES[k] if k else ""
        t[f"v{i}"] = stat_value(r, k) if k else ""
    return t


def county_map(ranked, w, highlight=None, height=520):
    """County outlines. Without `highlight`: every county shaded by fit score, with a ranked pin on each of the
    top N_PINS counties. With `highlight` ({fips: [r, g, b, a]}): only those counties, in their colors.
    Hovering a county or pin shows a small table: rank, fit score and the visitor's three most heavily
    weighted factors."""
    top3 = list(w[w > 0].sort_values(ascending=False, kind="stable").index[:3])
    v = ranked.fit_score
    vmin, vmax = v.min(), v.max()
    rows = {r.fips: (rk, r) for rk, r in ranked.iterrows()}
    geo = {"type": "FeatureCollection", "features": []}
    for feat in SHAPES["features"]:
        f = feat["properties"]["fips"]
        if highlight is not None and f not in highlight:
            continue
        rk, r = rows[f]
        t = 0.0 if vmax == vmin else (r.fit_score - vmin) / (vmax - vmin)
        props = {"color": shade(t) if highlight is None else highlight[f], **tip_fields(r, rk, top3)}
        geo["features"].append({"type": "Feature", "geometry": feat["geometry"], "properties": props})
    layers = [
        # counties: filled shapes with crisp dark outlines
        pdk.Layer("GeoJsonLayer", geo, stroked=True, filled=True, pickable=True,
                  get_fill_color="properties.color", get_line_color=[6, 4, 22, 235],
                  get_line_width=400, line_width_min_pixels=0.8 if highlight is None else 2),
        # states: bright outlines drawn on top so state borders stand out from county borders
        pdk.Layer("GeoJsonLayer", STATES, stroked=True, filled=False, pickable=False,
                  get_line_color=[255, 255, 255, 235], get_line_width=1500, line_width_min_pixels=1.8),
    ]
    if highlight is None:
        pins = []
        for rk, r in list(ranked.head(N_PINS).iterrows())[::-1]:  # draw #1 last so it sits on top
            pins.append({"position": [float(r.lon), float(r.lat)],
                         "icon": {"url": pin_url(rk), "id": f"pin{rk}", "width": 48, "height": 64, "anchorY": 64},
                         **tip_fields(r, rk, top3)})
        layers.append(pdk.Layer("IconLayer", pins, get_icon="icon", get_position="position", get_size=4,
                                size_scale=10, pickable=True))
    if highlight:
        pts = ranked[ranked.fips.isin(highlight)]
        span = max(pts.lat.max() - pts.lat.min(), (pts.lon.max() - pts.lon.min()) / 1.6)
        zoom = 6.5 if span < 1.5 else 5.5 if span < 4 else 4.5 if span < 9 else 3.5
        view = pdk.ViewState(latitude=float(pts.lat.mean()), longitude=float(pts.lon.mean()), zoom=zoom)
    else:
        view = pdk.ViewState(latitude=38.5, longitude=-96, zoom=3.3)
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, map_style=None,
                             views=[pdk.View(type="MapView", controller={"scrollZoom": False})],
                             tooltip={"html": TOOLTIP_HTML, "style": TOOLTIP_STYLE}), height=height)


def pin_legend():
    chips = "".join(
        f"<span style='display:inline-flex;align-items:center;margin-right:10px'>"
        f"<span style='display:inline-block;width:12px;height:12px;border-radius:50%;background:{pin_color(k)};"
        f"border:1px solid #0b0b1e;margin-right:4px'></span>#{k}</span>" for k in range(1, N_PINS + 1))
    st.markdown(f"<small>📍 Pins: {chips}</small>", unsafe_allow_html=True)


# ================================================================ QUIZ VIEW
def quiz():
    st.title("🚀 County Fit Finder")
    st.caption("Mission: find the U.S. counties that best fit a new finance graduate's priorities. "
               f"{meta['counties']:,} counties on the star chart.")
    for k in list(A):  # pick up a widget change from this rerun before counting the questions
        if f"w_{k}" in ss:
            A[k] = ss[f"w_{k}"]
    s = steps()
    ss.step = min(ss.step, len(s) - 1)
    kind, key = s[ss.step]
    theme.rocket_progress(ss.step + 1, len(s))
    box = st.container(border=True)
    ok_next = True
    with box:
        theme.window_bar(f"MISSION_CONTROL.EXE · CHECKPOINT {ss.step + 1}")
        if kind == "imp":
            f = BY_KEY[key]
            st.subheader(f.question)
            st.caption(f"{f.label} — measured as {f.unit}.")
            A[key] = st.select_slider("Importance", LEVELS, value=A[key], key=f"w_{key}",
                                      label_visibility="collapsed")
        elif kind == "pref":
            q, opts, help_ = PREF_Q[key]
            st.subheader(q)
            if help_:
                st.caption(help_)
            A[key] = st.radio(q, list(opts), index=list(opts).index(A[key]), key=f"w_{key}",
                              label_visibility="collapsed")
            if key == "band" and DISTANCE_BANDS[A[key]] is None:
                A["home"] = None
        elif kind == "home":
            st.subheader("Where is home?")
            st.caption("Type a town and state (Fayetteville, AR) or a 5-digit ZIP code, then confirm it on the map.")
            text = st.text_input("Home", value=ss.get("home_text", ""), key="w_home_text",
                                 label_visibility="collapsed", placeholder="Town, ST  or  ZIP code")
            ss.home_text = text
            if text:
                hits = proximity.locate(text)
                if not hits:
                    st.warning("We could not find that place. Try 'Town, ST' or a 5-digit ZIP code.")
                else:
                    pick = hits[0]
                    if len(hits) > 1:
                        lab = st.selectbox("Several places match. Which one?", [h.label for h in hits], key="w_pick")
                        pick = next(h for h in hits if h.label == lab)
                    st.pydeck_chart(proximity.home_map(pick), height=320)
                    st.caption(f"Red dot: {pick.label}. Source: U.S. Census Bureau 2025 Gazetteer.")
                    confirmed = A["home"] and A["home"]["label"] == pick.label
                    if confirmed:
                        st.success(f"Home set to {pick.label}.")
                    elif st.button("Yes, that's my home", type="primary"):
                        A["home"] = {"label": pick.label, "lat": pick.lat, "lon": pick.lon}
                        st.rerun()
            ok_next = bool(A["home"])
            if not ok_next:
                st.info("Confirm your home to continue, or go back and choose 'No preference'.")
        else:  # review
            st.subheader("All systems go. Ready to launch?")
            eff = effective_answers()
            rows = [(BY_KEY[k].label, eff[k]) for k in BY_KEY]
            st.table(pd.DataFrame(rows, columns=["Factor", "Importance"]).set_index("Factor"))
            st.caption(f"Career style: {A['career']} · Setting: {A['place']} · Distance: {A['band']}"
                       + (f" from {A['home']['label']}" if A["home"] and DISTANCE_BANDS[A["band"]] else ""))
            if weights(eff).sum() == 0:
                st.warning("Every factor is 'Not important', so there is nothing to rank on. Go back and raise one.")
                ok_next = False
    c1, _, c3 = st.columns([1, 3, 1])
    c1.button("◀ Back", on_click=go, args=(-1,), disabled=ss.step == 0, width="stretch")
    if kind == "review":
        c3.button("🚀 Launch", type="primary", on_click=submit, disabled=not ok_next, width="stretch")
    else:
        c3.button("Next ▶", type="primary", on_click=go, args=(1,), disabled=not ok_next, width="stretch")


# ================================================================ RESULTS VIEW
def results():
    eff, w, ranked = compute()
    active = [f for f in FACTORS if w[f.key] > 0]
    top = ranked.iloc[0]
    h1, h2 = st.columns([4, 1])
    h1.title("🛰️ Mission report")
    h2.button("↺ Relaunch the quiz", on_click=retake, width="stretch")
    theme.marquee(f"★ TRANSMISSION RECEIVED ★ TOUCHDOWN AT {top.label.upper()} · FIT SCORE {top.fit_score:.1f} ★ "
                  f"{len(ranked):,} COUNTIES SCANNED ★ YOUR LEADERBOARD IS BELOW ★")
    st.caption(f"Your #1 match is **{top.label}** with a fit score of {top.fit_score:.1f} out of 100. "
               f"{len(active)} factors count, weighted by your answers (see How this works at the bottom).")

    # ---- compare toggle; the picks come from rows ticked in the ranking table (saved from the last click)
    compare = st.toggle("⇄ Compare two counties", key="cmp_on",
                        help="Turn on, then tick two counties in the leaderboard below.")
    n = ss.get("n_show", 25)
    show_ranks = list(ranked.index[:n])
    picked = []
    if compare and ss.get("rank_tbl"):
        rows_sel = sorted(ss["rank_tbl"]["selection"]["rows"])
        picked = [show_ranks[i] for i in rows_sel if i < len(show_ranks)]
    pair = picked[:2] if len(picked) >= 2 else None
    if compare and not pair:
        st.info("Tick two counties in the leaderboard below (boxes on the left) to compare them."
                + (f" One picked so far: {ranked.loc[picked[0], 'label']}." if picked else ""))
    if compare and len(picked) > 2:
        st.warning("Only the first two ticked counties (highest ranked) are compared. Untick the others.")

    # ---- map at the top
    if pair:
        ra, rb = ranked.loc[pair[0]], ranked.loc[pair[1]]
        a, b = ra.label, rb.label
        st.header(f"{a}  vs  {b}")
        hexrgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)] + [230]
        county_map(ranked, w, highlight={ra.fips: hexrgb(COLOR_A), rb.fips: hexrgb(COLOR_B)}, height=460)
        st.caption(f"Only the two counties you picked: cyan = {a} (#{pair[0]}), yellow = {b} (#{pair[1]}). "
                   "Outlines: U.S. Census Bureau cartographic boundaries.")
    else:
        st.header("🌌 Your landing zones")
        county_map(ranked, w)
        pin_legend()
        lo_, hi_ = ranked.fit_score.min(), ranked.fit_score.max()
        swatches = "".join(f"<span style='display:inline-block;width:28px;height:12px;background:rgb"
                           f"{tuple(shade(t)[:3])}'></span>" for t in np.linspace(0, 1, 6))
        st.markdown(f"<small>Fit score: {lo_:.0f} {swatches} {hi_:.0f} &nbsp;(brighter = better fit)</small>",
                    unsafe_allow_html=True)
        st.caption(f"Each shape is a county ({len(ranked):,}), with state borders in white; hover for its rank and score. 📍 Pins mark your top "
                   f"{N_PINS} counties; hover a pin to see its values for your three most heavily weighted factors. "
                   "Outlines: U.S. Census Bureau cartographic boundaries (2024; Connecticut 2021).")

    # ---- ranking table
    st.header("🏆 Leaderboard: your ranking")
    st.slider("How many counties to show", 10, 100, 25, step=5, key="n_show")
    cols = ["label", "fit_score"] + [c for c in VALUE_COLS if c in ranked.columns]
    show = ranked.head(ss.n_show)[cols].rename(columns={"label": "County", "fit_score": "Fit score (0-100)",
                                                         **VALUE_COLS}).reset_index()
    cfg = {"Fit score (0-100)": st.column_config.ProgressColumn("Fit score (0-100)", min_value=0, max_value=100,
                                                                format="%.1f")}
    cfg.update({VALUE_COLS[c]: st.column_config.NumberColumn(VALUE_COLS[c], format=FORMATS[c])
                for c in VALUE_COLS if c in ranked.columns})
    if compare:
        st.dataframe(show, column_config=cfg, width="stretch", hide_index=True, on_select="rerun",
                     selection_mode="multi-row", key="rank_tbl")
    else:
        st.dataframe(show, column_config=cfg, width="stretch", hide_index=True)
    st.caption("Fit score = weighted average of the factor scores (0-100, 100 = best county on that factor). "
               "Equal scores are ordered by FIPS code.")

    # ---- comparison
    if pair:
        st.header("🔭 Dual scan: side by side")
        rows = [{"Measure (unit)": head, a: fmt(c, ra[c]), b: fmt(c, rb[c])}
                for c, head in VALUE_COLS.items() if c in ranked.columns]
        rows += [{"Measure (unit)": f"{f.label} score (0-100)", a: f"{ra[f'score_{f.key}']:.1f}",
                  b: f"{rb[f'score_{f.key}']:.1f}"} for f in active]
        rows.append({"Measure (unit)": "Fit score (0-100)", a: f"{ra.fit_score:.1f}", b: f"{rb.fit_score:.1f}"})
        rows.append({"Measure (unit)": f"Rank (of {len(ranked):,})", a: f"{pair[0]:,}", b: f"{pair[1]:,}"})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=36 * (len(rows) + 1))
        for lab, r in ((a, ra), (b, rb)):
            if r.rent_source.startswith("Estimate"):
                st.caption(f"⚠ {lab}: rent is an estimate ({r.rent_source.split(': ', 1)[1]}).")
            if r.crime_source.startswith("Estimate"):
                st.caption(f"⚠ {lab}: crime rates are an estimate ({r.crime_source.split(': ', 1)[1]}).")
            if r.employment_source.startswith("Partly"):
                st.caption(f"⚠ {lab}: some job-market values are estimates (average of surrounding counties).")
        sc = pd.DataFrame([{"Factor": f.label, "County": lab, "Score (0-100)": r[f"score_{f.key}"]}
                           for f in active for lab, r in ((a, ra), (b, rb))])
        st.altair_chart(alt.Chart(sc).mark_bar().encode(
            x=alt.X("Score (0-100):Q", scale=alt.Scale(domain=[0, 100]), title="Factor score (0-100, 100 = best)"),
            y=alt.Y("Factor:N", title=None, axis=alt.Axis(labelLimit=200)),
            yOffset=alt.YOffset("County:N", sort=[a, b]),
            color=alt.Color("County:N", scale=alt.Scale(domain=[a, b], range=[COLOR_A, COLOR_B]),
                            legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["Factor", "County", alt.Tooltip("Score (0-100):Q", format=".1f")],
        ).properties(title="Factor scores for the two counties", height=55 * len(active)), width="stretch")
        st.caption("Only the factors that count in your fit score are shown. Bars start at 0.")

    # ---- charts
    st.header("📡 Telemetry: charts")
    c1, c2 = st.columns(2)
    t15 = ranked.head(15).reset_index()
    c1.altair_chart(alt.Chart(t15).mark_bar(color=theme.NEON_CYAN).encode(
        x=alt.X("fit_score:Q", scale=alt.Scale(domain=[0, 100]), title="Fit score (0-100)"),
        y=alt.Y("label:N", sort=alt.SortField("Rank"), title=None, axis=alt.Axis(labelLimit=320)),
        tooltip=["Rank", alt.Tooltip("label:N", title="County"),
                 alt.Tooltip("fit_score:Q", title="Fit score", format=".1f")]).properties(
        title="The 15 best-fitting counties", height=480), width="stretch")
    c1.caption("Bars start at 0.")
    c2.altair_chart(alt.Chart(ranked.reset_index()).mark_bar(color=theme.NEON_PINK).encode(
        x=alt.X("fit_score:Q", bin=alt.Bin(step=5), title="Fit score (0-100, bins of 5)"),
        y=alt.Y("count():Q", title="Number of counties", scale=alt.Scale(domainMin=0))).properties(
        title="How fit scores spread across all counties", height=480), width="stretch")
    c2.caption(f"All {len(ranked):,} scored counties. The count axis starts at 0.")

    # ---- how this works
    st.divider()
    with st.expander("📖 How this works: flight manual (your weights, the data, and the math)", expanded=False):
        how_it_works(eff, w)


def how_it_works(eff, w):
    st.subheader("Your weights")
    wt = weights_table(eff, w)
    st.dataframe(wt, hide_index=True, width="stretch")
    st.caption("Weight = a factor's points ÷ the total points of all factors. Weights add to 100%.")
    st.altair_chart(alt.Chart(wt[wt["Weight (%)"] > 0]).mark_bar(color=theme.NEON_YELLOW).encode(
        x=alt.X("Weight (%):Q", scale=alt.Scale(domainMin=0), title="Weight (% of fit score)"),
        y=alt.Y("Factor:N", sort="-x", title=None),
        tooltip=["Factor", "Your answer", "Weight (%)"]).properties(
        title="How much each factor counts (your weights)"), width="stretch")
    st.caption("Bars start at 0. Factors with 0% are left off.")
    st.markdown(f"""
### What the site does
It scores {meta['counties']:,} U.S. counties on up to nine factors, weights them by your quiz answers, and ranks
the counties by fit score. Puerto Rico's {meta['puerto_rico_left_out']} municipios are left out because most sources
do not cover them. Connecticut is shown as its 8 historical counties.

### The factors
| Factor | Measure (unit) | Better when | Source | Date of data |
|---|---|---|---|---|
| Rent | Typical monthly rent, all homes ($/month) | Lower | Zillow Observed Rent Index (ZORI), county | October 2026 (pulled Dec 3, 2026) |
| Low crime | Violent and property crimes per 100,000 residents | Lower | FBI Uniform Crime Reporting, Return A master file (Crime Data Explorer) | 2025 (released Aug 2026) |
| Cost of living | C2ER-style index, U.S. average = 100 | Lower (under 100 = cheaper than average) | EPI Family Budget Calculator 2026 (1 adult, 2025 dollars); BEA Regional Price Parities 2024 (Feb 2026); weights from the C2ER COLI Manual 2026 | 2024-2025 |
| Unemployment | Unemployment rate (% of labor force) | Lower | USDA ERS county data (BLS Local Area Unemployment Statistics) | 2023 (ERS release Jan 31, 2025) |
| Average pay | Average annual pay, all jobs ($/year) | Higher | BLS Quarterly Census of Employment and Wages | 2025 annual average |
| Labor-force growth | Change in civilian labor force (%) | Higher | USDA ERS (BLS LAUS) | 2018 to 2023 |
| Job change | Change in total jobs (%) | Your choice: lower (steady) or higher (job-hopping) | BLS QCEW | 2024 to 2025 |
| Setting | USDA Rural-Urban Continuum Code (1 = metro of 1 million+, 9 = most rural) | Closer to the setting you pick | USDA ERS | 2023 codes |
| Distance from home | Straight-line miles from your home to the county's center point | Inside the band you pick | U.S. Census Bureau 2025 Gazetteer (places, ZIP areas, counties) | 2025 |

County outlines on the maps: U.S. Census Bureau cartographic boundary files, 1:20,000,000 (2024; Connecticut 2021).

### From answers to weights
Each importance answer is worth points: Not important 0, A little 1, Somewhat 2, Very 3, Essential 4.
A factor's **weight = its points ÷ the sum of all points**, so the weights add to 100%. If you pick "No preference"
for career style, setting or distance (or do not confirm your home), that factor's weight is 0.

### From data to the fit score
1. **Factor scores (0-100).** For rent, cost of living, unemployment, pay and labor-force growth, each county's
   score is its percentile rank among all {meta['counties']:,} counties, turned so that the best county scores
   100 and the worst 0: score = (rank − 1) ÷ (n − 1) × 100, ties sharing their average rank.
   *Low crime* is the average of the violent-crime and property-crime percentile scores.
   *Job change* is a percentile score in the direction you chose.
2. **Setting** scores 100 for the code you picked and loses 12.5 points per step away: 100 × (1 − |code − target| ÷ 8).
3. **Distance** turns your band into miles at {MPH} mph (Close = under {2 * MPH} miles, Medium = {2 * MPH}-{4 * MPH}
   miles, Far = {4 * MPH} miles or more). Counties inside the band score 100. Counties outside it are ranked by how many
   miles outside the band they are: the farthest scores 0 and the nearest just under 100,
   score = (rank − 1) ÷ (number of counties outside) × 100.
4. **Fit score = Σ (weight × factor score)**, a number from 0 to 100. Counties are ranked from the highest fit score.

### How missing values are estimated
When a county has no measured value, it gets the **average of its surrounding counties**: first the counties that
touch it; only if fewer than 8 of those have a measured value does the search widen to the next ring out (their
neighbors), and so on. When more than 10 are found, the 10 closest are used. Estimates are never built from other
estimates. Island counties with too few neighbors (Hawaii, Nantucket) add the nearest counties by distance, and
Alaska and Hawaii only borrow from their own state, so a few Alaska and Hawaii estimates rest on 4 to 7 counties.

### Caveats
- **Rent estimates.** Zillow covers {meta['rent_zillow']:,} counties. The other {meta['rent_estimated']:,} use the
  surrounding-county average. Tested by estimating each of the {meta['rent_loo_counties']:,} Zillow counties from its
  surroundings, the estimate misses by {meta['rent_loo_median_abs_err_pct']}% on a typical county
  ({meta['rent_loo_within_15pct']:.0f}% of counties land within 15%).
- **Crime estimates and coverage.** {meta['crime_measured']:,} counties have FBI-measured rates from agencies that
  reported all 12 months. The other {meta['crime_estimated']:,} use the surrounding-county average. Crime varies a lot
  from county to county: tested on measured counties, the estimate misses by about
  {meta['crime_violent_loo_median_abs_err_pct']:.0f}% on a typical county, so treat estimated crime rates as rough.
  {meta['crime_low_coverage']:,} counties have under half their residents covered by full-year reporting.
  Statewide agencies (state police, universities) cannot be placed in one county and are left out.
- **Cost of living.** {meta['col_state_rpp']:,} counties outside BEA metro areas use their state's price parities for
  utilities and miscellaneous items. Housing is rent-based (HUD fair-market rents via EPI); taxes and child care are
  left out, as in C2ER's index.
- **Job market.** Unemployment and labor-force data end in 2023. {meta['employment_estimated']} counties (Kalawao, HI;
  Chugach and Copper River, AK) use the surrounding-county average for missing values; Kalawao's setting code was set to 9.
- **Connecticut.** Sources that report Connecticut's 9 planning regions were converted to its 8 historical counties by
  town population.
- **Distance** is straight-line, so real driving time is longer than miles ÷ {MPH}.
- **Percentile scores** show order, not size: a county ranked just above another can differ by very little.
""")


if ss.view == "quiz":
    quiz()
else:
    results()
