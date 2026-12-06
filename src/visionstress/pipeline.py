"""End-to-end pipeline stages (PRD §9): build -> validate -> defects -> perturb -> evaluate -> diagnose -> report."""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

from . import versions
from .abstention import build_abstention
from .defects.experiment import missed_examples, run_defect_experiment
from .generate import build_base_benchmark
from .metamorphic import build_metamorphic
from .perturb.engine import build_perturbed
from .schema import PASS, Task, load_tasks, read_jsonl, save_tasks, write_jsonl
from .validation.engine import validate_task

TASK_FILES = {"base": "tasks.jsonl", "abstention": "abstention.jsonl", "metamorphic": "metamorphic.jsonl",
              "perturbed": "perturbed.jsonl", "defects": "defects.jsonl"}


def load_config(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text())


def _validate_one(args):
    task_dict, root, use_ocr = args
    return validate_task(Task.from_dict(task_dict), Path(root), use_ocr=use_ocr).to_dict()


def validate_many(tasks: list[Task], root: Path, use_ocr: bool = True, workers: int | None = None) -> list[Task]:
    workers = workers or max(1, min(8, (os.cpu_count() or 2) - 1))
    if workers == 1 or len(tasks) < 8:
        return [validate_task(t, root, use_ocr=use_ocr) for t in tasks]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        done = list(ex.map(_validate_one, [(t.to_dict(), str(root), use_ocr) for t in tasks], chunksize=4))
    return [Task.from_dict(d) for d in done]


def _status_counts(ts: list[Task]) -> dict:
    return dict(Counter(t.validation_status for t in ts))


def tool_versions() -> dict:
    def ver(cmd):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            return (out.stdout or out.stderr).strip().splitlines()[0]
        except (OSError, subprocess.SubprocessError, IndexError):
            return None

    import click
    import cv2
    import matplotlib
    import networkx
    import numpy

    return {"python": platform.python_version(), "platform": platform.platform(),
            "click": click.__version__ if hasattr(click, "__version__") else "8.3.3",
            "matplotlib": matplotlib.__version__, "opencv": cv2.__version__, "numpy": numpy.__version__,
            "networkx": networkx.__version__, "graphviz": ver(["dot", "-V"]), "tesseract": ver(["tesseract", "--version"])}


def stage_build(cfg: dict, root: Path, results_dir: Path, workers: int | None = None, log=print) -> dict:
    root, results_dir = Path(root), Path(results_dir)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    seed = int(cfg["seed"])
    use_ocr = bool(cfg.get("validation", {}).get("use_ocr", True))
    timings = {}

    t0 = time.perf_counter()
    base = build_base_benchmark(root, seed, cfg["base"]["per_family"], cfg["base"]["difficulty_mix"], log=log)
    timings["generate_base_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    base = validate_many(base, root, use_ocr, workers)
    timings["validate_base_s"] = time.perf_counter() - t0
    log(f"[validate] base: {_status_counts(base)}")
    valid = [t for t in base if t.validation_status == PASS]

    t0 = time.perf_counter()
    abst = validate_many(build_abstention(root, seed, cfg["abstention"]["per_family"], log=log), root, use_ocr, workers)
    timings["abstention_s"] = time.perf_counter() - t0
    log(f"[validate] abstention: {_status_counts(abst)}")

    t0 = time.perf_counter()
    meta = build_metamorphic(valid, root, seed, cfg["metamorphic"]["per_family"],
                             cfg["metamorphic"]["transforms_per_task"], log=log)
    meta = validate_many(meta, root, use_ocr, workers)
    timings["metamorphic_s"] = time.perf_counter() - t0
    log(f"[validate] metamorphic: {_status_counts(meta)}")

    t0 = time.perf_counter()
    pert = build_perturbed(valid, root, seed, cfg["perturbation"]["per_family"], cfg["perturbation"].get("ops"), log=log)
    timings["perturbation_s"] = time.perf_counter() - t0
    log(f"[perturb] status: {_status_counts(pert)}")

    t0 = time.perf_counter()
    corrupted, summary = run_defect_experiment(valid, base, root, seed, cfg["defects"]["per_type"], use_ocr, log=log,
                                               validate_fn=lambda ts: validate_many(ts, root, use_ocr, workers))
    timings["defect_experiment_s"] = time.perf_counter() - t0
    dr = summary["defect_detection_rate"]
    log(f"[defects] detection {dr['k']}/{dr['n']}; false rejections {summary['false_rejection_rate']['k']}/"
        f"{summary['false_rejection_rate']['n']}")

    for name, ts in (("base", base), ("abstention", abst), ("metamorphic", meta), ("perturbed", pert),
                     ("defects", corrupted)):
        save_tasks(root / TASK_FILES[name], ts)

    n_total = len(base)
    manifest = {
        "benchmark_version": versions.BENCHMARK_VERSION, "generator_version": versions.GENERATOR_VERSION,
        "validator_version": versions.VALIDATOR_VERSION, "perturbation_version": versions.PERTURBATION_VERSION,
        "seed": seed, "config": cfg, "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "counts": {
            "base": _status_counts(base), "abstention": _status_counts(abst), "metamorphic": _status_counts(meta),
            "perturbed": _status_counts(pert), "defects": _status_counts(corrupted),
            "base_by_family": {f: _status_counts([t for t in base if t.image_type == f])
                               for f in ("bar", "line", "flowchart")},
            "base_by_category": dict(Counter(f"{t.image_type}:{t.task_category}" for t in valid)),
        },
        "timings_s": {k: round(v, 2) for k, v in timings.items()},
        "throughput": {
            "generation_tasks_per_s": round(n_total / timings["generate_base_s"], 2),
            "validation_tasks_per_s": round(n_total / timings["validate_base_s"], 2),
            "validation_workers": workers or max(1, min(8, (os.cpu_count() or 2) - 1)),
        },
        "tools": tool_versions(),
    }
    (root / "benchmark_manifest.json").write_text(json.dumps(manifest, indent=1, default=str))
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "defect_experiment.json").write_text(json.dumps(summary, indent=1))
    write_jsonl(results_dir / "defect_missed.jsonl", missed_examples(corrupted))
    write_jsonl(results_dir / "validation_log.jsonl", (
        {"task_id": t.task_id, "group": t.group, "status": t.validation_status,
         "defect": (t.defect_metadata or {}).get("defect_type"),
         "injection_level": (t.defect_metadata or {}).get("injection_level"),
         "findings": [f for f in t.validation_log if f["severity"] != "info"]}
        for t in base + abst + meta + pert + corrupted))
    return manifest


