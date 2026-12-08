"""Chaos engineering, made visible: the explainer (Home + Try it live) and the experiment cards for steps 4-5.

VisionStress breaks its own pipeline on purpose, at three targets, and checks that it survives:
the benchmark (planted defects -> validator), the models (perturbations / layout changes -> same answer?) and the
Harbor graders (mutated answers -> must fail). Every number shown here is read from committed outputs."""

from __future__ import annotations

import html

import data

E = html.escape

DEFECT_WHAT = {
    "incorrect_answer_key": "the answer key is changed so it no longer matches the image",
    "incorrect_axis_label": "an axis label in the image is changed",
    "incorrect_axis_scale": "the axis scale is drawn wrong, so values read off the chart are wrong",
    "missing_chart_element": "a bar, point or box is erased from the image",
    "incorrect_flowchart_connection": "an arrow in the flowchart is rewired to the wrong box",
    "altered_node_label": "a box label in the flowchart is changed",
    "answer_leakage": "the answer is written into the image, so it could be copied instead of worked out",
    "nonexistent_reference": "the question now asks about something that is not in the image",
}


def _frac(key: str) -> str:
    h = data.headline()
    if key not in h:
        return "–"
    k, n = h[key]
    return f"{k}/{n}"


def _counts() -> dict:
    c = data.bench_manifest().get("counts", {})
    tot = lambda g: sum(c.get(g, {}).values())
    return {"perturbed": tot("perturbed"), "flagged": c.get("perturbed", {}).get("FLAGGED", 0),
            "metamorphic": tot("metamorphic"), "abstention": tot("abstention")}


def explainer(compact: bool = False) -> str:
    """The 'what is chaos engineering here, and why' block."""
    n = _counts()
    head = ("" if compact else
            '<span class="vs-eyebrow chaos">Our core idea · chaos engineering for AI evaluation</span>'
            "<h2>We attack our own benchmark, so you can trust its verdicts</h2>")
    lead = ("Chaos engineering means breaking a system <b>on purpose</b> to prove it survives. Most benchmarks are "
            "trusted blindly. VisionStress injects faults at three points and checks the result every time:")
    cards = [
        ("1", "Attack the benchmark", "Try it live · step 4",
         "Corrupt a task: wrong answer key, erased bar, rewired arrow, leaked answer. The validator must reject it "
         "<b>before any model sees it</b>, or a model would be graded against a broken answer key.",
         f"{_frac('detected')} planted faults caught · {_frac('false_rej')} clean tasks wrongly rejected"),
        ("2", "Attack the models", "Try it live · step 5",
         "Blur, noise, rotation, faded labels, redrawn layouts: the image changes, the meaning does not. A model that "
         "really reads the chart must give <b>the same answer</b>. An OCR guard drops any image that became unreadable, "
         "so a model is never blamed unfairly.",
         f"{n['perturbed']} stressed images · {n['metamorphic']} layout pairs · {n['abstention']} unanswerable questions"),
        ("3", "Attack the graders", "Harbor tasks tab",
         "Feed deliberately wrong answers to every packaged Harbor task. Each grader must fail them, so a lazy or "
         "wrong agent can never score.",
         f"{_frac('mutants')} wrong answers rejected"),
    ]
    cards_html = "".join(
        f'<div class="vs-chaos-card"><div class="vs-chaos-n">{i}</div><div class="vs-chaos-where">{E(where)}</div>'
        f"<h4>{E(t)}</h4><p>{body}</p><div class=\"vs-chaos-stat\">{E(stat)}</div></div>"
        for i, t, where, body, stat in cards)
    loop = ('<div class="vs-chaos-loop"><span>Hypothesis</span><i>→</i><span class="fault">Inject a fault</span><i>→</i>'
            '<span>Observe</span><i>→</i><span class="ok">Verdict: held or broke</span></div>')
    return (f'<div class="vs-chaos{" compact" if compact else ""}">{head}<p class="vs-chaos-lead">{lead}</p>'
            f'<div class="vs-chaos-grid">{cards_html}</div>{loop}</div>')


def experiment(hypothesis: str, fault: str, expect: str, why: str) -> str:
    rows = [("Hypothesis", hypothesis, ""), ("Fault injected", fault, "fault"), ("Pass condition", expect, ""),
            ("Why it matters", why, "why")]
    return '<div class="vs-exp">' + "".join(
        f'<div class="vs-exp-row {c}"><b>{E(k)}</b><span>{v}</span></div>' for k, v, c in rows) + "</div>"


def verdict(ok: bool | None, title: str, body: str = "") -> str:
    cls = {True: "ok", False: "bad", None: "warn"}[ok]
    icon = {True: "✓", False: "✕", None: "!"}[ok]
    return (f'<div class="vs-chaos-verdict {cls}"><div class="ic">{icon}</div><div><b>{title}</b>'
            f'{f"<p>{body}</p>" if body else ""}</div></div>')


def benchmark_result(scope: str, provider: str, state) -> dict | None:
    """The latest scored (benchmark-prompt) answer a model gave in a chat, or None."""
    for m in reversed(state.get(f"vs_chat_{scope}", {}).get(provider, [])):
        r = m.get("result")
        if m["role"] == "assistant" and r and "correct" in r and not r.get("error"):
            return r
    return None
