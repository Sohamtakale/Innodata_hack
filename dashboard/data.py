"""Committed pipeline outputs the dashboard reads (no model calls) and small formatting helpers."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "benchmark_v1"
RESULTS = ROOT / "data" / "results"
EVIDENCE = ROOT / "evidence"
HARBOR = ROOT / "harbor_tasks"
REPO_URL = "https://github.com/Sohamtakale/Innodata_hack"
SERIES = ["#0284C7", "#F59E0B"]  # model A / model B, fixed order
MIN_CELL = 10  # cells with fewer pairs are not interpreted (docs/FINDINGS.md, threats to validity)


@st.cache_data
def jl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


@st.cache_data
def js(path: Path):
    return json.loads(path.read_text()) if path.is_file() else None


@st.cache_data
def all_tasks() -> dict[str, dict]:
    out = {}
    for f in ("tasks", "abstention", "metamorphic", "perturbed", "defects"):
        for t in jl(BENCH / f"{f}.jsonl"):
            out[t["task_id"]] = t
    return out


def metrics() -> dict:
    return js(RESULTS / "metrics.json") or {}


def defects() -> dict | None:
    return js(RESULTS / "defect_experiment.json")


def bench_manifest() -> dict:
    return js(BENCH / "benchmark_manifest.json") or {}


def run_manifest() -> dict:
    return js(RESULTS / "run_manifest.json") or {}


def mutation() -> dict | None:
    return js(EVIDENCE / "mutation_results.json")


def harbor_summary() -> dict | None:
    return js(EVIDENCE / "harbor_validation" / "summary.json")


def harbor_index() -> dict | None:
    return js(HARBOR / "INDEX.json")


def partial_run_note() -> str | None:
    """A banner whenever the committed evaluation is incomplete; it disappears once every prompt has a response."""
    rm = run_manifest()
    src = rm.get("sources") or {}
    missing, total = src.get("missing", 0), rm.get("n_records", 0)
    if not missing or not total:
        return None
    cov = ", ".join(f"{m}: n={p['coverage']['scored']}" for m, p in metrics().get("per_model", {}).items())
    return (f"**Preliminary model results.** {total - missing} of {total} planned model responses collected so far "
            f"({cov}); the live run was stopped by free-tier API quotas. Confidence intervals are wide and "
            f"cells marked n/a are not sampled yet.")


def pct(d) -> str:
    if not d or d.get("rate") is None:
        return "n/a"
    lo, hi = d["ci95"]
    return f"{100 * d['rate']:.1f}%  [{100 * lo:.0f}-{100 * hi:.0f}]  n={d['n']}"


def img(col, path: Path, caption: str | None = None) -> None:
    if path.is_file():
        col.image(str(path), caption=caption)
    else:
        col.caption(f"(image not bundled in this deployment: {path.name})")


def headline() -> dict:
    """The landing page's numbers, read from committed results (never hard-coded)."""
    out: dict = {}
    base = bench_manifest().get("counts", {}).get("base", {})
    if base:
        out["validated"] = (base.get("PASS", 0), sum(base.values()))
    d = defects()
    if d:
        out["detected"] = (d["defect_detection_rate"]["k"], d["defect_detection_rate"]["n"])
        out["false_rej"] = (d["false_rejection_rate"]["k"], d["false_rejection_rate"]["n"])
    h = harbor_summary()
    if h:
        out["harbor"] = (h["as_expected"], h["runs"])
    m = mutation()
    if m:
        am = m["answer_mutation"]
        out["mutants"] = (am["killed"], am["non_equivalent_mutants"])
    per = metrics().get("per_model", {})
    if per:
        out["models"] = list(per)
        out["responses"] = sum(p["coverage"]["scored"] for p in per.values())
    return out