def load_benchmark(root: Path, groups=("base", "abstention", "metamorphic", "perturbed")) -> list[Task]:
    out = []
    for g in groups:
        out += load_tasks(Path(root) / TASK_FILES[g])
    return out


def load_records(path: Path) -> list[dict]:
    return list(read_jsonl(path))


def stage_eval(bench_root: Path, results_dir: Path, models_cfg: list[dict], offline: bool,
               only: list[str] | None = None, limit: int | None = None, cache_path: Path | None = None,
               log=print) -> dict:
    """Evaluate every PASS task with every configured model; writes records, metrics, failures and the run manifest."""
    from .diagnostics.metrics import compute_metrics, failure_catalogue
    from .eval.runner import run_evaluation
    from .models.cache import ResponseCache
    from .models.providers import build_adapter

    bench_root, results_dir = Path(bench_root), Path(results_dir)
    tasks = load_benchmark(bench_root)
    if limit:
        tasks = _limit(tasks, limit)
    cache = ResponseCache(cache_path or Path("data/cache/responses.jsonl"))
    adapters = []
    for c in models_cfg:
        if only and c["model_id"] not in only and c["provider"] not in only:
            continue
        if not offline and c["provider"] != "mock" and not os.environ.get(c.get("api_key_env", ""), "").strip():
            log(f"[eval] {c['provider']}/{c['model_id']}: {c['api_key_env']} not set -> cached responses only")
            c = {**c, "_offline": True}
        adapters.append((build_adapter(c), offline or c.get("_offline", False)))
    run_id = dt.datetime.now(dt.timezone.utc).strftime("run-%Y%m%dT%H%M%SZ")
    records = []
    for mode in (True, False):
        group = [a for a, off in adapters if off == mode]
        if group:
            records += run_evaluation(tasks, bench_root, group, cache, run_id, offline=mode, log=log)
    rec_dicts = [r.to_dict() for r in records]
    results_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(results_dir / "eval_records.jsonl", sorted(rec_dicts, key=lambda r: (r["model_id"], r["task_id"],
                                                                                   r["condition"])))
    scored = [r for r in rec_dicts if r["outcome"] not in ("missing",)]
    metrics = compute_metrics(tasks, scored)
    (results_dir / "metrics.json").write_text(json.dumps(metrics, indent=1, default=str))
    write_jsonl(results_dir / "failures.jsonl", failure_catalogue(tasks, scored))
    run_manifest = {
        "run_id": run_id, "mode": "offline (cached responses only)" if offline else "online (cache + live calls)",
        "benchmark_version": versions.BENCHMARK_VERSION, "prompt_version": versions.PROMPT_VERSION,
        "scoring_version": versions.SCORING_VERSION, "generator_version": versions.GENERATOR_VERSION,
        "models": [a.config() for a, _ in adapters], "n_tasks": len(tasks), "n_records": len(rec_dicts),
        "sources": dict(Counter(r["source"] for r in rec_dicts)),
        "outcomes": dict(Counter(r["outcome"] for r in rec_dicts)),
        "timestamp": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "cache_file": str(cache.path), "cached_responses": len(cache),
    }
    (results_dir / "run_manifest.json").write_text(json.dumps(run_manifest, indent=1))
    return run_manifest


def _limit(tasks: list[Task], limit: int) -> list[Task]:
    """Keep at most ``limit`` tasks per (group, image_type), plus every parent a kept task depends on."""
    keep, count = [], Counter()
    ids = set()
    for t in tasks:
        k = (t.group, t.image_type)
        if count[k] < limit:
            count[k] += 1
            keep.append(t)
            ids.add(t.task_id)
    tmap = {t.task_id: t for t in tasks}
    for t in list(keep):
        if t.parent_task_id and t.parent_task_id not in ids and t.parent_task_id in tmap:
            keep.append(tmap[t.parent_task_id])
            ids.add(t.parent_task_id)
    return keep


def stage_report(bench_root: Path, results_dir: Path, reports_dir: Path) -> Path:
    from .diagnostics.report import write_report

    def j(p):
        p = Path(p)
        return json.loads(p.read_text()) if p.is_file() else None

    return write_report(j(Path(results_dir) / "metrics.json") or {}, j(Path(results_dir) / "defect_experiment.json"),
                        j(Path(bench_root) / "benchmark_manifest.json"), j(Path(results_dir) / "run_manifest.json"),
                        Path(reports_dir))
