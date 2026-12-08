"""VisionStress diagnostic dashboard (PRD F11): reads committed artifacts only; makes no model calls."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

import tryit

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark_v1"
RESULTS = ROOT / "data" / "results"
EVIDENCE = ROOT / "evidence"
HARBOR = ROOT / "harbor_tasks"
SERIES = ["#257de0", "#f47230"]
MIN_CELL = 10  # cells with fewer pairs are not interpreted (docs/FINDINGS.md, threats to validity)

st.set_page_config(page_title="VisionStress", layout="wide")


@st.cache_data
def jl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


@st.cache_data
def js(path: Path):
    return json.loads(path.read_text()) if path.is_file() else None


tasks = {}
for f in ("tasks", "abstention", "metamorphic", "perturbed", "defects"):
    for t in jl(BENCH / f"{f}.jsonl"):
        tasks[t["task_id"]] = t
records = jl(RESULTS / "eval_records.jsonl")
metrics = js(RESULTS / "metrics.json") or {}
defects = js(RESULTS / "defect_experiment.json")
bman = js(BENCH / "benchmark_manifest.json") or {}
runman = js(RESULTS / "run_manifest.json") or {}
mutation = js(EVIDENCE / "mutation_results.json")
harbor_summary = js(EVIDENCE / "harbor_validation" / "summary.json")

st.title("VisionStress")
st.caption("Automated visual benchmark generation & diagnostic evaluation for multimodal AI - charts & flowcharts. "
           "**Try it live** runs the pipeline on demand; every other tab reads committed pipeline outputs. "
           f"[Source code]({tryit.REPO_URL})")

def partial_run_note() -> str | None:
    """A banner whenever the committed evaluation is incomplete; it disappears once every prompt has a response."""
    src = runman.get("sources") or {}
    missing, total = src.get("missing", 0), runman.get("n_records", 0)
    if not missing or not total:
        return None
    cov = ", ".join(f"{m}: n={p['coverage']['scored']}" for m, p in metrics.get("per_model", {}).items())
    return (f"**Preliminary model results.** {total - missing} of {total} planned model responses collected so far "
            f"({cov}); the live run was stopped by free-tier API quotas. Confidence intervals are wide and "
            f"cells marked n/a are not sampled yet.")


tab_try, tab_over, tab_models, tab_fail, tab_val, tab_harbor = st.tabs(
    ["▶ Try it live", "Overview", "Model comparison", "Failure explorer", "Validation explorer", "Harbor tasks"])

with tab_try:
    tryit.render()


def img(col, path: Path, caption: str | None = None) -> None:
    if path.is_file():
        col.image(str(path), caption=caption)
    else:
        col.caption(f"(image not bundled in this deployment: {path.name})")


def pct(d):
    if not d or d.get("rate") is None:
        return "n/a"
    lo, hi = d["ci95"]
    return f"{100 * d['rate']:.1f}%  [{100 * lo:.0f}-{100 * hi:.0f}]  n={d['n']}"


# ------------------------------------------------------------------ overview
with tab_over:
    c = bman.get("counts", {})
    base = c.get("base", {})
    n_gen = sum(base.values()) if base else 0
    cols = st.columns(5)
    cols[0].metric("Generated base tasks", n_gen)
    cols[1].metric("Validated (PASS)", base.get("PASS", 0))
    cols[2].metric("Validation rejection rate", f"{100 * base.get('REJECTED', 0) / n_gen:.1f}%" if n_gen else "n/a")
    if defects:
        cols[3].metric("Planted-defect detection", f"{100 * defects['defect_detection_rate']['rate']:.1f}%",
                       help=f"{defects['defect_detection_rate']['k']}/{defects['defect_detection_rate']['n']}")
        cols[4].metric("False rejection rate", f"{100 * defects['false_rejection_rate']['rate']:.1f}%",
                       help=f"{defects['false_rejection_rate']['k']}/{defects['false_rejection_rate']['n']}")
    st.subheader("Benchmark composition")
    st.dataframe(pd.DataFrame({k: v for k, v in c.items() if isinstance(v, dict) and k in
                               ("base", "abstention", "metamorphic", "perturbed", "defects")}).T.fillna(0).astype(int))
    pm = metrics.get("per_model", {})
    if pm:
        if partial_run_note():
            st.warning(partial_run_note())
        st.subheader("Headline metrics per model (condition A unless stated)")
        rows = []
        for m, p in pm.items():
            rows.append({"model": m, "task accuracy": pct(p["task_accuracy"]),
                         "robustness retention": p["robustness"].get("ALL", {}).get("retention"),
                         "abstention acc (A)": pct(p["abstention"]["A"]["abstention_accuracy"]),
                         "hallucination (A)": pct(p["abstention"]["A"]["hallucination_rate"]),
                         "hallucination (B)": pct(p["abstention"]["B"]["hallucination_rate"]),
                         "metamorphic consistency": pct(p["metamorphic"].get("ALL", {}).get("consistency"))})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if bman.get("throughput"):
        st.caption(f"Throughput: {bman['throughput']}")

# ------------------------------------------------------------------ model comparison
with tab_models:
    pm = metrics.get("per_model", {})
    if not pm:
        st.warning("No evaluation results yet (run `vstress eval`).")
    else:
        if partial_run_note():
            st.warning(partial_run_note())
        def frame(key):
            data = {}
            for m, p in pm.items():
                for k, v in p[key].items():
                    data.setdefault(k, {})[m] = v.get("rate") if isinstance(v, dict) else v
            return pd.DataFrame(data).T

        def ci_table(key):
            """Same cells as the chart, with k/n and the 95% Wilson interval, so small samples are visible."""
            rows = {}
            for m, p in pm.items():
                for k, v in p[key].items():
                    rows.setdefault(k, {})[m] = pct(v) if v.get("n") else "not sampled yet"
            return pd.DataFrame(rows).T.fillna("not sampled yet")

        st.subheader("Accuracy by visual format")
        st.bar_chart(frame("accuracy_by_image_type"), color=SERIES[:len(pm)], stack=False, horizontal=True)
        with st.expander("Sample sizes and 95% confidence intervals", expanded=bool(partial_run_note())):
            st.dataframe(ci_table("accuracy_by_image_type"), width="stretch")
        st.subheader("Accuracy by task category")
        st.bar_chart(frame("accuracy_by_category"), color=SERIES[:len(pm)], stack=False, horizontal=True, height=600)
        with st.expander("Sample sizes and 95% confidence intervals", expanded=bool(partial_run_note())):
            st.dataframe(ci_table("accuracy_by_category"), width="stretch")
        st.subheader("Robustness: accuracy retained under each perturbation (matched pairs)")
        rob = {m: {k: v["retention"] for k, v in p["robustness"].items() if (v.get("pairs") or 0) >= MIN_CELL}
               for m, p in pm.items()}
        if any(rob.values()):
            st.bar_chart(pd.DataFrame(rob), color=SERIES[:len(pm)], stack=False, horizontal=True)
        else:
            st.caption(f"No perturbation has {MIN_CELL}+ matched pairs yet, so retention is not charted "
                       f"(cells under {MIN_CELL} are not interpreted). Raw counts below.")
        st.dataframe(pd.DataFrame([{"model": m, "perturbation": k, **{x: v[x] for x in (
            "pairs", "acc_original", "acc_perturbed", "retention", "broken_by_perturbation", "fixed_by_perturbation",
            "mcnemar_p")}} for m, p in pm.items() for k, v in p["robustness"].items()]), hide_index=True)
        st.subheader("Abstention: explicit option (A) vs none (B)")
        ab = []
        for m, p in pm.items():
            for cond in ("A", "B"):
                a = p["abstention"][cond]
                ab.append({"model": m, "condition": cond, "abstention accuracy": pct(a["abstention_accuracy"]),
                           "hallucination rate": pct(a["hallucination_rate"]),
                           "false abstention rate": pct(a["false_abstention_rate"]),
                           "answerable accuracy": pct(a["answerable_accuracy"])})
        st.dataframe(pd.DataFrame(ab), hide_index=True)
        st.subheader("Metamorphic consistency by transform")
        if not any(p["metamorphic"] for p in pm.values()):
            st.caption("No metamorphic pairs scored yet.")
        else:
            st.dataframe(pd.DataFrame([{"model": m, "transform": k, "pairs": v["pairs"],
                                        "consistency": pct(v["consistency"]),
                                        "consistent & correct": v["consistent_correct"],
                                        "inconsistent": v["inconsistent"]}
                                       for m, p in pm.items() for k, v in p["metamorphic"].items()]),
                         hide_index=True)
        st.subheader("Pairwise comparison (shared base tasks)")
        for name, c in (metrics.get("comparisons") or {}).items():
            a_, b_ = name.split(" vs ")
            st.markdown(f"**{name}**: {c['shared_tasks']} tasks answered by both. Only {a_} correct: "
                        f"{c.get(a_ + '_only_correct', 0)}; only {b_} correct: {c.get(b_ + '_only_correct', 0)}. "
                        f"Exact McNemar p = {c['mcnemar_p']:.3g}: {c['interpretation']}.")
        with st.expander("raw comparison JSON"):
            st.json(metrics.get("comparisons", {}))
        st.subheader("Failure taxonomy")
        st.bar_chart(pd.DataFrame({m: p["failure_categories"] for m, p in pm.items()}).fillna(0),
                     color=SERIES[:len(pm)], stack=False, horizontal=True)

# ------------------------------------------------------------------ failure explorer
with tab_fail:
    fails = jl(RESULTS / "failures.jsonl")
    if partial_run_note():
        st.warning(partial_run_note())
    if not fails:
        st.warning("No failures recorded yet.")
    else:
        df = pd.DataFrame(fails)
        c1, c2, c3, c4 = st.columns(4)
        fm = c1.multiselect("model", sorted(df.model_id.unique()))
        fg = c2.multiselect("group", sorted(df.group.unique()))
        ft = c3.multiselect("image type", sorted(df.image_type.unique()))
        fc = c4.multiselect("failure category", sorted(df.failure_category.dropna().unique()))
        q = df
        for col, sel in (("model_id", fm), ("group", fg), ("image_type", ft), ("failure_category", fc)):
            if sel:
                q = q[q[col].isin(sel)]
        st.caption(f"{len(q)} failures")
        shown = q[["task_id", "model_id", "condition", "group", "task_category", "failure_category",
                   "expected_answer", "model_answer"]].astype({"expected_answer": str, "model_answer": str})
        st.dataframe(shown, hide_index=True, width="stretch", height=260)
        if len(q):
            pick = st.selectbox("inspect", q.index, format_func=lambda i, q=q: f"{q.loc[i, 'task_id']} | {q.loc[i, 'model_id']}")
            r = q.loc[pick]
            a, b = st.columns(2)
            if r["original_image_path"]:
                img(a, BENCH / r["original_image_path"], caption="original")
                img(b, BENCH / r["image_path"], caption=f"transformed: {r['transformations']}")
            else:
                img(a, BENCH / r["image_path"])
            b.markdown(f"**Question:** {r['question']}")
            b.markdown(f"**Expected:** `{r['expected_answer']}` ({r['answerability']})")
            b.markdown(f"**Model answer:** `{r['model_answer']}` - status `{r['model_status']}`")
            b.markdown(f"**Failure category:** `{r['failure_category']}`")
            b.code(r["raw_response"] or "", language="json")

# ------------------------------------------------------------------ validation explorer
with tab_val:
    if defects:
        st.subheader("Planted-defect experiment")
        st.markdown(f"Detection **{pct(defects['defect_detection_rate'])}**, rejection "
                    f"{pct(defects['defect_rejection_rate'])}, false rejection on valid tasks "
                    f"**{pct(defects['false_rejection_rate'])}**, false flags {pct(defects['false_flag_rate'])}.")
        st.dataframe(pd.DataFrame([{"defect": k, "n": v["n"], "rejected": v["rejected"], "flagged": v["flagged"],
                                    "missed": v["missed"], "by level": v["by_level"]}
                                   for k, v in defects["per_defect_type"].items()]), hide_index=True)
    vlog = jl(RESULTS / "validation_log.jsonl")
    if vlog:
        df = pd.DataFrame(vlog)
        c1, c2, c3 = st.columns(3)
        g = c1.selectbox("set", ["(all)"] + sorted(df.group.unique()))
        s = c2.selectbox("status", ["(all)", "PASS", "FLAGGED", "REJECTED"])
        d = c3.selectbox("defect type", ["(all)"] + sorted(x for x in df.defect.dropna().unique()))
        q = df
        if g != "(all)":
            q = q[q.group == g]
        if s != "(all)":
            q = q[q.status == s]
        if d != "(all)":
            q = q[q.defect == d]
        st.caption(f"{len(q)} tasks")
        st.dataframe(q[["task_id", "group", "status", "defect", "injection_level"]], hide_index=True, height=240)
        if len(q):
            tid = st.selectbox("inspect task", q.task_id.tolist())
            t = tasks.get(tid)
            if t:
                a, b = st.columns(2)
                parent = tasks.get(t.get("parent_task_id") or "")
                if parent:
                    img(a, BENCH / parent["image_path"], caption=f"original ({parent['task_id']})")
                    img(b, BENCH / t["image_path"], caption=f"{t['group']} copy")
                else:
                    img(a, BENCH / t["image_path"])
                st.markdown(f"**Question:** {t['question']}  \n**Expected:** `{t['expected_answer']}`")
                if t.get("defect_metadata"):
                    st.json(t["defect_metadata"])
                st.json([f for f in t["validation_log"]])

# ------------------------------------------------------------------ harbor
with tab_harbor:
    idx = js(HARBOR / "INDEX.json")
    if idx:
        br = idx["base_repo"]
        st.markdown(f"Base repository **{br['name']}** @ `{br['tag']}` - base_commit `{br['base_commit']}`; "
                    f"{idx['pass_to_pass_tests']} pass_to_pass regression tests per task.")
        st.dataframe(pd.DataFrame(idx["tasks"]), hide_index=True, width="stretch")
    if harbor_summary:
        st.subheader("Harbor validation matrix (nop -> 0.0, oracle -> 1.0)")
        st.markdown(f"{harbor_summary['as_expected']}/{harbor_summary['runs']} runs as expected; "
                    f"null rewards: {harbor_summary['null_rewards']}; lint findings: "
                    f"{len(harbor_summary['lint_findings'] or [])}")
        st.dataframe(pd.DataFrame(harbor_summary["rows"]), hide_index=True)
    if mutation:
        st.subheader("Mutation testing")
        am, rm = mutation["answer_mutation"], mutation["repository_mutation"]
        st.markdown(f"Answer mutants killed: **{am['killed']}/{am['non_equivalent_mutants']}** (score "
                    f"{am['mutation_score']}); equivalent answers + oracle accepted: {am['accepted']}/"
                    f"{am['equivalent_mutants_and_oracle']}. Repository mutants detected by pass_to_pass tests: "
                    f"**{rm['detected']}/{rm['mutants']}**.")
        st.dataframe(pd.DataFrame(rm["rows"]), hide_index=True)
