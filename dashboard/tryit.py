"""'Try it live' tab: runs the real VisionStress pipeline on one fresh task per click.
The only model API calls are the "Ask the models" chat panels (see askmodels.py)."""

from __future__ import annotations

import random
import tempfile
from pathlib import Path

import html

import pandas as pd
import streamlit as st

import askmodels
import style

from visionstress import live

REPO_URL = "https://github.com/Sohamtakale/Innodata_hack"

DEFECT_NAMES = {
    "incorrect_answer_key": "Wrong answer key",
    "incorrect_axis_label": "Wrong axis label",
    "incorrect_axis_scale": "Wrong axis scale",
    "missing_chart_element": "Missing chart element",
    "incorrect_flowchart_connection": "Wrong flowchart arrow",
    "altered_node_label": "Altered node label",
    "answer_leakage": "Answer leaked into the image",
    "nonexistent_reference": "Question refers to something that isn't there",
}
PERTURB_NAMES = {
    "blur": "Blur", "noise": "Noise", "low_resolution": "Low resolution", "label_degradation": "Faded labels",
    "contrast": "Low contrast", "rotation": "Rotation", "clutter": "Clutter (stray text)",
}
TRANSFORM_NAMES = {
    "resize": "Resize", "translate": "Shift / pad", "recolor": "Recolour", "label_reposition": "Move labels",
    "category_reorder": "Reorder categories", "layout_lr": "Left-to-right layout", "node_reorder": "Reorder nodes",
}
LEVEL_NAMES = {"spec": "spec (data / question)", "render": "render (drawn wrong)",
               "pixel": "pixel (image edited after rendering; generator records still say it is fine)"}
DOWNSTREAM = ("vs_validated", "vs_vtime", "vs_bad", "vs_variant", "vs_score")


def _root() -> Path:
    if "vs_root" not in st.session_state:
        st.session_state.vs_root = Path(tempfile.mkdtemp(prefix="vstress-live-"))
    return st.session_state.vs_root


def _reset_downstream() -> None:
    for k in DOWNSTREAM:
        st.session_state.pop(k, None)


def _random_seed() -> None:
    st.session_state.vs_seed = random.randint(1, 99_999)


def _badge(status: str, where=st) -> None:
    text = {"PASS": "PASS: the task is consistent and kept in the benchmark",
            "FLAGGED": "FLAGGED: weak or unconfirmed evidence; excluded from scoring, kept for review",
            "REJECTED": "REJECTED: contradiction found; the task is thrown out"}.get(status, status)
    {"PASS": where.success, "FLAGGED": where.warning, "REJECTED": where.error}.get(status, where.info)(text)


def _fmt_answer(v) -> str:
    if isinstance(v, list):
        return " → ".join(map(str, v)) if len(v) > 3 else ", ".join(map(str, v))
    return str(v)


def _tol(t) -> str:
    tol = t.tolerance or {}
    if "abs" in tol:
        return f" (± {tol['abs']:g})"
    if "rel" in tol:
        return f" (± {100 * tol['rel']:g}%)"
    return ""


def _firing(task) -> pd.DataFrame:
    rows = [{"layer": live.LAYER_NAMES.get(f["layer"], f"L{f['layer']}"), "check": f["check"],
             "severity": f["severity"].upper(), "evidence": f["message"]}
            for f in task.validation_log if f.get("severity") in ("reject", "flag")]
    return pd.DataFrame(rows)


