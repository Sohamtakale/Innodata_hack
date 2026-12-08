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
import chaos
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
PERTURB_WHAT = {
    "blur": "the whole image is blurred", "noise": "random pixel noise is added",
    "low_resolution": "the image is shrunk and scaled back up, losing detail", "label_degradation": "text labels are faded",
    "contrast": "the contrast is reduced", "rotation": "the image is rotated", "clutter": "stray text is scattered over the image",
}
TRANSFORM_WHAT = {
    "resize": "the image is redrawn at a different size", "translate": "the chart is shifted inside a larger canvas",
    "recolor": "the colours are changed", "label_reposition": "the labels are moved",
    "category_reorder": "the categories are drawn in a different order",
    "layout_lr": "the flowchart is redrawn left to right instead of top to bottom",
    "node_reorder": "the boxes are laid out in a different order",
}
LEVEL_NAMES = {"spec": "spec (data / question)", "render": "render (drawn wrong)",
               "pixel": "pixel (image edited after rendering; generator records still say it is fine)"}
DOWNSTREAM = ("vs_validated", "vs_vtime", "vs_bad", "vs_campaign", "vs_variant", "vs_score")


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


def _model_verdicts(task, var, change: str, excluded: bool) -> None:
    """Held or broke: each model's scored answer on the original image (step 3) vs on the stressed image."""
    pairs = [(name, chaos.benchmark_result(task.task_id, p, st.session_state),
              chaos.benchmark_result(var.task_id, p, st.session_state)) for p, name, *_ in askmodels.PROVIDERS]
    if not any(after for _, _, after in pairs):
        return
    st.html('<div class="vs-kv" style="margin-top:1rem">Chaos verdict per model: original image vs stressed image</div>')
    note = (" This pair is excluded from benchmark scoring (see the guardrail above), so it would not count."
            if excluded else "")
    for col, (name, before, after) in zip(st.columns(len(pairs)), pairs):
        if after is None:
            continue
        a2 = html.escape(askmodels._fmt(after.get("answer")))
        if before is None:
            col.html(chaos.verdict(None, f"{name}: no baseline yet",
                                   f"Stressed image: <b>{a2}</b> ({'correct' if after['correct'] else 'wrong'}). "
                                   f"Ask the models in step 3 as well to compare with the original image."))
            continue
        a1 = html.escape(askmodels._fmt(before.get("answer")))
        line = f"Original: <b>{a1}</b> {'✓' if before['correct'] else '✕'} · Stressed: <b>{a2}</b> {'✓' if after['correct'] else '✕'}."
        if before["correct"] and after["correct"]:
            col.html(chaos.verdict(True, f"{name} held under {html.escape(change.lower())}", line + note))
        elif before["correct"]:
            col.html(chaos.verdict(False, f"{name} broke under {html.escape(change.lower())}",
                                   line + " Same meaning, different answer: exactly the kind of failure VisionStress "
                                          "exists to find." + note))
        elif after["correct"]:
            col.html(chaos.verdict(None, f"{name} was inconsistent", line + " Wrong on the clean image but right on "
                                                                            "the stressed one." + note))
        else:
            col.html(chaos.verdict(None, f"{name} was wrong on both images", line + note))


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

    # ---------------------------------------------------------------- chaos lab intro
    with st.container(key="glass-chaos-intro"):
        style.step("⚡", "Chaos lab: now we attack it on purpose", tag="Our core idea")
        st.html(chaos.explainer(compact=True))

    # ---------------------------------------------------------------- step 4: chaos on the benchmark
    with st.container(key="glass-s3"):
        style.step(4, "Break it", "Corrupt this task on purpose and check that the validator throws it out before any "
                                  "model ever sees it.", tag="Chaos test · the benchmark")
        defects = live.applicable_defects(task)
        visual_first = next((i for i, d in enumerate(defects) if d == "missing_chart_element"), 0)
        defect = st.selectbox("Fault to inject", defects, index=visual_first,
                              format_func=lambda d: DEFECT_NAMES.get(d, d), key=f"vs_defect_{task.task_id}")
        st.html(chaos.experiment(
            hypothesis="The 4-layer validator rejects this task once it has been corrupted.",
            fault=f"<b>{html.escape(DEFECT_NAMES.get(defect, defect))}</b>: "
                  f"{html.escape(chaos.DEFECT_WHAT.get(defect, defect))}.",
            expect=f"The task is REJECTED or FLAGGED. Expected to be caught by "
                   f"{html.escape(live.EXPECTED_DETECTION[defect])}.",
            why="If a corrupted task slipped through, every model would be graded against a broken answer key, "
                "and a bug in the benchmark would be reported as a model failure."))
        b1, b2 = st.columns(2)
        planted = b1.button("Inject this fault & re-validate", type="primary", width="stretch")
        campaign = b2.button(f"Run all {len(defects)} faults on this task", width="stretch",
                             help="Inject every fault type that applies to this task, each into a fresh copy, and "
                                  "re-validate each one.")
        if planted:
            try:
                with st.spinner("Corrupting a copy of the task and re-running all 4 layers…"):
                    st.session_state.vs_bad = live.plant(task, root, defect, seed)
            except Exception as e:  # noqa: BLE001
                st.session_state.pop("vs_bad", None)
                st.error(f"Could not plant that defect: {e}")
        if campaign:
            rows, prog = [], st.progress(0.0)
            for i, d in enumerate(defects):
                prog.progress(i / len(defects), text=f"Fault {i + 1} of {len(defects)}: {DEFECT_NAMES.get(d, d)}…")
                try:
                    b = live.plant(task, root, d, seed)
                    f = _firing(b)
                    rows.append({"fault injected": DEFECT_NAMES.get(d, d),
                                 "where": b.defect_metadata["injection_level"],
                                 "result": b.validation_status,
                                 "caught by": ", ".join(sorted(set(f["layer"]))) if len(f) else "nothing (missed)"})
                except Exception as e:  # noqa: BLE001
                    rows.append({"fault injected": DEFECT_NAMES.get(d, d), "where": "–", "result": "error",
                                 "caught by": str(e)[:120]})
            prog.empty()
            st.session_state.vs_campaign = rows

        bad = st.session_state.get("vs_bad")
        if bad is not None:
            md = bad.defect_metadata
            if bad.validation_status == "PASS":
                st.html(chaos.verdict(False, "Hypothesis failed: the validator missed this fault",
                                      "Reported honestly, never hidden. In benchmark v1 the validator missed 0 of "
                                      "200 planted faults."))
            else:
                layers = ", ".join(sorted(set(_firing(bad)["layer"])))
                st.html(chaos.verdict(True, f"Hypothesis held: the corrupted task was {bad.validation_status}",
                                      f"Caught by {html.escape(layers)}. It is thrown out before it reaches any "
                                      f"model, so no model is ever graded against it."))
            a, b = st.columns(2)
            a.image(str(root / task.image_path), caption="original", width="stretch")
            b.image(str(root / bad.image_path), caption="with the injected fault", width="stretch")
            st.markdown(f"**Injected:** {md['description']}  \n**Where:** "
                        f"{LEVEL_NAMES.get(md['injection_level'], md['injection_level'])}")
            if bad.question != task.question or bad.expected_answer != task.expected_answer:
                st.markdown(f"**Question now:** {bad.question}  \n**Answer key now:** "
                            f"`{_fmt_answer(bad.expected_answer)}` (true answer: `{_fmt_answer(task.expected_answer)}`)")
            if bad.validation_status != "PASS":
                st.markdown("**Evidence from the validator:**")
                st.dataframe(_firing(bad), hide_index=True, width="stretch")

        rows = st.session_state.get("vs_campaign")
        if rows:
            caught = sum(r["result"] in ("REJECTED", "FLAGGED") for r in rows)
            st.html(chaos.verdict(caught == len(rows), f"Chaos campaign: {caught} of {len(rows)} faults caught",
                                  "Every fault type that applies to this task was injected into its own copy of the "
                                  "task, and each copy was fully re-validated."))
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    # ---------------------------------------------------------------- step 5: chaos on the models
    with st.container(key="glass-s4"):
        style.step(5, "Stress it", "Change how the image looks, not what it means, then ask the models again. A model "
                                   "that really reads the image should not change its answer.",
                   tag="Chaos test · the models")
        kind = st.radio("Kind of change", ["Perturbation (image quality)", "Layout change (metamorphic)"],
                        horizontal=True, key="vs_kind")
        pert = kind.startswith("Perturbation")
        options = live.PERTURBATIONS if pert else live.TRANSFORMS[task.image_type]
        names = PERTURB_NAMES if pert else TRANSFORM_NAMES
        op = st.selectbox("Change to inject", options, format_func=lambda o: names.get(o, o),
                          key=f"vs_op_{kind}_{task.task_id}")
        what = (PERTURB_WHAT if pert else TRANSFORM_WHAT).get(op, op)
        st.html(chaos.experiment(
            hypothesis="A model that really reads the image gives the same, correct answer after this change.",
            fault=f"<b>{html.escape(names.get(op, op))}</b>: {html.escape(what)}. The question and the true answer "
                  f"stay exactly the same.",
            expect=("Each model is still correct on the stressed image. Guardrail: an OCR check first confirms "
                    "every answer-critical label is still legible; if not, the pair is excluded, so a model is never "
                    "blamed for an unreadable image." if pert else
                    "Each model gives the identical answer on both layouts (a metamorphic relation). The validator "
                    "re-checks the redrawn image first."),
            why="Most benchmarks test one clean image. Real charts arrive as scans, screenshots and photos; this "
                "shows whether a model's answer survives that, or only works on perfect inputs."))
        if st.button("Inject this change", type="primary"):
            try:
                with st.spinner("Transforming and re-checking answerability…"):
                    st.session_state.vs_variant = (live.perturb(task, root, op, seed) if pert
                                                   else live.metamorphic(task, root, op, seed))
            except Exception as e:  # noqa: BLE001
                st.session_state.pop("vs_variant", None)
                st.error(f"Could not apply that transformation: {e}")
        var = st.session_state.get("vs_variant")
        if var is not None:
            excluded = False
            a, b = st.columns(2)
            a.image(str(root / task.image_path), caption="original", width="stretch")
            b.image(str(root / var.image_path), caption=f"stressed: {var.transformations[0]['type']}",
                    width="stretch")
            if var.metamorphic:
                st.markdown("**Expected relation:** a model should give the **identical** answer on both images "
                            "(only a violation counts against it).")
                if var.metamorphic.get("no_op"):
                    st.info("This transform produced an identical image for this chart, so the benchmark would "
                            "discard it as a trivial pair.")
                _badge(var.validation_status)
                if var.validation_status != "PASS":
                    excluded = True
                    st.dataframe(_firing(var), hide_index=True, width="stretch")
                    st.caption("A variant the validator cannot fully confirm is excluded from consistency scoring, "
                               "so a model is never judged on an image the pipeline itself could not verify.")
            else:
                info = var.transformations[0].get("information_check", {})
                if info.get("checked"):
                    if info["information_preserved"]:
                        st.success(f"Guardrail passed: every answer-critical label is still legible "
                                   f"({', '.join(info['critical_labels']) or 'none needed'}), so the question is "
                                   f"still fair. The pair is used for robustness scoring.")
                    else:
                        excluded = True
                        st.warning(f"Guardrail tripped: {', '.join(info['lost_after'])} became illegible. The pair "
                                   f"is FLAGGED and excluded, so a model is never blamed for an unanswerable image.")
                else:
                    st.info("Information check unavailable (no OCR on this server).")
                with st.expander("Perturbation parameters"):
                    st.json(var.transformations[0]["params"])
            st.divider()
            askmodels.render_chat_panels(var, root / var.image_path, scope=var.task_id,
                                         button_label="Ask the models about the stressed image")
            _model_verdicts(task, var, names.get(op, op), excluded)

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
