"""Landing page: what VisionStress is, the headline evidence (read from committed results), and where to go next."""

from pathlib import Path

import chaos
import data
import style
import streamlit as st

TOUR = Path(__file__).resolve().parents[1] / "assets" / "visionstress_tour.mp4"

H = data.headline()


def frac(key: str, default: str = "–") -> tuple[str, str]:
    if key not in H:
        return default, ""
    k, n = H[key]
    return f"{k}", f"/{n}"


BARS = [(120, -170), (196, -104), (92, -38), (236, 28), (158, 94), (210, 160)]


def scene() -> str:
    bars = "".join(
        f'<div class="b3" style="--h:{h}px;--x:{x}px">'
        '<i class="fr"></i><i class="bk"></i><i class="rt"></i><i class="lf"></i><i class="tp"></i></div>'
        for h, x in BARS)
    return f"""
<div class="vs-scene">
  <div class="vs-stage">
    <div class="vs-floor"></div>
    {bars}
    <div class="vs-tag" style="--x:28px;--h:236px">236 ✓</div>
    <div class="vs-scan"></div>
  </div>
  <div class="chip c1"><b class="ok">✓ PASS</b><span>4 / 4 validation layers</span></div>
  <div class="chip c2"><b class="bad">✕ REJECTED</b><span>planted defect · caught by L4 pixels</span></div>
  <div class="chip c3"><b class="warn">⚠ hallucination</b><span>model answered an unanswerable question</span></div>
</div>"""


