"""Dark "glass" visual system for the dashboard: global CSS plus a few HTML building blocks.

Selectors target `st-key-*` classes of keyed containers where possible. The few internal `data-testid` selectors are
safe because Streamlit is exact-pinned in requirements.lock.
"""

from __future__ import annotations

import html

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600&display=swap');

:root {
  --vs-bg: #050816;
  --vs-ink: #E7EAF6;
  --vs-muted: #9AA3C7;
  --vs-indigo: #6366F1;
  --vs-violet: #A855F7;
  --vs-cyan: #22D3EE;
  --vs-glass: rgba(255,255,255,0.055);
  --vs-glass-2: rgba(255,255,255,0.025);
  --vs-line: rgba(255,255,255,0.11);
}

/* ---------- canvas ---------- */
.stApp {
  background:
    radial-gradient(1100px 620px at 8% -12%, rgba(99,102,241,0.33), transparent 62%),
    radial-gradient(900px 560px at 108% 4%, rgba(168,85,247,0.22), transparent 60%),
    radial-gradient(900px 700px at 50% 118%, rgba(34,211,238,0.14), transparent 60%),
    var(--vs-bg);
  background-attachment: fixed;
  color: var(--vs-ink);
  font-family: 'Inter', system-ui, -apple-system, sans-serif;
}
.stApp::before {               /* faint perspective grid */
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
  background-size: 56px 56px;
  mask-image: radial-gradient(ellipse 80% 60% at 50% 0%, black 30%, transparent 75%);
}
h1, h2, h3, h4 { font-family: 'Space Grotesk', 'Inter', sans-serif !important; letter-spacing: -0.02em; }
header[data-testid="stHeader"] {
  background: rgba(5,8,22,0.55) !important; backdrop-filter: blur(16px) saturate(160%);
  border-bottom: 1px solid rgba(255,255,255,0.06);
}
.block-container { padding-top: 4.2rem !important; max-width: 1280px; }

/* ---------- glass panels (st.container(key="glass-...")) ---------- */
div[class*="st-key-glass"] {
  position: relative;
  background: linear-gradient(135deg, var(--vs-glass), var(--vs-glass-2));
  border: 1px solid var(--vs-line);
  border-radius: 22px;
  padding: 1.5rem 1.7rem 1.6rem;
  backdrop-filter: blur(20px) saturate(150%);
  -webkit-backdrop-filter: blur(20px) saturate(150%);
  box-shadow: 0 20px 60px -20px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.09);
  margin-bottom: 1.1rem;
}

/* ---------- widgets ---------- */
[data-testid="stBaseButton-primary"] {
  background: linear-gradient(100deg, var(--vs-indigo), var(--vs-violet) 55%, var(--vs-cyan)) !important;
  border: 0 !important; color: white !important; font-weight: 600 !important;
  box-shadow: 0 10px 30px -10px rgba(99,102,241,0.8);
  transition: transform .15s ease, box-shadow .15s ease;
}
[data-testid="stBaseButton-primary"]:hover { transform: translateY(-1px); box-shadow: 0 14px 36px -10px rgba(34,211,238,0.7); }
[data-testid="stBaseButton-secondary"] {
  background: rgba(255,255,255,0.06) !important; border: 1px solid var(--vs-line) !important;
  backdrop-filter: blur(10px);
}
[data-testid="stImage"] img {
  border-radius: 14px; border: 1px solid rgba(255,255,255,0.14);
  box-shadow: 0 18px 50px -18px rgba(0,0,0,0.7);
}
[data-testid="stDataFrame"], [data-testid="stExpander"] details {
  border-radius: 14px !important; overflow: hidden;
}
[data-testid="stAlert"] { border-radius: 14px; backdrop-filter: blur(10px); }
[data-testid="stMetric"] {
  background: rgba(255,255,255,0.04); border: 1px solid var(--vs-line); border-radius: 16px; padding: .8rem 1rem;
}

/* ---------- typography helpers ---------- */
.vs-eyebrow { display:inline-flex; align-items:center; gap:.5rem; font-size:.78rem; font-weight:600;
  letter-spacing:.12em; text-transform:uppercase; color:#C7CCF5; padding:.38rem .8rem; border-radius:999px;
  background: rgba(99,102,241,0.14); border:1px solid rgba(129,140,248,0.35); }
.vs-dot { width:7px; height:7px; border-radius:50%; background:var(--vs-cyan); box-shadow:0 0 12px var(--vs-cyan);
  animation: vs-pulse 2s ease-in-out infinite; }
@keyframes vs-pulse { 50% { opacity:.35; } }
.vs-grad { background: linear-gradient(100deg, #FFFFFF 0%, #C7D2FE 35%, #A5B4FC 55%, #67E8F9 100%);
  -webkit-background-clip:text; background-clip:text; color:transparent; }
.vs-page-head { margin: .2rem 0 1.4rem; position: relative; z-index: 1; }
.vs-page-head h1 { font-size: 2.5rem; line-height:1.1; margin:.7rem 0 .5rem; padding:0; }
.vs-page-head p { color: var(--vs-muted); font-size: 1.05rem; max-width: 820px; margin:0; }
.vs-step { display:flex; align-items:center; gap:.85rem; margin-bottom:.35rem; }
.vs-step .n { width:38px; height:38px; flex:none; border-radius:12px; display:grid; place-items:center;
  font-family:'Space Grotesk'; font-weight:700; color:white;
  background: linear-gradient(135deg, var(--vs-indigo), var(--vs-cyan));
  box-shadow: 0 8px 24px -8px rgba(34,211,238,0.8); }
.vs-step h3 { margin:0 !important; padding:0 !important; font-size:1.35rem; }
.vs-step-sub { color: var(--vs-muted); margin: 0 0 1rem 3.2rem; font-size:.95rem; }
.vs-kv { color: var(--vs-muted); font-size:.8rem; letter-spacing:.08em; text-transform:uppercase; margin-bottom:.15rem; }
.vs-answer { font-family:'Space Grotesk'; font-size:1.9rem; font-weight:700; }
.vs-q { font-size:1.12rem; line-height:1.5; padding:.9rem 1.1rem; border-radius:14px;
  background: rgba(99,102,241,0.10); border:1px solid rgba(129,140,248,0.28); margin:.3rem 0 1rem; }
.vs-foot { color:#6B7399; font-size:.82rem; text-align:center; padding: 2.5rem 0 1rem; }
.vs-foot a { color:#A5B4FC; }
</style>
"""


def inject() -> None:
    st.html(CSS)


def page_head(eyebrow: str, title: str, subtitle: str = "") -> None:
    st.html(f"""<div class="vs-page-head"><span class="vs-eyebrow"><span class="vs-dot"></span>{html.escape(eyebrow)}</span>
<h1><span class="vs-grad">{html.escape(title)}</span></h1><p>{subtitle}</p></div>""")


def step(n: int | str, title: str, sub: str = "") -> None:
    st.html(f"""<div class="vs-step"><div class="n">{n}</div><h3>{html.escape(title)}</h3></div>
{f'<div class="vs-step-sub">{sub}</div>' if sub else ''}""")


def footer() -> None:
    st.html("""<div class="vs-foot">VisionStress · Innodata AI Hackathon, Track 2 ·
<a href="https://github.com/Sohamtakale/Innodata_hack" target="_blank">source code</a> ·
base repository pallets/click · Harbor v0.25 task packages</div>""")