def render() -> None:
    root = _root()
    style.page_head(
        "Live pipeline",
        "Try it live",
        "Generate a brand-new visual reasoning task, prove it is correct, ask Gemini and Qwen about it live, then try "
        "to break it. Every click runs the real VisionStress pipeline, the same code that built benchmark v1. AI models "
        "are called only when you press Ask in step 3. "
        f"OCR {'enabled' if live.ocr_available() else 'unavailable (layer-4 OCR checks skipped)'}.")

    # ---------------------------------------------------------------- step 1
    with st.container(key="glass-s1"):
        style.step(1, "Generate a task",
                   "A seeded data spec is drawn as an image; the answer is computed from the spec, not by an AI.")
        c1, c2, c3, c4, c5 = st.columns([1.1, 1, 1.6, 1, 0.45], vertical_alignment="bottom")
        family = c1.selectbox("Chart type", live.FAMILIES, key="vs_family",
                              format_func={"bar": "Bar chart", "line": "Line chart", "flowchart": "Flowchart"}.get)
        difficulty = c2.selectbox("Difficulty", live.DIFFICULTIES, index=1, key="vs_difficulty")
        category = c3.selectbox("Question type", ["any"] + live.CATEGORIES[family], key=f"vs_cat_{family}",
                                format_func=lambda c: c.replace("_", " "))
        if "vs_seed" not in st.session_state:
            st.session_state.vs_seed = 42
        seed = int(c4.number_input("Seed", min_value=0, max_value=10_000_000, step=1, key="vs_seed"))
        c5.button("🎲", help="random seed", on_click=_random_seed, width="stretch")
        if st.button("Generate task", type="primary"):
            _reset_downstream()
            try:
                with st.spinner("Building spec → rendering image → writing question → computing answer…"):
                    st.session_state.vs_task = live.generate_one(root, family, difficulty, seed,
                                                                 None if category == "any" else category)
            except Exception as e:  # noqa: BLE001 - shown to the user, never a stack trace
                st.session_state.pop("vs_task", None)
                st.error(f"Could not generate that task: {e}")

        task = st.session_state.get("vs_task")
        if task is None:
            st.caption("Pick a chart type and press **Generate task**. Same seed ⇒ same task, every time.")
            return

        a, b = st.columns([1.35, 1], gap="large")
        a.image(str(root / task.image_path), width="stretch")
        b.html(f'<div class="vs-kv">Question · {task.task_category.replace("_", " ")} · '
               f'{task.difficulty.get("level")}</div><div class="vs-q">{html.escape(task.question)}</div>'
               f'<div class="vs-kv">Ground-truth answer</div>'
               f'<div class="vs-answer vs-grad">{html.escape(_fmt_answer(task.expected_answer))}'
               f'<span class="vs-tol">{_tol(task)}</span></div>')
        b.caption("Computed directly from the data spec below, then independently re-derived by a second "
                  "implementation (numpy / networkx) during validation.")
        with b.expander("Data spec the image was drawn from"):
            st.json(task.ground_truth["spec"], expanded=False)
        with b.expander("Question spec (what the answer is computed from)"):
            st.json(task.ground_truth["qspec"])

    # ---------------------------------------------------------------- step 2
    with st.container(key="glass-s2"):
        style.step(2, "Validate it", "Four independent layers. Only PASS tasks enter the benchmark.")
        if st.button("Run the 4-layer validator", type="primary"):
            with st.spinner("Checking spec, render artifacts, question, and pixels (OCR + OpenCV)…"):
                _, dt = live.validate(task, root)
            st.session_state.vs_validated, st.session_state.vs_vtime = True, dt
        if st.session_state.get("vs_validated"):
            _badge(task.validation_status)
            st.dataframe(pd.DataFrame(live.summarise_findings(task)), hide_index=True, width="stretch")
            st.caption(f"Validated in {st.session_state.vs_vtime:.1f} s.")

    # ---------------------------------------------------------------- step 3: live models
    with st.container(key="glass-s3ask"):
        style.step(3, "Ask the models", "The same image and question go to Gemini and to Qwen on Groq, live and in "
                                        "parallel. Each answer is scored against the ground truth by the benchmark's "
                                        "deterministic scorer.")
        askmodels.render_chat_panels(task, root / task.image_path, scope=task.task_id)

    # ---------------------------------------------------------------- step 4
    with st.container(key="glass-s3"):
        style.step(4, "Break it", "Plant a defect on purpose and see whether the validator catches it. This is how "
                                  "the validator itself is tested: 200 planted defects in benchmark v1, 200 caught.")
        defects = live.applicable_defects(task)
        d1, d2 = st.columns([2, 1], vertical_alignment="bottom")
        visual_first = next((i for i, d in enumerate(defects) if d == "missing_chart_element"), 0)
        defect = d1.selectbox("Defect to plant", defects, index=visual_first,
                              format_func=lambda d: DEFECT_NAMES.get(d, d), key=f"vs_defect_{task.task_id}")
        planted = d2.button("Plant defect & re-validate", type="primary", width="stretch")
        st.caption(f"Expected to be caught by: {live.EXPECTED_DETECTION[defect]}")
        if planted:
            try:
                with st.spinner("Corrupting a copy of the task and re-running all 4 layers…"):
                    st.session_state.vs_bad = live.plant(task, root, defect, seed)
            except Exception as e:  # noqa: BLE001
                st.session_state.pop("vs_bad", None)
                st.error(f"Could not plant that defect: {e}")
        bad = st.session_state.get("vs_bad")
        if bad is not None:
            md = bad.defect_metadata
            a, b = st.columns(2)
            a.image(str(root / task.image_path), caption="original", width="stretch")
            b.image(str(root / bad.image_path), caption="with planted defect", width="stretch")
            st.markdown(f"**Planted:** {md['description']}  \n**Injected at:** "
                        f"{LEVEL_NAMES.get(md['injection_level'], md['injection_level'])}")
            if bad.question != task.question or bad.expected_answer != task.expected_answer:
                st.markdown(f"**Question now:** {bad.question}  \n**Answer key now:** "
                            f"`{_fmt_answer(bad.expected_answer)}` (true answer: `{_fmt_answer(task.expected_answer)}`)")
            if bad.validation_status == "PASS":
                st.error("MISSED: the validator did not catch this defect. (Reported honestly; in benchmark v1 "
                         "the miss rate was 0/200.)")
            else:
                _badge(bad.validation_status)
                st.markdown("**Caught by:**")
                st.dataframe(_firing(bad), hide_index=True, width="stretch")

    # ---------------------------------------------------------------- step 4
    with st.container(key="glass-s4"):
        style.step(5, "Stress it", "Change how the image looks, not what it means, and check it is still answerable.")
        kind = st.radio("Transformation", ["Perturbation (image quality)", "Layout change (metamorphic)"],
                        horizontal=True, key="vs_kind")
        pert = kind.startswith("Perturbation")
        options = live.PERTURBATIONS if pert else live.TRANSFORMS[task.image_type]
        names = PERTURB_NAMES if pert else TRANSFORM_NAMES
        s1, s2 = st.columns([2, 1], vertical_alignment="bottom")
        op = s1.selectbox("Apply", options, format_func=lambda o: names.get(o, o),
                          key=f"vs_op_{kind}_{task.task_id}")
        if s2.button("Apply transformation", type="primary", width="stretch"):
            try:
                with st.spinner("Transforming and re-checking answerability…"):
                    st.session_state.vs_variant = (live.perturb(task, root, op, seed) if pert
                                                   else live.metamorphic(task, root, op, seed))
            except Exception as e:  # noqa: BLE001
                st.session_state.pop("vs_variant", None)
                st.error(f"Could not apply that transformation: {e}")
        var = st.session_state.get("vs_variant")
        if var is not None:
            a, b = st.columns(2)
            a.image(str(root / task.image_path), caption="original", width="stretch")
            b.image(str(root / var.image_path), caption=f"transformed: {var.transformations[0]['type']}",
                    width="stretch")
            if var.metamorphic:
                rel = var.metamorphic["relation"]
                st.markdown(f"**Expected relation:** a model should give the **{rel}** answer on both images "
                            f"(only a violation counts against it).")
                if var.metamorphic.get("no_op"):
                    st.info("This transform produced an identical image for this chart, so the benchmark would "
                            "discard it as a trivial pair.")
                _badge(var.validation_status)
                if var.validation_status != "PASS":
                    st.dataframe(_firing(var), hide_index=True, width="stretch")
                    st.caption("A variant the validator cannot fully confirm is excluded from consistency scoring, "
                               "so a model is never judged on an image the pipeline itself could not verify.")
            else:
                info = var.transformations[0].get("information_check", {})
                if info.get("checked"):
                    if info["information_preserved"]:
                        st.success(f"Information preserved: every answer-critical label is still legible "
                                   f"({', '.join(info['critical_labels']) or 'none needed'}). The pair is used for "
                                   f"robustness scoring.")
                    else:
                        st.warning(f"Information loss suspected: {', '.join(info['lost_after'])} became illegible. "
                                   f"The pair is FLAGGED and excluded, so a model is never blamed for an "
                                   f"unanswerable image.")
                else:
                    st.info("Information check unavailable (no OCR on this server).")
                with st.expander("Perturbation parameters"):
                    st.json(var.transformations[0]["params"])
            st.divider()
            askmodels.render_chat_panels(var, root / var.image_path, scope=var.task_id,
                                         button_label="Ask the models about this version")

    # ---------------------------------------------------------------- you be the model
    with st.container(key="glass-s5"):
        style.step(6, "You be the model", "Your answer is scored by the exact deterministic scorer used for Gemini "
                                          "and Qwen: same parsing, normalisation and tolerance. No AI judge.")
        st.html(f'<div class="vs-q">{html.escape(task.question)}</div>')
        hint = {"number": "a number, e.g. 42 or 12.5%", "label": "a name from the image",
                "list": "items separated by commas or →", "bool": "Yes or No"}.get(task.answer_type, "")
        y1, y2 = st.columns([2, 1], vertical_alignment="bottom")
        ans = y1.text_input(f"Your answer ({hint}; or CANNOT_DETERMINE)", key=f"vs_ans_{task.task_id}")
        if y2.button("Score my answer", type="primary", width="stretch") and ans.strip():
            st.session_state.vs_score = live.score_answer(task, ans)
        r = st.session_state.get("vs_score")
        if r is not None:
            exp = f"`{_fmt_answer(r['expected_answer'])}`{_tol(task)}"
            if r["correct"]:
                st.success(f"Correct ({r['outcome']}). Expected {exp}, you said "
                           f"`{_fmt_answer(r['parsed_answer'])}`.")
            else:
                why = r["failure_category"] or r["outcome"]
                st.error(f"Not correct: classified as **{why.replace('_', ' ')}**. Expected {exp}, parsed your "
                         f"answer as `{_fmt_answer(r['parsed_answer'])}` (status {r['parsed_status']}).")
    style.footer()
