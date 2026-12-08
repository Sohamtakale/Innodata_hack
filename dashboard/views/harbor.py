"""Harbor packaging on the mandated base repository: index, nop/oracle matrix, mutation testing."""

import pandas as pd
import streamlit as st

import data
import style

style.page_head("Harbor tasks", "Packaged for Harbor v0.25 on pallets/click",
                "Every validated visual task is exported as a Harbor task package that builds the mandated base "
                "repository at a pinned commit. Its own regression suite gates the reward.")

idx, summ, mut = data.harbor_index(), data.harbor_summary(), data.mutation()

if summ or mut:
    with st.container(key="glass-hmetrics"):
        c = st.columns(4)
        if summ:
            c[0].metric("Runs as expected", f"{summ['as_expected']}/{summ['runs']}")
            c[1].metric("harbor lint findings", len(summ["lint_findings"] or []))
        if mut:
            am, rm = mut["answer_mutation"], mut["repository_mutation"]
            c[2].metric("Wrong answers killed", f"{am['killed']}/{am['non_equivalent_mutants']}")
            c[3].metric("Repo mutants detected", f"{rm['detected']}/{rm['mutants']}")

if idx:
    with st.container(key="glass-index"):
        br = idx["base_repo"]
        style.step("◆", "Exported packages",
                   f"base repository <b>{br['name']}</b> @ <code>{br['tag']}</code> · base_commit "
                   f"<code>{br['base_commit']}</code> · {idx['pass_to_pass_tests']} pass_to_pass regression tests "
                   f"per task")
        st.dataframe(pd.DataFrame(idx["tasks"]), hide_index=True, width="stretch")

if summ:
    with st.container(key="glass-matrix"):
        style.step("◆", "Validation matrix", "real <code>harbor run</code>: nop agent must score 0.0, oracle 1.0")
        st.dataframe(pd.DataFrame(summ["rows"]), hide_index=True, width="stretch", height=320)

if mut:
    with st.container(key="glass-mutation"):
        am, rm = mut["answer_mutation"], mut["repository_mutation"]
        style.step("◆", "Mutation testing", "do the task's tests separate right answers from wrong ones?")
        st.markdown(f"Answer mutants killed: **{am['killed']}/{am['non_equivalent_mutants']}** (score "
                    f"{am['mutation_score']}). Equivalent answers and the oracle accepted: **{am['accepted']}/"
                    f"{am['equivalent_mutants_and_oracle']}**. Mutants of the click source detected by the "
                    f"pass_to_pass tests: **{rm['detected']}/{rm['mutants']}**.")
        st.dataframe(pd.DataFrame(rm["rows"]), hide_index=True, width="stretch")

style.footer()
