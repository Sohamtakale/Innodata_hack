"""'Ask the models': two side-by-side chat windows, Gemini and Groq, answering about the same image live."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from visionstress import live_models

MAX_ASKS_PER_SESSION = 12
PROVIDERS = [
    ("gemini", "Gemini", "Google", ":material/auto_awesome:"),
    ("groq", "Qwen on Groq", "Groq", ":material/bolt:"),
]


@st.cache_resource
def adapters():
    """Shared by every visitor, so the key pools (and their rate-limit memory) are shared too."""
    return live_models.load_adapters()


def _fmt(v) -> str:
    if v is None:
        return "no answer"
    if isinstance(v, list):
        return " → ".join(map(str, v)) if len(v) > 3 else ", ".join(map(str, v))
    return str(v)


def _verdict(r: dict) -> str:
    if r.get("correct"):
        label, cls = ("✓ Correct" if r["outcome"] == "correct" else "✓ Correctly abstained"), "ok"
    elif r.get("outcome") == "false_abstention":
        label, cls = "⚠ Abstained, but the answer is in the image", "warn"
    elif r.get("outcome") == "hallucination":
        label, cls = "✕ Hallucinated an answer", "bad"
    else:
        label, cls = f"✕ Wrong · {(r.get('failure_category') or r.get('outcome') or '').replace('_', ' ')}", "bad"
    return f'<span class="vs-verdict {cls}">{html.escape(label)}</span>'


def _meta(r: dict) -> str:
    bits = []
    if r.get("latency_ms"):
        bits.append(f"{r['latency_ms'] / 1000:.1f} s")
    bits.append({"live": "live call", "cached": "cached answer"}.get(r.get("source"), r.get("source", "")))
    return f'<div class="vs-chat-meta">{" · ".join(bits)}</div>'


def _bench_note(ad) -> str:
    bench = getattr(ad, "benchmark_model_id", None)
    if not ad or not bench or bench == ad.model_id:
        return ""
    return f'<br><span class="vs-chat-bench">live demo model · the benchmark scored {html.escape(bench)}</span>'


def _render_msg(m: dict, avatar: str) -> None:
    if m["role"] == "user":
        with st.chat_message("user", avatar=":material/person:"):
            if m.get("image"):
                st.image(m["image"], width=260)
            st.markdown(m["text"])
        return
    with st.chat_message("assistant", avatar=avatar):
        _render_answer(m["result"])


def _render_answer(r: dict) -> None:
    if r.get("error"):
        st.html(f'<div class="vs-chat-err">Could not get an answer: {html.escape(str(r["error"])[:300])}</div>')
        return
    st.html(f'<div class="vs-chat-answer">{html.escape(_fmt(r.get("answer")))}</div>')
    if "correct" in r:
        st.html(_verdict(r) + _meta(r))
    else:
        expl = r.get("explanation")
        st.html((f'<div class="vs-chat-expl">{html.escape(str(expl))}</div>' if expl else "")
                + '<span class="vs-verdict neutral">follow-up · not scored</span>' + _meta(r))
    with st.expander("Raw response"):
        st.code(r.get("raw_response") or "", language="json")


def render_chat_panels(task, image_path: Path, scope: str, button_label: str = "Ask Gemini and Qwen") -> None:
    """Chat windows for one image. ``scope`` keys the conversation (one per task / variant)."""
    configured = live_models.keys_configured()
    hist_key = f"vs_chat_{scope}"
    hist = st.session_state.setdefault(hist_key, {p: [] for p, *_ in PROVIDERS})
    used = st.session_state.get("vs_asks", 0)
    left = MAX_ASKS_PER_SESSION - used

    if not any(configured.values()):
        st.info("Live model calls are not configured on this server (no API keys). Everything else on this page "
                "still works.")
        return

    pending: tuple[str, str | None] | None = None
    queued = st.session_state.pop(f"vs_pending_{scope}", None)
    if queued:  # a follow-up sent on the previous run; its user bubble is already in the history
        pending = ("followup", queued)
        st.session_state[f"fq_{scope}"] = ""
    c1, c2 = st.columns([1, 2], vertical_alignment="center")
    if c1.button(button_label, type="primary", key=f"ask_{scope}", disabled=left <= 0 or bool(queued),
                 width="stretch"):
        q = task.question
        for p, *_ in PROVIDERS:
            hist[p].append({"role": "user", "image": str(image_path), "text": q})
        pending = ("benchmark", None)
    c2.caption(f"Sends this image and the benchmark prompt to both models in parallel; answers are scored against "
               f"the ground truth. Both usually reply within a few seconds. "
               f"{max(0, left)} of {MAX_ASKS_PER_SESSION} asks left this session.")

    if hist["gemini"] or hist["groq"] or pending:
        followup = None
        cols = st.columns(2, gap="medium")
        slots = {}
        for (p, name, vendor, avatar), col in zip(PROVIDERS, cols):
            ad = adapters().get(p)
            with col.container(key=f"glass-chat-{p}-{scope}"):
                live_badge = ('<span class="vs-chat-live">● live</span>' if configured.get(p)
                              else '<span class="vs-chat-off">no key</span>')
                st.html(f'<div class="vs-chat-head"><span class="vs-chat-av {p}">{name[0]}</span><div>'
                        f'<b>{name}</b><small>{html.escape(ad.model_id if ad else "")} · {vendor}{_bench_note(ad)}</small></div>'
                        f'{live_badge}</div>')
                for m in hist[p]:
                    _render_msg(m, avatar)
                if pending:
                    with st.chat_message("assistant", avatar=avatar):
                        slots[p] = st.empty()
                        slots[p].html('<div class="vs-typing"><i></i><i></i><i></i></div>')

        f1, f2 = st.columns([4, 1], vertical_alignment="bottom")
        fq = f1.text_input("Ask both models something else about this image", key=f"fq_{scope}",
                           placeholder="e.g. Which category is the smallest, and by how much?")
        if f2.button("Send", key=f"send_{scope}", disabled=left <= 0 or pending is not None, width="stretch") \
                and fq.strip():
            followup = fq.strip()

        if pending:
            st.session_state.vs_asks = used + 1
            for r in live_models.ask(task, image_path, adapters(), question=pending[1]):
                p = r["provider"]
                if p in slots:
                    with slots[p].container():
                        _render_answer(r)
                hist[p].append({"role": "assistant", "result": r})
            st.rerun()  # redraw from history so the buttons are enabled again
        if followup:
            for p, *_ in PROVIDERS:
                hist[p].append({"role": "user", "text": followup})
            st.session_state[f"vs_pending_{scope}"] = followup
            st.rerun()
