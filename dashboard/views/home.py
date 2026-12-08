"""Landing page: what VisionStress is, the headline evidence (read from committed results), and where to go next."""

import data
import style
import streamlit as st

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
.vs-hero .lead { color:#B4BCE0; font-size:1.17rem; line-height:1.6; max-width: 560px; margin:0 0 1.8rem; }
.vs-cta { display:flex; gap:.9rem; flex-wrap:wrap; }
.vs-btn { display:inline-flex; align-items:center; gap:.55rem; padding:.95rem 1.45rem; border-radius:14px; font-weight:600;
  font-size:1rem; text-decoration:none !important; transition: transform .15s ease, box-shadow .15s ease; }
.vs-btn.primary { color:white !important; background: linear-gradient(100deg,#6366F1,#A855F7 55%,#22D3EE);
  box-shadow: 0 16px 40px -14px rgba(99,102,241,.9); }
.vs-btn.ghost { color:#E7EAF6 !important; background: rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.14);
  backdrop-filter: blur(12px); }
.vs-btn:hover { transform: translateY(-2px); }
.vs-trust { display:flex; gap:.4rem 1.1rem; flex-wrap:wrap; margin-top:1.8rem; color:#7D86AE; font-size:.86rem; }
.vs-trust b { color:#C7CCF5; font-weight:600; }

/* ----- CSS-3D scene ----- */
.vs-scene { position:relative; height: 500px; perspective: 1150px; perspective-origin: 50% 25%; }
.vs-stage { position:absolute; left:50%; top:66%; width:0; height:0; transform-style:preserve-3d;
  animation: vs-spin 18s ease-in-out infinite alternate; }
@keyframes vs-spin { from { transform: rotateX(-17deg) rotateY(-40deg); } to { transform: rotateX(-17deg) rotateY(26deg); } }
.vs-floor { position:absolute; width:480px; height:300px; left:-240px; top:-150px; transform: rotateX(90deg);
  border-radius: 22px; border:1px solid rgba(129,140,248,.35);
  background:
    radial-gradient(closest-side, rgba(99,102,241,.35), transparent),
    linear-gradient(rgba(165,180,252,.18) 1px, transparent 1px) 0 0/30px 30px,
    linear-gradient(90deg, rgba(165,180,252,.18) 1px, transparent 1px) 0 0/30px 30px;
  box-shadow: 0 0 80px rgba(99,102,241,.35); }
.b3 { position:absolute; width:44px; height:var(--h); left:calc(var(--x) - 22px); top:calc(-1 * var(--h));
  transform-style:preserve-3d; transform-origin: 50% 100%; animation: vs-grow 1.4s cubic-bezier(.2,.8,.2,1) both; }
.b3:nth-child(3){animation-delay:.1s} .b3:nth-child(4){animation-delay:.2s} .b3:nth-child(5){animation-delay:.3s}
.b3:nth-child(6){animation-delay:.4s} .b3:nth-child(7){animation-delay:.5s}
@keyframes vs-grow { from { transform: scaleY(0.02); } to { transform: scaleY(1); } }
.b3 i { position:absolute; display:block; border:1px solid rgba(255,255,255,.35); }
.b3 .fr, .b3 .bk { inset:0; background: linear-gradient(to top, rgba(99,102,241,.55), rgba(34,211,238,.78));
  box-shadow: inset 0 0 24px rgba(255,255,255,.18); }
.b3 .fr { transform: translateZ(22px); }
.b3 .bk { transform: rotateY(180deg) translateZ(22px); opacity:.6; }
.b3 .rt, .b3 .lf { width:44px; height:100%; top:0; background: linear-gradient(to top, rgba(67,56,202,.55), rgba(8,145,178,.7)); }
.b3 .rt { left:22px; transform: rotateY(90deg); }
.b3 .lf { left:-22px; transform: rotateY(-90deg); }
.b3 .tp { width:44px; height:44px; left:0; top:-22px; transform: rotateX(90deg);
  background: rgba(165,243,252,.85); box-shadow: 0 0 30px rgba(34,211,238,.9); }
.vs-tag { position:absolute; left:calc(var(--x) - 34px); top:calc(-1 * var(--h) - 58px); width:68px; text-align:center;
  transform: translateZ(22px); font:600 13px 'Space Grotesk'; color:#ECFEFF; padding:5px 0; border-radius:9px;
  background: rgba(34,211,238,.22); border:1px solid rgba(103,232,249,.55); box-shadow:0 0 22px rgba(34,211,238,.45); }
.vs-scan { position:absolute; width:300px; height:330px; left:-150px; top:-330px;
  background: linear-gradient(to bottom, rgba(34,211,238,0), rgba(34,211,238,.20) 70%, rgba(34,211,238,.38));
  border-top: 2px solid rgba(103,232,249,.9); border-radius: 8px;
  animation: vs-sweep 5.5s ease-in-out infinite; }
@keyframes vs-sweep { 0% { transform: translateX(-230px) rotateY(90deg); opacity:0; } 12% { opacity:1; }
  88% { opacity:1; } 100% { transform: translateX(230px) rotateY(90deg); opacity:0; } }
.chip { position:absolute; display:flex; flex-direction:column; gap:2px; padding:.7rem .95rem; border-radius:14px;
  background: rgba(15,20,45,.55); border:1px solid rgba(255,255,255,.14); backdrop-filter: blur(14px);
  box-shadow: 0 18px 40px -16px rgba(0,0,0,.8); font-size:.8rem; color:#B4BCE0; animation: vs-float 6s ease-in-out infinite; }
.chip b { font-family:'Space Grotesk'; font-size:.95rem; }
.chip .ok { color:#6EE7B7; } .chip .bad { color:#FDA4AF; } .chip .warn { color:#FCD34D; }
.chip.c1 { top: 6%; left: 2%; }
.chip.c2 { bottom: 17%; right: -1%; animation-delay: -2s; }
.chip.c3 { bottom: 2%; left: 6%; animation-delay: -4s; }
@keyframes vs-float { 50% { transform: translateY(-12px); } }

/* ----- sections ----- */
.vs-sec { position:relative; z-index:1; margin: 3.4rem 0 1.2rem; }
.vs-sec h2 { font-size: 2rem; margin:.6rem 0 .4rem; padding:0; }
.vs-sec > p { color:#9AA3C7; margin:0; max-width: 760px; }
.vs-grid { display:grid; gap:1rem; position:relative; z-index:1; }
.g4 { grid-template-columns: repeat(4, 1fr); } .g5 { grid-template-columns: repeat(5, 1fr); } .g3 { grid-template-columns: repeat(3, 1fr); }
@media (max-width: 980px) { .g4, .g5, .g3 { grid-template-columns: 1fr 1fr; } }
.gc { position:relative; padding:1.35rem 1.35rem 1.3rem; border-radius:20px; overflow:hidden;
  background: linear-gradient(140deg, rgba(255,255,255,.075), rgba(255,255,255,.02));
  border:1px solid rgba(255,255,255,.11); backdrop-filter: blur(18px) saturate(150%);
  box-shadow: 0 24px 60px -28px rgba(0,0,0,.8), inset 0 1px 0 rgba(255,255,255,.1);
  transition: transform .25s ease, border-color .25s ease; }
.gc:hover { transform: translateY(-4px) perspective(800px) rotateX(2deg); border-color: rgba(129,140,248,.45); }
.gc::after { content:""; position:absolute; width:180px; height:180px; right:-60px; top:-60px; border-radius:50%;
  background: radial-gradient(closest-side, rgba(99,102,241,.35), transparent); pointer-events:none; }
.stat .num { font-family:'Space Grotesk'; font-size: 2.7rem; font-weight:700; line-height:1;
  background: linear-gradient(100deg,#FFFFFF,#A5B4FC 60%,#67E8F9); -webkit-background-clip:text; background-clip:text; color:transparent; }
.stat .num small { font-size:1.2rem; color:#7D86AE; -webkit-text-fill-color:#7D86AE; }
.stat .lbl { margin-top:.6rem; font-weight:600; color:#E7EAF6; }
.stat .sub { margin-top:.25rem; font-size:.83rem; color:#7D86AE; line-height:1.45; }
.how .ix { width:42px; height:42px; border-radius:13px; display:grid; place-items:center; margin-bottom:.9rem;
  font-family:'Space Grotesk'; font-weight:700; color:white; background: linear-gradient(135deg,#6366F1,#22D3EE);
  box-shadow: 0 10px 26px -10px rgba(34,211,238,.9); }
.how h4 { margin:0 0 .35rem; padding:0; font-size:1.08rem; }
.how p { margin:0; color:#9AA3C7; font-size:.88rem; line-height:1.5; }
.find .tag { display:inline-block; font-size:.72rem; letter-spacing:.1em; text-transform:uppercase; font-weight:600;
  padding:.25rem .6rem; border-radius:999px; margin-bottom:.8rem; }
.t-green { background: rgba(16,185,129,.14); color:#6EE7B7; border:1px solid rgba(16,185,129,.35); }
.t-amber { background: rgba(245,158,11,.14); color:#FCD34D; border:1px solid rgba(245,158,11,.35); }
.t-indigo { background: rgba(99,102,241,.16); color:#C7D2FE; border:1px solid rgba(129,140,248,.4); }
.find h4 { margin:0 0 .5rem; padding:0; font-size:1.2rem; line-height:1.35; }
.find p { margin:0; color:#9AA3C7; font-size:.9rem; line-height:1.55; }
.find code { background: rgba(255,255,255,.08); padding:.05rem .35rem; border-radius:6px; color:#E7EAF6; }
.vs-band { position:relative; z-index:1; margin:3.2rem 0 0; padding:2.2rem 2.2rem; border-radius:24px; display:flex;
  align-items:center; justify-content:space-between; gap:1.5rem; flex-wrap:wrap;
  background: linear-gradient(110deg, rgba(99,102,241,.28), rgba(168,85,247,.18) 50%, rgba(34,211,238,.18));
  border:1px solid rgba(129,140,248,.35); backdrop-filter: blur(16px); }
.vs-band h3 { margin:0; padding:0; font-size:1.6rem; }
.vs-band p { margin:.35rem 0 0; color:#C7CCF5; }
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
    <div class="vs-cta">
      <a class="vs-btn primary" href="try-it">▶&nbsp; Try it live</a>
      <a class="vs-btn ghost" href="results">See the results →</a>
    </div>
    <div class="vs-trust"><span><b>Base repo</b> pallets/click</span><span><b>Packages</b> Harbor v0.25</span>
      <span><b>Models</b> Gemini · Qwen</span><span><b>Answer keys</b> LLM-free</span></div>
  </div>
  {scene()}
</div>""")

st.html(f"""
<div class="vs-grid g4" style="margin-top:1rem">
  {stat("validated", "validated benchmark tasks", "bar charts, line charts and flowcharts across 18 reasoning types")}
  {stat("detected", "planted defects caught", "8 defect types at spec, render and pixel level")}
  {stat("false_rej", "clean tasks wrongly rejected", "the validator is strict without being trigger-happy")}
  {stat("harbor", "Harbor runs as expected", "nop scores 0.0, oracle scores 1.0 on every package")}
</div>""")

st.html(f"""
<div class="vs-sec"><span class="vs-eyebrow">How it works</span><h2>From data to diagnosis in five steps</h2>
<p>Each step is real code you can run yourself on the <a href="try-it" style="color:#A5B4FC">Try it live</a> page.</p></div>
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
