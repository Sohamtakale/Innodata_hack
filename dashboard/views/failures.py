"""Failure explorer: every wrong model answer with its image, question, raw response and failure category."""

import pandas as pd
import streamlit as st

import data
import style
from data import BENCH, RESULTS, img

style.page_head("Failure explorer", "Where the models went wrong",
                "Filter the failures, then open one to see the image, the question, the expected answer and the "
                "model's exact response.")
note = data.partial_run_note()
if note:
    st.warning(note)

fails = data.jl(RESULTS / "failures.jsonl")
if not fails:
    st.info("No failures recorded yet.")
    st.stop()

df = pd.DataFrame(fails)
with st.container(key="glass-filters"):
    c1, c2, c3, c4 = st.columns(4)
    fm = c1.multiselect("Model", sorted(df.model_id.unique()))
    fg = c2.multiselect("Task group", sorted(df.group.unique()))
    ft = c3.multiselect("Image type", sorted(df.image_type.unique()))
    fc = c4.multiselect("Failure category", sorted(df.failure_category.dropna().unique()))
    q = df
    for col, sel in (("model_id", fm), ("group", fg), ("image_type", ft), ("failure_category", fc)):
        if sel:
            q = q[q[col].isin(sel)]
    st.caption(f"{len(q)} failures")
    shown = q[["task_id", "model_id", "condition", "group", "task_category", "failure_category",
               "expected_answer", "model_answer"]].astype({"expected_answer": str, "model_answer": str})
    st.dataframe(shown, hide_index=True, width="stretch", height=250)

if len(q):
    with st.container(key="glass-inspect"):
        flow_first = next((k for k, i in enumerate(q.index) if q.loc[i, "image_type"] == "flowchart"), 0)
        pick = st.selectbox("Inspect a failure", q.index, index=flow_first,
                            format_func=lambda i, q=q: f"{q.loc[i, 'task_id']}  ·  {q.loc[i, 'model_id']}  ·  "
                                                       f"condition {q.loc[i, 'condition']}")
        r = q.loc[pick]
        a, b = st.columns([1.2, 1])
        if r["original_image_path"]:
            img(a, BENCH / r["original_image_path"], caption="original")
            img(a, BENCH / r["image_path"], caption=f"transformed: {r['transformations']}")
        else:
            img(a, BENCH / r["image_path"])
        b.html(f'<div class="vs-kv">Question</div><div class="vs-q">{r["question"]}</div>')
        e, m = b.columns(2)
        e.html(f'<div class="vs-kv">Expected</div><div class="vs-answer" style="color:#6EE7B7">'
               f'{r["expected_answer"] if r["expected_answer"] is not None else "no answer"}</div>'
               f'<div class="vs-kv" style="margin-top:.3rem">{r["answerability"]}</div>')
        m.html(f'<div class="vs-kv">Model said</div><div class="vs-answer" style="color:#FDA4AF">{r["model_answer"]}</div>'
               f'<div class="vs-kv" style="margin-top:.3rem">status {r["model_status"]}</div>')
        b.markdown(f"**Failure category:** `{r['failure_category']}` · **model:** `{r['model_id']}`")
        b.code(r["raw_response"] or "", language="json")

style.footer()