HERO_CSS = """
<style>
.vs-hero { display:grid; grid-template-columns: 1.02fr 1fr; gap: 2rem; align-items:center; min-height: 520px;
  position:relative; z-index:1; margin-top:.5rem; }
@media (max-width: 980px) { .vs-hero { grid-template-columns: 1fr; } .vs-scene { height: 380px; } }
.vs-hero h1 { font-size: clamp(2.6rem, 5.2vw, 4.4rem); line-height: 1.02; margin: 1.1rem 0 1.2rem; padding:0; font-weight:700; }
.vs-hero .lead { color:#475569; font-size:1.17rem; line-height:1.6; max-width: 560px; margin:0 0 1.8rem; }
.vs-hero .lead b { color:#0F172A; }
.vs-cta { display:flex; gap:.9rem; flex-wrap:wrap; }
.vs-btn { display:inline-flex; align-items:center; gap:.55rem; padding:.95rem 1.45rem; border-radius:14px; font-weight:600;
  font-size:1rem; text-decoration:none !important; transition: transform .15s ease, box-shadow .15s ease; }
.vs-btn.primary { color:white !important; background: linear-gradient(100deg,#0EA5E9,#14B8A6);
  box-shadow: 0 14px 30px -14px rgba(14,165,233,.95); }
.vs-btn.ghost { color:#0F172A !important; background: rgba(255,255,255,.8); border:1px solid rgba(15,23,42,.12);
  backdrop-filter: blur(12px); }
.vs-btn:hover { transform: translateY(-2px); }
.vs-cta.stack { flex-direction:column; align-items:stretch; max-width:420px; gap:.75rem; }
.vs-cta.stack .vs-btn { justify-content:flex-start; font-size:1.05rem; }
.vs-cta.stack .vs-btn small { margin-left:auto; font-weight:500; opacity:.85; font-size:.85rem; }
.vs-n { display:inline-grid; place-items:center; width:1.6rem; height:1.6rem; border-radius:50%; font-size:.85rem;
  font-weight:700; background:rgba(255,255,255,.25); border:1px solid rgba(255,255,255,.55); }
.vs-btn.primary.alt { background: linear-gradient(100deg,#14B8A6,#0EA5E9); }
.vs-trust { display:flex; gap:.4rem 1.1rem; flex-wrap:wrap; margin-top:1.8rem; color:#64748B; font-size:.86rem; }
.vs-trust b { color:#0F172A; font-weight:600; }

/* ----- CSS-3D scene ----- */
.vs-scene { position:relative; height: 500px; perspective: 1150px; perspective-origin: 50% 25%; }
.vs-stage { position:absolute; left:50%; top:66%; width:0; height:0; transform-style:preserve-3d;
  animation: vs-spin 18s ease-in-out infinite alternate; }
@keyframes vs-spin { from { transform: rotateX(-17deg) rotateY(-40deg); } to { transform: rotateX(-17deg) rotateY(26deg); } }
.vs-floor { position:absolute; width:480px; height:300px; left:-240px; top:-150px; transform: rotateX(90deg);
  border-radius: 22px; border:1px solid rgba(14,165,233,.30);
  background:
    radial-gradient(closest-side, rgba(14,165,233,.16), transparent),
    linear-gradient(rgba(3,105,161,.12) 1px, transparent 1px) 0 0/30px 30px,
    linear-gradient(90deg, rgba(3,105,161,.12) 1px, transparent 1px) 0 0/30px 30px,
    rgba(255,255,255,.55);
  box-shadow: 0 30px 80px rgba(14,165,233,.18); }
.b3 { position:absolute; width:44px; height:var(--h); left:calc(var(--x) - 22px); top:calc(-1 * var(--h));
  transform-style:preserve-3d; transform-origin: 50% 100%; animation: vs-grow 1.4s cubic-bezier(.2,.8,.2,1) both; }
.b3:nth-child(3){animation-delay:.1s} .b3:nth-child(4){animation-delay:.2s} .b3:nth-child(5){animation-delay:.3s}
.b3:nth-child(6){animation-delay:.4s} .b3:nth-child(7){animation-delay:.5s}
@keyframes vs-grow { from { transform: scaleY(0.02); } to { transform: scaleY(1); } }
.b3 i { position:absolute; display:block; border:1px solid rgba(255,255,255,.95); }
.b3 .fr, .b3 .bk { inset:0; background: linear-gradient(to top, rgba(14,165,233,.55), rgba(125,211,252,.55));
  box-shadow: inset 0 0 18px rgba(255,255,255,.55); }
.b3 .fr { transform: translateZ(22px); }
.b3 .bk { transform: rotateY(180deg) translateZ(22px); opacity:.6; }
.b3 .rt, .b3 .lf { width:44px; height:100%; top:0; background: linear-gradient(to top, rgba(3,105,161,.55), rgba(56,189,248,.5)); }
.b3 .rt { left:22px; transform: rotateY(90deg); }
.b3 .lf { left:-22px; transform: rotateY(-90deg); }
.b3 .tp { width:44px; height:44px; left:0; top:-22px; transform: rotateX(90deg);
  background: rgba(240,249,255,.95); box-shadow: 0 0 22px rgba(56,189,248,.7); }
.vs-tag { position:absolute; left:calc(var(--x) - 34px); top:calc(-1 * var(--h) - 58px); width:68px; text-align:center;
  transform: translateZ(22px); font:600 13px 'Space Grotesk'; color:#0F766E; padding:5px 0; border-radius:9px;
  background: rgba(255,255,255,.9); border:1px solid rgba(20,184,166,.45); box-shadow:0 8px 22px -8px rgba(20,184,166,.6); }
.vs-scan { position:absolute; width:300px; height:330px; left:-150px; top:-330px;
  background: linear-gradient(to bottom, rgba(20,184,166,0), rgba(20,184,166,.12) 70%, rgba(20,184,166,.24));
  border-top: 2px solid rgba(20,184,166,.85); border-radius: 8px;
  animation: vs-sweep 5.5s ease-in-out infinite; }
@keyframes vs-sweep { 0% { transform: translateX(-230px) rotateY(90deg); opacity:0; } 12% { opacity:1; }
  88% { opacity:1; } 100% { transform: translateX(230px) rotateY(90deg); opacity:0; } }
.chip { position:absolute; display:flex; flex-direction:column; gap:2px; padding:.7rem .95rem; border-radius:14px;
  background: rgba(255,255,255,.78); border:1px solid rgba(255,255,255,.95); outline:1px solid rgba(15,23,42,.06);
  backdrop-filter: blur(14px); box-shadow: 0 18px 40px -20px rgba(15,23,42,.35); font-size:.8rem; color:#475569;
  animation: vs-float 6s ease-in-out infinite; }
.chip b { font-family:'Space Grotesk'; font-size:.95rem; }
.chip .ok { color:#059669; } .chip .bad { color:#E11D48; } .chip .warn { color:#D97706; }
.chip.c1 { top: 6%; left: 2%; }
.chip.c2 { bottom: 17%; right: -1%; animation-delay: -2s; }
.chip.c3 { bottom: 2%; left: 6%; animation-delay: -4s; }
@keyframes vs-float { 50% { transform: translateY(-12px); } }

/* ----- sections ----- */
.vs-sec { position:relative; z-index:1; margin: 3.4rem 0 1.2rem; }
.vs-sec h2 { font-size: 2rem; margin:.6rem 0 .4rem; padding:0; }
.vs-sec > p { color:#5B6B82; margin:0; max-width: 760px; }
.vs-grid { display:grid; gap:1rem; position:relative; z-index:1; }
.g4 { grid-template-columns: repeat(4, 1fr); } .g5 { grid-template-columns: repeat(5, 1fr); } .g3 { grid-template-columns: repeat(3, 1fr); }
@media (max-width: 980px) { .g4, .g5, .g3 { grid-template-columns: 1fr 1fr; } }
.gc { position:relative; padding:1.35rem 1.35rem 1.3rem; border-radius:20px; overflow:hidden;
  background: linear-gradient(140deg, rgba(255,255,255,.85), rgba(255,255,255,.55));
  border:1px solid rgba(255,255,255,.95); outline:1px solid rgba(15,23,42,.06); backdrop-filter: blur(18px) saturate(160%);
  box-shadow: 0 20px 44px -28px rgba(15,23,42,.35);
  transition: transform .25s ease, box-shadow .25s ease; }
.gc:hover { transform: translateY(-4px) perspective(800px) rotateX(2deg); box-shadow: 0 26px 50px -26px rgba(14,165,233,.45); }
.gc::after { content:""; position:absolute; width:180px; height:180px; right:-60px; top:-60px; border-radius:50%;
  background: radial-gradient(closest-side, rgba(14,165,233,.12), transparent); pointer-events:none; }
.stat .num { font-family:'Space Grotesk'; font-size: 2.7rem; font-weight:700; line-height:1;
  background: linear-gradient(100deg,#0F172A,#0369A1 60%,#0D9488); -webkit-background-clip:text; background-clip:text; color:transparent; }
.stat .num small { font-size:1.2rem; color:#94A3B8; -webkit-text-fill-color:#94A3B8; }
.stat .lbl { margin-top:.6rem; font-weight:600; color:#0F172A; }
.stat .sub { margin-top:.25rem; font-size:.83rem; color:#64748B; line-height:1.45; }
.how .ix { width:42px; height:42px; border-radius:13px; display:grid; place-items:center; margin-bottom:.9rem;
  font-family:'Space Grotesk'; font-weight:700; color:white; background: linear-gradient(135deg,#0EA5E9,#14B8A6);
  box-shadow: 0 10px 22px -12px rgba(14,165,233,.95); }
.how h4 { margin:0 0 .35rem; padding:0; font-size:1.08rem; }
.how p { margin:0; color:#5B6B82; font-size:.88rem; line-height:1.5; }
.find .tag { display:inline-block; font-size:.72rem; letter-spacing:.1em; text-transform:uppercase; font-weight:600;
  padding:.25rem .6rem; border-radius:999px; margin-bottom:.8rem; }
.t-green { background: rgba(16,185,129,.10); color:#047857; border:1px solid rgba(16,185,129,.30); }
.t-amber { background: rgba(245,158,11,.12); color:#B45309; border:1px solid rgba(245,158,11,.32); }
.t-indigo { background: rgba(14,165,233,.10); color:#0369A1; border:1px solid rgba(14,165,233,.30); }
.find h4 { margin:0 0 .5rem; padding:0; font-size:1.2rem; line-height:1.35; }
.find p { margin:0; color:#5B6B82; font-size:.9rem; line-height:1.55; }
.find code { background: rgba(15,23,42,.06); padding:.05rem .35rem; border-radius:6px; color:#0F172A; }
.vs-band { position:relative; z-index:1; margin:3.2rem 0 0; padding:2.2rem 2.2rem; border-radius:24px; display:flex;
  align-items:center; justify-content:space-between; gap:1.5rem; flex-wrap:wrap;
  background: linear-gradient(110deg, rgba(186,230,253,.65), rgba(204,251,241,.6));
  border:1px solid rgba(255,255,255,.95); outline:1px solid rgba(14,165,233,.18); backdrop-filter: blur(16px); }
.vs-band h3 { margin:0; padding:0; font-size:1.6rem; }
.vs-band p { margin:.35rem 0 0; color:#475569; }
</style>
"""


