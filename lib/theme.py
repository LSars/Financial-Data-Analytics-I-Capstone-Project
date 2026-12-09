"""Space / rocket-journey look with a 1990s feel: neon on deep space, a CSS starfield, CRT scanlines,
pixel-font headings and chunky offset-shadow buttons. Built only from CSS, emoji and two Google Fonts
(Press Start 2P and Space Mono, both under the SIL Open Font License): no images and no logos.
"""
import streamlit as st

NEON_PINK, NEON_CYAN, NEON_YELLOW = "#ff4fd8", "#00e5ff", "#ffd23f"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Press+Start+2P&family=Space+Mono:wght@400;700&display=swap');

/* ---------- deep space + drifting starfield ---------- */
.stApp {
  background: radial-gradient(ellipse at 50% 115%, #3a1c7a 0%, #120c38 40%, #05040f 100%) fixed;
}
.stApp::before {
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0; opacity: .85;
  background-image:
    radial-gradient(1px 1px at 25px 35px, #ffffff, transparent),
    radial-gradient(1px 1px at 90px 140px, #cfe8ff, transparent),
    radial-gradient(1.6px 1.6px at 160px 60px, #ffffff, transparent),
    radial-gradient(1px 1px at 230px 210px, #fff4c2, transparent),
    radial-gradient(2px 2px at 300px 110px, #9ff6ff, transparent),
    radial-gradient(1px 1px at 350px 260px, #ffffff, transparent),
    radial-gradient(1.4px 1.4px at 60px 250px, #ffd6f6, transparent),
    radial-gradient(1px 1px at 270px 20px, #ffffff, transparent);
  background-size: 400px 300px;
  animation: starDrift 90s linear infinite;
}
.stApp::after {   /* faint CRT scanlines */
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 1000;
  background: repeating-linear-gradient(0deg, rgba(255,255,255,.025) 0 1px, transparent 1px 3px);
}
@keyframes starDrift { from { background-position: 0 0; } to { background-position: 0 1200px; } }
[data-testid="stAppViewContainer"], [data-testid="stHeader"] { background: transparent !important; }
[data-testid="stMain"] { position: relative; z-index: 1; }

/* ---------- type ---------- */
.stApp p, .stApp li, .stApp label, .stApp input, .stApp td, .stApp th, .stApp small,
[data-testid="stCaptionContainer"] { font-family: 'Space Mono', monospace !important; }
.stApp h1, .stApp h2, .stApp h3 { font-family: 'Press Start 2P', monospace !important; letter-spacing: .5px; }
.stApp h1 {
  font-size: clamp(1.2rem, 3.2vw, 2.1rem) !important; line-height: 1.5 !important;
  background: linear-gradient(90deg, #00e5ff, #ff4fd8 55%, #ffd23f);
  -webkit-background-clip: text; background-clip: text; color: transparent !important;
  filter: drop-shadow(0 0 8px rgba(255,79,216,.45));
}
.stApp h2 { font-size: clamp(.9rem, 2vw, 1.2rem) !important; color: #00e5ff !important;
  text-shadow: 0 0 10px rgba(0,229,255,.55); line-height: 1.6 !important; }
.stApp h3 { font-size: clamp(.8rem, 1.7vw, 1.02rem) !important; color: #ffffff !important;
  line-height: 1.7 !important; text-shadow: 0 0 8px rgba(255,79,216,.5); }

/* ---------- chunky 90s buttons ---------- */
.stButton > button {
  font-family: 'Press Start 2P', monospace !important; font-size: .72rem !important;
  border: 2px solid #00e5ff !important; border-radius: 4px !important;
  box-shadow: 4px 4px 0 #ff4fd8 !important; transition: transform .08s, box-shadow .08s;
}
.stButton > button p { font-family: 'Press Start 2P', monospace !important; font-size: .72rem !important; }
.stButton > button:hover { transform: translate(-1px, -1px); box-shadow: 6px 6px 0 #ff4fd8 !important; }
.stButton > button:active { transform: translate(3px, 3px); box-shadow: 1px 1px 0 #ff4fd8 !important; }

/* ---------- panels glow like cockpit screens ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
  border: 2px solid rgba(0,229,255,.65) !important; border-radius: 8px !important;
  box-shadow: 0 0 18px rgba(0,229,255,.25), inset 0 0 24px rgba(255,79,216,.08);
  background: rgba(14,10,44,.72);
}
[data-testid="stExpander"] details { border: 2px solid rgba(255,79,216,.6) !important;
  box-shadow: 0 0 14px rgba(255,79,216,.25); background: rgba(14,10,44,.72); }
[data-testid="stDataFrame"], [data-testid="stDeckGlJsonChart"], [data-testid="stVegaLiteChart"] {
  border-radius: 6px; box-shadow: 0 0 14px rgba(0,229,255,.18);
}

/* ---------- window title bar (generic retro desktop) ---------- */
.winbar { display: flex; justify-content: space-between; align-items: center;
  font-family: 'Press Start 2P', monospace; font-size: .62rem; color: #05040f;
  background: linear-gradient(90deg, #00e5ff, #ff4fd8); padding: 6px 10px; border-radius: 4px; margin-bottom: 10px; }
.winbar .btns span { display: inline-block; width: 14px; height: 12px; margin-left: 4px; background: #05040f;
  border: 1px solid #ffffff; }

/* ---------- rocket progress track ---------- */
.mission { margin: 6px 0 14px 0; }
.mission .lbl { font-family: 'Press Start 2P', monospace; font-size: .62rem; color: #ffd23f; margin-bottom: 8px; }
.mission .track { position: relative; height: 26px; border: 2px solid #00e5ff; border-radius: 14px;
  background: repeating-linear-gradient(90deg, rgba(255,255,255,.08) 0 2px, transparent 2px 22px); }
.mission .fuel { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 12px;
  background: linear-gradient(90deg, rgba(255,79,216,.15), rgba(255,79,216,.75)); transition: width .4s; }
.mission .rocket { position: absolute; top: -6px; font-size: 26px; transition: left .4s;
  filter: drop-shadow(0 0 6px #ff4fd8); transform: rotate(45deg); }
.mission .planet { position: absolute; right: -6px; top: -8px; font-size: 28px; }

/* ---------- 90s marquee ---------- */
.marquee { overflow: hidden; white-space: nowrap; border-top: 2px dashed #ff4fd8; border-bottom: 2px dashed #ff4fd8;
  padding: 6px 0; margin: 4px 0 12px 0; }
.marquee span { display: inline-block; padding-left: 100%; animation: marquee 22s linear infinite;
  font-family: 'Press Start 2P', monospace; font-size: .62rem; color: #ffd23f; }
@keyframes marquee { from { transform: translateX(0); } to { transform: translateX(-100%); } }

@media (prefers-reduced-motion: reduce) {
  .stApp::before, .marquee span { animation: none; }
}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def window_bar(title):
    st.markdown(f"<div class='winbar'><span>{title}</span>"
                "<span class='btns'><span></span><span></span><span></span></span></div>", unsafe_allow_html=True)


def rocket_progress(i, n):
    pct = 100 * i / n
    st.markdown(
        f"<div class='mission'><div class='lbl'>LAUNCH SEQUENCE · STAGE {i} OF {n}</div>"
        f"<div class='track'><div class='fuel' style='width:{pct:.1f}%'></div>"
        f"<span class='rocket' style='left:calc({pct:.1f}% - 22px)'>🚀</span>"
        f"<span class='planet'>🪐</span></div></div>", unsafe_allow_html=True)


def marquee(text):
    st.markdown(f"<div class='marquee'><span>{text}</span></div>", unsafe_allow_html=True)
