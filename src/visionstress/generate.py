"""Benchmark builder: spec -> render -> question -> programmatic answer (PRD F1, §9 steps 1-5)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .generators.charts import make_bar_spec, make_line_spec, render_bar, render_line
from .generators.flowchart import make_flow_spec, render_flow
from .questions import CATEGORIES, QUESTION_FNS
from .schema import G_BASE, Task
from .seeding import derive_seed, rng_for

SPEC_FNS = {"bar": make_bar_spec, "line": make_line_spec, "flowchart": make_flow_spec}
CALC_STEPS = {
    "value_extraction": 1, "max_min": 2, "comparison": 3, "difference": 4, "percentage_change": 4, "ranking": 3,
    "trend_period": 3, "peak_detection": 2, "series_comparison": 2, "rate_of_change": 3, "trend_reasoning": 3,
    "next_step": 1, "decision_branch": 2, "connectivity": 3, "path_trace": 4, "structural": 2, "predecessor": 1,
}


def render_spec(spec: dict, root: Path, stem: str, opts: dict | None = None) -> tuple[str, dict]:
    """Render ``spec`` into ``root``; returns (relative image path, relative render artifacts)."""
    img = Path("images") / f"{stem}.png"
    man = Path("artifacts") / f"{stem}.manifest.json"
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "artifacts").mkdir(parents=True, exist_ok=True)
    arts = {"manifest": str(man)}
    if spec["chart"] == "bar":
        render_bar(spec, root / img, root / man, opts)
    elif spec["chart"] == "line":
        render_line(spec, root / img, root / man, opts)
    else:
        svg = Path("artifacts") / f"{stem}.svg"
        render_flow(spec, root / img, root / svg, root / man, opts)
        arts["svg"] = str(svg)
    return str(img), arts


def difficulty_meta(spec: dict, category: str) -> dict:
    level = spec["difficulty_level"]
    if spec["chart"] == "bar":
        d = {"n_categories": len(spec["categories"]), "value_labels": spec["show_value_labels"]}
    elif spec["chart"] == "line":
        d = {"n_points": len(spec["periods"]), "n_series": len(spec["series"]),
             "value_labels": spec["show_value_labels"]}
    else:
        d = {"n_nodes": len(spec["nodes"]), "n_edges": len(spec["edges"]),
             "n_decisions": sum(n["kind"] == "decision" for n in spec["nodes"])}
    return {"level": level, "calc_steps": CALC_STEPS.get(category, 1), **d}


def build_base_benchmark(root: Path, seed: int, per_family: dict[str, int], difficulty_mix: dict[str, float],
                         log=print) -> list[Task]:
    tasks: list[Task] = []
    levels = list(difficulty_mix)
    weights = [difficulty_mix[k] for k in levels]
    for family, n in per_family.items():
        counts: Counter = Counter()
        produced, attempt = 0, 0
        while produced < n and attempt < n * 5:
            key = (family, attempt)
            rng = rng_for(seed, "spec", *key)
            level = str(rng.choice(levels, p=weights))
            spec = SPEC_FNS[family](rng, level)
            qrng = rng_for(seed, "question", *key)
            cands = QUESTION_FNS[family](spec, qrng)
            available = [c for c in CATEGORIES[family] if cands.get(c)]
            attempt += 1
            if not available:
                continue
            # balance categories: choose the least-covered available category
            cat = min(available, key=lambda c: (counts[c], CATEGORIES[family].index(c)))
            qa = cands[cat][int(qrng.integers(len(cands[cat])))]
            counts[cat] += 1
            tid = f"{family}-{produced:04d}"
            img, arts = render_spec(spec, root, tid)
            tasks.append(Task(
                task_id=tid,
                image_type=family,
                task_category=cat,
                question=qa["question"],
                expected_answer=qa["expected_answer"],
                answer_type=qa["answer_type"],
                ground_truth={"spec": spec, "qspec": qa["qspec"]},
                image_path=img,
                render_artifacts=arts,
                tolerance=qa["tolerance"],
                difficulty=difficulty_meta(spec, cat),
                seed=derive_seed(seed, "spec", *key),
                group=G_BASE,
                question_refs=qa["question_refs"],
            ))
            produced += 1
        log(f"[generate] {family}: {produced} tasks; categories={dict(counts)}")
    return tasks