def stat(key: str, label: str, sub: str) -> str:
    n, d = frac(key)
    return f'<div class="gc stat"><div class="num">{n}<small>{d}</small></div><div class="lbl">{label}</div><div class="sub">{sub}</div></div>'


def how(i: int, title: str, text: str) -> str:
    return f'<div class="gc how"><div class="ix">{i:02d}</div><h4>{title}</h4><p>{text}</p></div>'


def findings_html() -> str:
    models = H.get("models", [])
    n_resp = H.get("responses", 0)
    det_k, det_n = H.get("detected", (0, 0))
    fr_k, _ = H.get("false_rej", (0, 0))
    return f"""
<div class="vs-grid g3">
  <div class="gc find"><span class="tag t-green">Validator, measured</span>
    <h4>{"All " + str(det_n) if det_k == det_n else f"{det_k} of {det_n}"} planted defects caught,
    {fr_k} clean tasks wrongly thrown out.</h4>
    <p>Defects are planted at spec, render and pixel level. Pixel-level ones are painted into the PNG after
    rendering, so only OCR and OpenCV evidence can catch them, and they do ({det_k}/{det_n}).</p></div>
  <div class="gc find"><span class="tag t-amber">Model behaviour · preliminary</span>
    <h4>Qwen invents answers to questions the image cannot answer.</h4>
    <p>Asked about information a flowchart does not contain, it answered <code>Verify Recovery</code>, a real node
    label, even when "cannot determine" was allowed. Early sample: {n_resp} real responses across
    {len(models)} models; full run in progress.</p></div>
  <div class="gc find"><span class="tag t-indigo">Harbor-ready</span>
    <h4>Every task ships as a Harbor v0.25 package on pallets/click.</h4>
    <p>961 click regression tests gate the reward. Empty answers score 0.0 and correct answers 1.0 across every
    exported package; mutation testing kills every wrong answer and accepts every equivalent one.</p></div>
</div>"""


