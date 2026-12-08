"""Validation explorer: the planted-defect experiment and every task's 4-layer validation log."""

import pandas as pd
import streamlit as st

import data
import style
from data import BENCH, RESULTS, img, pct

style.page_head("Validation explorer", "Proving the benchmark is right",
                "Every task passes four independent checks. To show the checks work, defects were planted on "
                "purpose. Here is what was caught, and by which layer.")

defects = data.defects()
if defects:
    with st.container(key="glass-defects"):
        style.step("◆", "Planted-defect experiment")
        dr, fr = defects["defect_detection_rate"], defects["false_rejection_rate"]
        c = st.columns(4)
        c[0].metric("Defects detected", f"{dr['k']}/{dr['n']}")
        c[1].metric("Rejected outright", f"{defects['defect_rejection_rate']['k']}/{defects['defect_rejection_rate']['n']}")
        c[2].metric("Clean tasks wrongly rejected", f"{fr['k']}/{fr['n']}")
        c[3].metric("Clean tasks flagged", f"{defects['false_flag_rate']['k']}/{defects['false_flag_rate']['n']}")
        st.caption(f"Detection {pct(dr)} · false rejection {pct(fr)} (95% Wilson intervals)")
        st.dataframe(pd.DataFrame([{"defect": k.replace("_", " "), "planted": v["n"], "rejected": v["rejected"],
                                    "flagged": v["flagged"], "missed": v["missed"], "by injection level": v["by_level"]}
                                   for k, v in defects["per_defect_type"].items()]), hide_index=True, width="stretch")

vlog = data.jl(RESULTS / "validation_log.jsonl")
if vlog:
    tasks = data.all_tasks()
    df = pd.DataFrame(vlog)
    with st.container(key="glass-log"):
        style.step("◆", "Browse validation logs")
        c1, c2, c3 = st.columns(3)
        g = c1.selectbox("Task set", ["(all)"] + sorted(df.group.unique()))
        s = c2.selectbox("Status", ["(all)", "PASS", "FLAGGED", "REJECTED"])
        d = c3.selectbox("Defect type", ["(all)"] + sorted(x for x in df.defect.dropna().unique()))
        q = df
        if g != "(all)":
            q = q[q.group == g]
        if s != "(all)":
            q = q[q.status == s]
        if d != "(all)":
            q = q[q.defect == d]
        st.caption(f"{len(q)} tasks")
        st.dataframe(q[["task_id", "group", "status", "defect", "injection_level"]], hide_index=True, height=230,
                     width="stretch")
    if len(q):
        with st.container(key="glass-task"):
            tid = st.selectbox("Inspect a task", q.task_id.tolist())
            t = tasks.get(tid)
            if t:
                a, b = st.columns(2)
                parent = tasks.get(t.get("parent_task_id") or "")
                if parent:
                    img(a, BENCH / parent["image_path"], caption=f"original ({parent['task_id']})")
                    img(b, BENCH / t["image_path"], caption=f"{t['group']} copy")
                else:
                    img(a, BENCH / t["image_path"])
                    b.html(f'<div class="vs-kv">Question</div><div class="vs-q">{t["question"]}</div>'
                           f'<div class="vs-kv">Answer key</div><div class="vs-answer">{t["expected_answer"]}</div>')
                if parent:
                    st.markdown(f"**Question:** {t['question']}  \n**Answer key:** `{t['expected_answer']}`")
                if t.get("defect_metadata"):
                    st.json(t["defect_metadata"])
                findings = [f for f in t["validation_log"] if f.get("check") != "summary"]
                if findings:
                    st.dataframe(pd.DataFrame(findings), hide_index=True, width="stretch")
                else:
                    st.success("All four layers consistent: no findings.")

style.footer()
