"""Light "glass" visual system for the dashboard: global CSS plus a few HTML building blocks.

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
  --vs-bg: #F5F8FC;
  --vs-ink: #0F172A;
  --vs-muted: #5B6B82;
  --vs-sky: #0EA5E9;
  --vs-blue: #0369A1;
  --vs-teal: #14B8A6;
  --vs-glass: rgba(255,255,255,0.72);
  --vs-glass-2: rgba(255,255,255,0.50);
  --vs-line: rgba(15,23,42,0.08);
}

/* ---------- canvas ---------- */
.stApp {
  background:
    radial-gradient(1100px 620px at 6% -14%, rgba(14,165,233,0.16), transparent 62%),
    radial-gradient(900px 560px at 108% 2%, rgba(20,184,166,0.13), transparent 60%),
    radial-gradient(900px 700px at 50% 120%, rgba(56,189,248,0.10), transparent 60%),
    var(--vs-bg);
  background-attachment: fixed;
  color: var(--vs-ink);
  font-family: 'Inter', system-ui, -apple-system, sans-serif;
}
.stApp::before {               /* faint grid */
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background-image:
    linear-gradient(rgba(15,23,42,0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(15,23,42,0.035) 1px, transparent 1px);
  background-size: 56px 56px;
  mask-image: radial-gradient(ellipse 80% 60% at 50% 0%, black 30%, transparent 75%);
}
h1, h2, h3, h4 { font-family: 'Space Grotesk', 'Inter', sans-serif !important; letter-spacing: -0.02em; color: var(--vs-ink); }
header[data-testid="stHeader"] {
  background: rgba(255,255,255,0.65) !important; backdrop-filter: blur(16px) saturate(160%);
  border-bottom: 1px solid rgba(15,23,42,0.06);
}
.block-container { padding-top: 4.2rem !important; max-width: 1280px; }

/* ---------- glass panels (st.container(key="glass-...")) ---------- */
div[class*="st-key-glass"] {
  position: relative;
  background: linear-gradient(135deg, var(--vs-glass), var(--vs-glass-2));
  border: 1px solid rgba(255,255,255,0.9);
  outline: 1px solid var(--vs-line);
  border-radius: 22px;
  padding: 1.5rem 1.7rem 1.6rem;
  backdrop-filter: blur(20px) saturate(160%);
  -webkit-backdrop-filter: blur(20px) saturate(160%);
  box-shadow: 0 18px 50px -24px rgba(15,23,42,0.22), inset 0 1px 0 rgba(255,255,255,1);
  margin-bottom: 1.1rem;
}

/* ---------- widgets ---------- */
[data-testid="stBaseButton-primary"] {
  background: linear-gradient(100deg, var(--vs-sky), var(--vs-teal)) !important;
  border: 0 !important; color: white !important; font-weight: 600 !important;
  box-shadow: 0 10px 24px -12px rgba(14,165,233,0.9);
  transition: transform .15s ease, box-shadow .15s ease;
}
[data-testid="stBaseButton-primary"]:hover { transform: translateY(-1px); box-shadow: 0 14px 30px -12px rgba(20,184,166,0.9); }
[data-testid="stBaseButton-secondary"] {
  background: rgba(255,255,255,0.8) !important; border: 1px solid rgba(15,23,42,0.12) !important;
}
[data-testid="stImage"] img {
  border-radius: 14px; border: 1px solid rgba(15,23,42,0.08);
  box-shadow: 0 16px 40px -22px rgba(15,23,42,0.35);
}
[data-testid="stDataFrame"], [data-testid="stExpander"] details {
  border-radius: 14px !important; overflow: hidden;
}
[data-testid="stAlert"] { border-radius: 14px; }
[data-testid="stMetric"] {
  background: rgba(255,255,255,0.75); border: 1px solid var(--vs-line); border-radius: 16px; padding: .8rem 1rem;
}

/* ---------- typography helpers ---------- */
.vs-eyebrow { display:inline-flex; align-items:center; gap:.5rem; font-size:.78rem; font-weight:600;
  letter-spacing:.12em; text-transform:uppercase; color:#0369A1; padding:.38rem .8rem; border-radius:999px;
  background: rgba(14,165,233,0.10); border:1px solid rgba(14,165,233,0.28); }
.vs-dot { width:7px; height:7px; border-radius:50%; background:var(--vs-teal); box-shadow:0 0 10px var(--vs-teal);
  animation: vs-pulse 2s ease-in-out infinite; }
@keyframes vs-pulse { 50% { opacity:.35; } }
.vs-grad { background: linear-gradient(100deg, #0F172A 0%, #075985 45%, #0E7490 75%, #0D9488 100%);
  -webkit-background-clip:text; background-clip:text; color:transparent; }
.vs-page-head { margin: .2rem 0 1.4rem; position: relative; z-index: 1; }
.vs-page-head h1 { font-size: 2.5rem; line-height:1.1; margin:.7rem 0 .5rem; padding:0; }
.vs-page-head p { color: var(--vs-muted); font-size: 1.05rem; max-width: 820px; margin:0; }
.vs-step { display:flex; align-items:center; gap:.85rem; margin-bottom:.35rem; }
.vs-step .n { width:38px; height:38px; flex:none; border-radius:12px; display:grid; place-items:center;
  font-family:'Space Grotesk'; font-weight:700; color:white;
  background: linear-gradient(135deg, var(--vs-sky), var(--vs-teal));
  box-shadow: 0 8px 20px -10px rgba(14,165,233,0.9); }
.vs-step h3 { margin:0 !important; padding:0 !important; font-size:1.35rem; }
.vs-step-sub { color: var(--vs-muted); margin: 0 0 1rem 3.2rem; font-size:.95rem; }
.vs-kv { color: var(--vs-muted); font-size:.8rem; letter-spacing:.08em; text-transform:uppercase; margin-bottom:.15rem; }
.vs-answer { font-family:'Space Grotesk'; font-size:1.9rem; font-weight:700; }
.vs-q { font-size:1.12rem; line-height:1.5; padding:.9rem 1.1rem; border-radius:14px; color: var(--vs-ink);
  background: rgba(14,165,233,0.07); border:1px solid rgba(14,165,233,0.22); margin:.3rem 0 1rem; }
.vs-foot { color:#7A8AA0; font-size:.82rem; text-align:center; padding: 2.5rem 0 1rem; }
.vs-foot a { color:#0369A1; }
.vs-tol { font-size:1rem; color:#7A8AA0; -webkit-text-fill-color:#7A8AA0; }

/* ---------- Ask the models: chat windows ---------- */
div[class*="st-key-glass-chat"] { min-height: 360px; padding: 1.1rem 1.2rem 1.2rem !important; }
.vs-chat-head { display:flex; align-items:center; gap:.75rem; padding-bottom:.85rem; margin-bottom:.4rem;
  border-bottom:1px solid rgba(15,23,42,0.07); }
.vs-chat-head b { display:block; font-family:'Space Grotesk'; font-size:1.08rem; color:var(--vs-ink); }
.vs-chat-head small { color: var(--vs-muted); font-size:.8rem; }
.vs-chat-av { width:36px; height:36px; border-radius:11px; display:grid; place-items:center; color:white;
  font-family:'Space Grotesk'; font-weight:700; flex:none; }
.vs-chat-av.gemini { background: linear-gradient(135deg, #0EA5E9, #2563EB); }
.vs-chat-av.groq { background: linear-gradient(135deg, #F59E0B, #F97316); }
.vs-chat-live { margin-left:auto; font-size:.75rem; font-weight:600; color:#047857; background:rgba(16,185,129,.10);
  border:1px solid rgba(16,185,129,.3); padding:.2rem .55rem; border-radius:999px; }
.vs-chat-off { margin-left:auto; font-size:.75rem; color:#B45309; }
.vs-chat-answer { font-family:'Space Grotesk'; font-size:1.55rem; font-weight:700; color:var(--vs-ink);
  line-height:1.25; margin-bottom:.35rem; word-break: break-word; }
.vs-chat-expl { color:#334155; font-size:.95rem; margin-bottom:.45rem; }
.vs-verdict { display:inline-block; font-size:.8rem; font-weight:600; padding:.25rem .6rem; border-radius:999px; }
.vs-verdict.ok { color:#047857; background:rgba(16,185,129,.12); border:1px solid rgba(16,185,129,.32); }
.vs-verdict.bad { color:#BE123C; background:rgba(244,63,94,.10); border:1px solid rgba(244,63,94,.3); }
.vs-verdict.warn { color:#B45309; background:rgba(245,158,11,.12); border:1px solid rgba(245,158,11,.32); }
.vs-verdict.neutral { color:#475569; background:rgba(15,23,42,.05); border:1px solid rgba(15,23,42,.1); }
.vs-chat-bench { font-size:.75rem; color:#B45309; }
.vs-chat-meta { display:inline-block; margin-left:.6rem; color:var(--vs-muted); font-size:.8rem; }
.vs-chat-err { color:#BE123C; background:rgba(244,63,94,.08); border:1px solid rgba(244,63,94,.25);
  padding:.6rem .8rem; border-radius:12px; font-size:.9rem; }
.vs-typing { display:inline-flex; gap:5px; padding:.55rem .2rem; }
.vs-typing i { width:8px; height:8px; border-radius:50%; background:#0EA5E9; opacity:.35;
  animation: vs-blink 1.2s infinite ease-in-out; }
.vs-typing i:nth-child(2) { animation-delay:.18s; } .vs-typing i:nth-child(3) { animation-delay:.36s; }
@keyframes vs-blink { 40% { opacity:1; transform: translateY(-3px); } }
[data-testid="stChatMessage"] { background: transparent; }

/* ---------- chaos engineering ---------- */
.vs-chaos { position:relative; z-index:1; }
.vs-chaos h2 { font-size:2rem; margin:.6rem 0 .4rem; padding:0; }
.vs-eyebrow.chaos { color:#B45309 !important; background:rgba(245,158,11,.12) !important;
  border-color:rgba(245,158,11,.35) !important; }
.vs-chaos-lead { color:#475569; max-width:860px; margin:.2rem 0 1.1rem; font-size:1.02rem; }
.vs-chaos.compact .vs-chaos-lead { margin-top:0; }
.vs-chaos-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:1rem; }
@media (max-width: 900px) { .vs-chaos-grid { grid-template-columns:1fr; } }
.vs-chaos-card { position:relative; padding:1.15rem 1.2rem 1rem; border-radius:18px; background:rgba(255,255,255,.78);
  border:1px solid rgba(245,158,11,.28); box-shadow:0 10px 30px rgba(15,23,42,.06); overflow:hidden; }
.vs-chaos-card::before { content:""; position:absolute; inset:0 0 auto 0; height:4px;
  background:repeating-linear-gradient(135deg,#F59E0B 0 10px,#0F172A 10px 20px); opacity:.75; }
.vs-chaos-n { display:inline-grid; place-items:center; width:1.9rem; height:1.9rem; border-radius:10px; font-weight:700;
  color:#fff; background:linear-gradient(135deg,#F59E0B,#F43F5E); }
.vs-chaos-where { display:inline-block; margin-left:.55rem; font-size:.75rem; font-weight:600; color:#B45309;
  text-transform:uppercase; letter-spacing:.06em; }
.vs-chaos-card h4 { margin:.65rem 0 .35rem; font-size:1.12rem; padding:0; }
.vs-chaos-card p { color:#475569; font-size:.92rem; margin:0 0 .8rem; line-height:1.5; }
.vs-chaos-stat { font-size:.85rem; font-weight:600; color:#0F172A; padding:.45rem .65rem; border-radius:10px;
  background:rgba(16,185,129,.10); border:1px solid rgba(16,185,129,.28); }
.vs-chaos-loop { display:flex; flex-wrap:wrap; align-items:center; gap:.5rem; margin-top:1rem; font-size:.9rem; }
.vs-chaos-loop span { padding:.35rem .75rem; border-radius:999px; background:rgba(14,165,233,.08);
  border:1px solid rgba(14,165,233,.25); color:#0369A1; font-weight:600; }
.vs-chaos-loop span.fault { background:rgba(245,158,11,.12); border-color:rgba(245,158,11,.35); color:#B45309; }
.vs-chaos-loop span.ok { background:rgba(16,185,129,.10); border-color:rgba(16,185,129,.3); color:#047857; }
.vs-chaos-loop i { color:#94A3B8; font-style:normal; }
div[class*="st-key-glass-chaos"] { border-color: rgba(245,158,11,.35) !important; }

.vs-exp { display:grid; gap:.45rem; margin:.3rem 0 1rem; }
.vs-exp-row { display:grid; grid-template-columns:150px 1fr; gap:.8rem; align-items:baseline; padding:.55rem .8rem;
  border-radius:12px; background:rgba(14,165,233,.05); border:1px solid rgba(14,165,233,.15); font-size:.95rem; }
.vs-exp-row > b { font-size:.78rem; text-transform:uppercase; letter-spacing:.06em; color:#0369A1; }
.vs-exp-row.fault { background:rgba(245,158,11,.08); border-color:rgba(245,158,11,.3); }
.vs-exp-row.fault > b { color:#B45309; }
.vs-exp-row.why { background:rgba(15,23,42,.03); border-color:rgba(15,23,42,.08); color:#475569; }
.vs-exp-row.why > b { color:#475569; }
.vs-chaos-verdict { display:flex; gap:.9rem; align-items:flex-start; padding:.9rem 1.1rem; border-radius:14px; margin:.6rem 0; }
.vs-chaos-verdict .ic { flex:none; display:grid; place-items:center; width:2.1rem; height:2.1rem; border-radius:50%;
  font-weight:800; color:#fff; font-size:1.1rem; }
.vs-chaos-verdict b { font-size:1.05rem; }
.vs-chaos-verdict p { margin:.25rem 0 0; color:#475569; font-size:.92rem; }
.vs-chaos-verdict.ok { background:rgba(16,185,129,.09); border:1px solid rgba(16,185,129,.32); }
.vs-chaos-verdict.ok .ic { background:#10B981; }
.vs-chaos-verdict.bad { background:rgba(244,63,94,.08); border:1px solid rgba(244,63,94,.3); }
.vs-chaos-verdict.bad .ic { background:#F43F5E; }
.vs-chaos-verdict.warn { background:rgba(245,158,11,.09); border:1px solid rgba(245,158,11,.32); }
.vs-chaos-verdict.warn .ic { background:#F59E0B; }
.vs-tag-chaos { display:inline-block; margin-left:.5rem; padding:.15rem .55rem; border-radius:999px; font-size:.72rem;
  font-weight:700; letter-spacing:.06em; text-transform:uppercase; color:#B45309; background:rgba(245,158,11,.14);
  border:1px solid rgba(245,158,11,.35); vertical-align:middle; }
</style>
"""


def inject() -> None:
    st.html(CSS)


def page_head(eyebrow: str, title: str, subtitle: str = "") -> None:
    st.html(f"""<div class="vs-page-head"><span class="vs-eyebrow"><span class="vs-dot"></span>{html.escape(eyebrow)}</span>
<h1><span class="vs-grad">{html.escape(title)}</span></h1><p>{subtitle}</p></div>""")


def step(n: int | str, title: str, sub: str = "", tag: str | None = None) -> None:
    t = f'<span class="vs-tag-chaos">{html.escape(tag)}</span>' if tag else ""
    st.html(f"""<div class="vs-step"><div class="n">{n}</div><h3>{html.escape(title)}{t}</h3></div>
{f'<div class="vs-step-sub">{sub}</div>' if sub else ''}""")


def footer() -> None:
    st.html("""<div class="vs-foot">VisionStress · Innodata AI Hackathon, Track 2 ·
<a href="https://github.com/Sohamtakale/Innodata_hack" target="_blank">source code</a> ·
base repository pallets/click · Harbor v0.25 task packages</div>""")
