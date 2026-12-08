"""'Try it live' tab: runs the real VisionStress pipeline on one fresh task per click. No model API calls."""

from __future__ import annotations

import random
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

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
    st.markdown(
        "#### Generate a brand-new visual reasoning task, prove it is correct, then try to break it\n"
        "Every click below runs the real VisionStress pipeline, the same code that built benchmark v1. "
        "The answer is **computed from the data before the image is drawn** (no AI writes answer keys), and a "
        "4-layer validator then reads the actual pixels to confirm the image matches the answer.")
    st.caption(f"Runs entirely on this server: no AI model is called on this page. "
               f"OCR {'enabled' if live.ocr_available() else 'unavailable (layer 4 OCR checks skipped)'}. "
               f"Source code: {REPO_URL}")

    # ---------------------------------------------------------------- step 1
    st.subheader("① Generate a task")
    c1, c2, c3, c4, c5 = st.columns([1.1, 1, 1.6, 1, 0.6])
    family = c1.selectbox("Chart type", live.FAMILIES, key="vs_family",
                          format_func={"bar": "Bar chart", "line": "Line chart", "flowchart": "Flowchart"}.get)
    difficulty = c2.selectbox("Difficulty", live.DIFFICULTIES, index=1, key="vs_difficulty")
    category = c3.selectbox("Question type", ["any"] + live.CATEGORIES[family], key=f"vs_cat_{family}",
                            format_func=lambda c: c.replace("_", " "))
    if "vs_seed" not in st.session_state:
        st.session_state.vs_seed = 42
    seed = int(c4.number_input("Seed", min_value=0, max_value=10_000_000, step=1, key="vs_seed"))
    c5.write("")
    c5.write("")
    c5.button("🎲", help="random seed", on_click=_random_seed)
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
        st.info("Pick a chart type and press **Generate task**. Same seed ⇒ same task, every time.")
        return

    a, b = st.columns([1.35, 1])
    a.image(str(root / task.image_path), width="stretch")
    b.markdown(f"**Question** ({task.task_category.replace('_', ' ')}, {task.difficulty.get('level')})")
    b.markdown(f"> {task.question}")
    b.markdown(f"**Ground-truth answer:** `{_fmt_answer(task.expected_answer)}`{_tol(task)}")
    b.caption("Computed directly from the chart's data spec below, then independently re-derived by a second "
              "implementation (numpy / networkx) during validation.")
    with b.expander("Data spec the image was drawn from"):
        st.json(task.ground_truth["spec"], expanded=False)
    with b.expander("Question spec (what the answer is computed from)"):
        st.json(task.ground_truth["qspec"])

    # ---------------------------------------------------------------- step 2
    st.subheader("② Validate it")
    if st.button("Run the 4-layer validator"):
        with st.spinner("Checking spec, render artifacts, question, and pixels (OCR + OpenCV)…"):
            _, dt = live.validate(task, root)
        st.session_state.vs_validated, st.session_state.vs_vtime = True, dt
    if st.session_state.get("vs_validated"):
        _badge(task.validation_status)
        st.dataframe(pd.DataFrame(live.summarise_findings(task)), hide_index=True, width="stretch")
        st.caption(f"Validated in {st.session_state.vs_vtime:.1f} s. "
                   "Only PASS tasks enter the benchmark.")
    else:
        st.caption("Press the button to check this task before using it.")

    # ---------------------------------------------------------------- step 3
    st.subheader("③ Break it: plant a defect and see if the validator catches it")
    st.caption("This is how the validator itself is tested: 200 planted defects in benchmark v1, 200 caught.")
    defects = live.applicable_defects(task)
    d1, d2 = st.columns([2, 1])
    visual_first = next((i for i, d in enumerate(defects) if d == "missing_chart_element"), 0)
    defect = d1.selectbox("Defect to plant", defects, index=visual_first,
                          format_func=lambda d: DEFECT_NAMES.get(d, d), key=f"vs_defect_{task.task_id}")
    d1.caption(f"Expected to be caught by: {live.EXPECTED_DETECTION[defect]}")
    d2.write("")
    d2.write("")
    if d2.button("Plant defect & re-validate"):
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
            st.markdown(f"**Question now:** {bad.question}  \n**Answer key now:** `{_fmt_answer(bad.expected_answer)}`"
                        f" (true answer: `{_fmt_answer(task.expected_answer)}`)")
        if bad.validation_status == "PASS":
            st.error("MISSED: the validator did not catch this defect. (Reported honestly; in benchmark v1 the "
                     "miss rate was 0/200.)")
        else:
            _badge(bad.validation_status)
            st.markdown("**Caught by:**")
            st.dataframe(_firing(bad), hide_index=True, width="stretch")

    # ---------------------------------------------------------------- step 4
    st.subheader("④ Stress it: change how it looks, not what it means")
    kind = st.radio("Transformation", ["Perturbation (image quality)", "Layout change (metamorphic)"],
                    horizontal=True, key="vs_kind")
    pert = kind.startswith("Perturbation")
    options = live.PERTURBATIONS if pert else live.TRANSFORMS[task.image_type]
    names = PERTURB_NAMES if pert else TRANSFORM_NAMES
    s1, s2 = st.columns([2, 1])
    op = s1.selectbox("Apply", options, format_func=lambda o: names.get(o, o), key=f"vs_op_{kind}_{task.task_id}")
    s2.write("")
    s2.write("")
    if s2.button("Apply transformation"):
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

    # ---------------------------------------------------------------- you be the model
    st.subheader("⑤ You be the model")
    st.caption("Answer the question above. Your answer is scored by the exact deterministic scorer used for "
               "Gemini and Qwen: same parsing, normalisation, and tolerance. No AI judge.")
    st.markdown(f"> {task.question}")
    hint = {"number": "a number, e.g. 42 or 12.5%", "label": "a name from the image",
            "list": "items separated by commas or →", "bool": "Yes or No"}.get(task.answer_type, "")
    y1, y2 = st.columns([2, 1])
    ans = y1.text_input(f"Your answer ({hint}; or CANNOT_DETERMINE)", key=f"vs_ans_{task.task_id}")
    y2.write("")
    y2.write("")
    if y2.button("Score my answer") and ans.strip():
        st.session_state.vs_score = live.score_answer(task, ans)
    r = st.session_state.get("vs_score")
    if r is not None:
        exp = f"`{_fmt_answer(r['expected_answer'])}`{_tol(task)}"
        if r["correct"]:
            st.success(f"Correct ({r['outcome']}). Expected {exp}, you said `{_fmt_answer(r['parsed_answer'])}`.")
        else:
            why = r["failure_category"] or r["outcome"]
            st.error(f"Not correct: classified as **{why.replace('_', ' ')}**. Expected {exp}, parsed your "
                     f"answer as `{_fmt_answer(r['parsed_answer'])}` (status {r['parsed_status']}).")
