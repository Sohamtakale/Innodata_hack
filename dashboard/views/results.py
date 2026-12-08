"""Benchmark composition and model results (accuracy, robustness, abstention, metamorphic, failures)."""

import pandas as pd
import streamlit as st

import data
import style
from data import MIN_CELL, SERIES, pct

style.page_head("Results", "Benchmark & model results",
                "How the benchmark was built, how much of it survived validation, and how Gemini and Qwen did. "
                "Every number is read from committed pipeline outputs.")

bman, defects, metrics = data.bench_manifest(), data.defects(), data.metrics()
note = data.partial_run_note()

with st.container(key="glass-bench"):
    style.step("◆", "The benchmark")
    c = bman.get("counts", {})
    base = c.get("base", {})
    n_gen = sum(base.values()) if base else 0
    cols = st.columns(5)
    cols[0].metric("Generated base tasks", n_gen)
    cols[1].metric("Validated (PASS)", base.get("PASS", 0))
    cols[2].metric("Rejection rate", f"{100 * base.get('REJECTED', 0) / n_gen:.1f}%" if n_gen else "n/a")
    if defects:
        dr, fr = defects["defect_detection_rate"], defects["false_rejection_rate"]
        cols[3].metric("Planted-defect detection", f"{100 * dr['rate']:.1f}%", help=f"{dr['k']}/{dr['n']}")
        cols[4].metric("False rejection rate", f"{100 * fr['rate']:.1f}%", help=f"{fr['k']}/{fr['n']}")
    st.dataframe(pd.DataFrame({k: v for k, v in c.items() if isinstance(v, dict) and k in
                               ("base", "abstention", "metamorphic", "perturbed", "defects")}).T.fillna(0).astype(int),
                 width="stretch")

pm = metrics.get("per_model", {})
if not pm:
    st.warning("No evaluation results yet (run `vstress eval`).")
    st.stop()
if note:
    st.warning(note)


def frame(key):
    out = {}
    for m, p in pm.items():
        for k, v in p[key].items():
            out.setdefault(k, {})[m] = v.get("rate") if isinstance(v, dict) else v
    return pd.DataFrame(out).T


def ci_table(key):
    """Same cells as the chart, with k/n and the 95% Wilson interval, so small samples are visible."""
    rows = {}
    for m, p in pm.items():
        for k, v in p[key].items():
            rows.setdefault(k, {})[m] = pct(v) if v.get("n") else "not sampled yet"
    return pd.DataFrame(rows).T.fillna("not sampled yet")


colors = SERIES[:len(pm)]

with st.container(key="glass-headline"):
    style.step("◆", "Headline metrics per model", "condition A (CANNOT_DETERMINE allowed) unless stated")
    st.dataframe(pd.DataFrame([{
        "model": m, "task accuracy": pct(p["task_accuracy"]),
        "robustness retention": (f'{p["robustness"]["ALL"]["retention"]:.2f} (pairs={p["robustness"]["ALL"]["pairs"]})'
                                 if p["robustness"].get("ALL", {}).get("retention") is not None else "n/a"),
        "abstention acc (A)": pct(p["abstention"]["A"]["abstention_accuracy"]),
        "hallucination (A)": pct(p["abstention"]["A"]["hallucination_rate"]),
        "hallucination (B)": pct(p["abstention"]["B"]["hallucination_rate"]),
        "metamorphic consistency": pct(p["metamorphic"].get("ALL", {}).get("consistency"))}
        for m, p in pm.items()]), hide_index=True, width="stretch")

with st.container(key="glass-format"):
    style.step("◆", "Accuracy by visual format")
    st.bar_chart(frame("accuracy_by_image_type"), color=colors, stack=False, horizontal=True)
    with st.expander("Sample sizes and 95% confidence intervals", expanded=bool(note)):
        st.dataframe(ci_table("accuracy_by_image_type"), width="stretch")

with st.container(key="glass-category"):
    style.step("◆", "Accuracy by task category")
    st.bar_chart(frame("accuracy_by_category"), color=colors, stack=False, horizontal=True, height=560)
    with st.expander("Sample sizes and 95% confidence intervals", expanded=bool(note)):
        st.dataframe(ci_table("accuracy_by_category"), width="stretch")

with st.container(key="glass-robust"):
    style.step("◆", "Robustness under perturbation", "accuracy retained on matched original / perturbed pairs")
    rob = {m: {k: v["retention"] for k, v in p["robustness"].items() if (v.get("pairs") or 0) >= MIN_CELL}
           for m, p in pm.items()}
    if any(rob.values()):
        st.bar_chart(pd.DataFrame(rob), color=colors, stack=False, horizontal=True)
    else:
        st.caption(f"No perturbation has {MIN_CELL}+ matched pairs yet, so retention is not charted "
                   f"(cells under {MIN_CELL} are not interpreted). Raw counts below.")
    st.dataframe(pd.DataFrame([{"model": m, "perturbation": k, **{x: v[x] for x in (
        "pairs", "acc_original", "acc_perturbed", "retention", "broken_by_perturbation", "fixed_by_perturbation",
        "mcnemar_p")}} for m, p in pm.items() for k, v in p["robustness"].items()]), hide_index=True, width="stretch")

with st.container(key="glass-abst"):
    style.step("◆", "Abstention", "same image and question: (A) CANNOT_DETERMINE offered vs (B) not offered")
    st.dataframe(pd.DataFrame([{
        "model": m, "condition": cond, "abstention accuracy": pct(p["abstention"][cond]["abstention_accuracy"]),
        "hallucination rate": pct(p["abstention"][cond]["hallucination_rate"]),
        "false abstention rate": pct(p["abstention"][cond]["false_abstention_rate"]),
        "answerable accuracy": pct(p["abstention"][cond]["answerable_accuracy"])}
        for m, p in pm.items() for cond in ("A", "B")]), hide_index=True, width="stretch")

with st.container(key="glass-meta"):
    style.step("◆", "Metamorphic consistency", "same chart, different layout: answers should not change")
    if not any(p["metamorphic"] for p in pm.values()):
        st.caption("No metamorphic pairs scored yet.")
    else:
        st.dataframe(pd.DataFrame([{"model": m, "transform": k, "pairs": v["pairs"],
                                    "consistency": pct(v["consistency"]),
                                    "consistent & correct": v["consistent_correct"],
                                    "inconsistent": v["inconsistent"]}
                                   for m, p in pm.items() for k, v in p["metamorphic"].items()]),
                     hide_index=True, width="stretch")

with st.container(key="glass-pair"):
    style.step("◆", "Head-to-head", "paired comparison on tasks both models answered (exact McNemar test)")
    for name, cmp in (metrics.get("comparisons") or {}).items():
        a_, b_ = name.split(" vs ")
        st.markdown(f"**{name}**: {cmp['shared_tasks']} tasks answered by both. Only {a_} correct: "
                    f"{cmp.get(a_ + '_only_correct', 0)}; only {b_} correct: {cmp.get(b_ + '_only_correct', 0)}. "
                    f"Exact McNemar p = {cmp['mcnemar_p']:.3g}: {cmp['interpretation']}.")

with st.container(key="glass-tax"):
    style.step("◆", "Failure taxonomy", "how wrong answers are classified")
    st.bar_chart(pd.DataFrame({m: p["failure_categories"] for m, p in pm.items()}).fillna(0),
                 color=colors, stack=False, horizontal=True)
    st.page_link("views/failures.py", label="Inspect individual failures →")

style.footer()