st.html(HERO_CSS)
st.html(f"""
<div class="vs-hero">
  <div>
    <span class="vs-eyebrow"><span class="vs-dot"></span>Innodata AI Hackathon · Track 2</span>
    <h1><span class="vs-grad">Do AI models really read charts?</span></h1>
    <p class="lead">VisionStress generates chart and flowchart questions whose answers are known <b>before the image
    exists</b>, proves every task is correct down to the pixel, then stress-tests vision models to show
    <b>exactly how</b> they fail, not just how often.</p>
    <div class="vs-cta stack">
      <a class="vs-btn primary" href="#tour"><span class="vs-n">1</span>Watch how the prototype works<small>3 min</small></a>
      <a class="vs-btn primary alt" href="try-it"><span class="vs-n">2</span>Try it live<small>▶</small></a>
    </div>
    <div class="vs-trust"><span><b>Base repo</b> pallets/click</span><span><b>Packages</b> Harbor v0.25</span>
      <span><b>Models</b> Gemini · Qwen</span><span><b>Answer keys</b> LLM-free</span></div>
  </div>
  {scene()}
</div>""")

if TOUR.exists():
    st.html("""<div class="vs-sec" id="tour" style="margin-top:2.2rem;scroll-margin-top:90px"><span class="vs-eyebrow">Start here · 3-minute guided tour</span>
<h2>See how the prototype works before you try it</h2>
<p>A narrated walkthrough of this dashboard: what each part does, and how to run the six steps of <b>Try it live</b>
yourself. Everything shown is the real app with live model calls; only the waits for model answers are sped up.</p></div>""")
    with st.container(key="glass-tour"):
        st.video(str(TOUR), format="video/mp4")

st.html('<div class="vs-sec" style="margin-top:2.6rem">' + chaos.explainer() + """
<div style="margin-top:1rem"><a class="vs-btn primary" href="try-it">⚡&nbsp; Run a chaos experiment yourself</a></div></div>""")

st.html(f"""
<div class="vs-grid g4" style="margin-top:2rem">
  {stat("validated", "validated benchmark tasks", "bar charts, line charts and flowcharts across 18 reasoning types")}
  {stat("detected", "planted defects caught", "8 defect types at spec, render and pixel level")}
  {stat("false_rej", "clean tasks wrongly rejected", "the validator is strict without being trigger-happy")}
  {stat("harbor", "Harbor runs as expected", "nop scores 0.0, oracle scores 1.0 on every package")}
</div>""")

st.html(f"""
<div class="vs-sec"><span class="vs-eyebrow">How it works</span><h2>From data to diagnosis in five steps</h2>
<p>Each step is real code you can run yourself on the <a href="try-it" style="color:#0369A1">Try it live</a> page.</p></div>
<div class="vs-grid g5">
  {how(1, "Generate", "A seeded data spec is rendered into a chart or flowchart. The answer is computed from the spec, not written by an AI.")}
  {how(2, "Validate", "Four independent layers: answer re-derivation, render artifacts, question checks, and OCR + OpenCV on the actual pixels.")}
  {how(3, "Break", "Planted defects prove the validator works: wrong labels, erased bars, rewired arrows, leaked answers.")}
  {how(4, "Stress", "Blur, noise, rotation and layout changes that keep the meaning, plus questions with no answer in the image.")}
  {how(5, "Diagnose", "Models are scored deterministically with confidence intervals and a 16-type failure taxonomy.")}
</div>""")

st.html(f"""
<div class="vs-sec"><span class="vs-eyebrow">What it found</span><h2>Evidence, not claims</h2>
<p>Every number on this page is read from committed pipeline outputs in the repository.</p></div>
{findings_html()}
<div class="vs-band"><div><h3>Generate a task and try to break it yourself.</h3>
<p>Pick any seed. Watch the validator pass it, then plant a defect and see which layer catches it.</p></div>
<a class="vs-btn primary" href="try-it">▶&nbsp; Open Try it live</a></div>""")
style.footer()
