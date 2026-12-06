"""`vstress` command-line interface, built on the pinned pallets/click checkout (8.3.3)."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import click

from . import versions

DEFAULT_CONFIG = "configs/benchmark_v1.yaml"
DEFAULT_MODELS = "configs/models.yaml"
RESULTS = Path("data/results")
REPORTS = Path("data/reports")
CACHE = Path("data/cache/responses.jsonl")
HARBOR_OUT = Path("harbor_tasks")
EVIDENCE = Path("evidence")


def _load_env() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:  # pragma: no cover
        pass


def _log(msg: str) -> None:
    click.echo(f"{time.strftime('%H:%M:%S')} {msg}")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(versions.BENCHMARK_VERSION, prog_name="VisionStress")
def main():
    """VisionStress: generate, validate, stress and diagnose multimodal chart/diagram reasoning."""
    _load_env()


@main.command()
@click.option("--config", "config_path", default=DEFAULT_CONFIG, show_default=True, type=click.Path(exists=True))
@click.option("--out", default=None, help="Benchmark output dir (default: from config).")
@click.option("--workers", default=None, type=int, help="Parallel validation workers.")
def build(config_path, out, workers):
    """Generate the benchmark, validate it (4 layers), build perturbation/abstention/metamorphic sets and run the
    planted-defect experiment."""
    from .pipeline import load_config, stage_build

    cfg = load_config(config_path)
    root = Path(out or cfg["output_dir"])
    man = stage_build(cfg, root, RESULTS, workers=workers, log=_log)
    _log(f"benchmark written to {root}: {json.dumps(man['counts']['base'])}")


@main.command(name="eval")
@click.option("--offline/--online", default=None,
              help="Offline = cached responses only. Default: online if any API key is set, else offline.")
@click.option("--models", "models_path", default=DEFAULT_MODELS, show_default=True, type=click.Path(exists=True))
@click.option("--only", multiple=True, help="Restrict to a provider or model id (repeatable).")
@click.option("--limit", type=int, default=None, help="Max tasks per (group, image type) - for quick runs.")
@click.option("--bench", default="data/benchmark_v1", show_default=True)
@click.option("--mock", is_flag=True, help="Use the deterministic mock model (pipeline smoke test only).")
def eval_cmd(offline, models_path, only, limit, bench, mock):
    """Evaluate configured models on every validated task; writes records, metrics and the failure catalogue."""
    import yaml

    from .pipeline import stage_eval

    models = yaml.safe_load(Path(models_path).read_text())["models"]
    if mock:
        models = [{"provider": "mock", "model_id": "mock-oracle-noisy"}]
    if offline is None:
        offline = not any(os.environ.get(m.get("api_key_env", ""), "").strip() for m in models) and not mock
    out = RESULTS if not mock else Path("data/results_mock")
    cache = CACHE if not mock else Path("data/results_mock/mock_cache.jsonl")
    man = stage_eval(Path(bench), out, models, offline=offline, only=list(only) or None, limit=limit,
                     cache_path=cache, log=_log)
    _log(f"evaluation finished: {man['outcomes']} (sources: {man['sources']})")


@main.command()
@click.option("--bench", default="data/benchmark_v1", show_default=True)
@click.option("--results", default=str(RESULTS), show_default=True)
@click.option("--out", default=str(REPORTS), show_default=True)
def report(bench, results, out):
    """Write data/reports/report.md + figures from the saved metrics (no model calls)."""
    from .pipeline import stage_report

    p = stage_report(Path(bench), Path(results), Path(out))
    _log(f"report written: {p}")


@main.command(name="export-harbor")
@click.option("--bench", default="data/benchmark_v1", show_default=True)
@click.option("--out", default=str(HARBOR_OUT), show_default=True)
@click.option("--per-category", default=1, show_default=True, help="Tasks per (image type, category).")
@click.option("--unanswerable", default=3, show_default=True, help="Unanswerable tasks to include.")
@click.option("--all", "export_all", is_flag=True, help="Export every PASS task instead of a sample.")
@click.option("--click-dir", default="third_party/click", show_default=True)
def export_harbor(bench, out, per_category, unanswerable, export_all, click_dir):
    """Export validated tasks as Harbor v0.25 task packages pinned to pallets/click @ base_commit."""
    from .harbor_export.exporter import collect_pass_to_pass, export_task, load_base_repo, select_for_export
    from .pipeline import load_benchmark

    base = load_base_repo()
    tasks = load_benchmark(Path(bench), groups=("base", "abstention"))
    chosen = [t for t in tasks if t.validation_status == "PASS"] if export_all else \
        select_for_export(tasks, per_category, unanswerable)
    p2p = collect_pass_to_pass(Path(click_dir), sys.executable)
    out_p = Path(out)
    if out_p.exists():
        shutil.rmtree(out_p)
    out_p.mkdir(parents=True)
    for t in chosen:
        export_task(t, Path(bench), out_p, base, p2p)
    index = [{"package": f"vs-{t.task_id}".lower(), "task_id": t.task_id, "image_type": t.image_type,
              "task_category": t.task_category, "answerability": t.answerability, "question": t.question}
             for t in chosen]
    (out_p / "INDEX.json").write_text(json.dumps({"base_repo": base, "pass_to_pass_tests": len(p2p),
                                                  "tasks": index}, indent=1))
    _log(f"exported {len(chosen)} Harbor task packages to {out_p} (pass_to_pass: {len(p2p)} click tests)")


@main.command()
@click.option("--packages", default=str(HARBOR_OUT), show_default=True)
@click.option("--bench", default="data/benchmark_v1", show_default=True)
@click.option("--click-dir", default="third_party/click", show_default=True)
@click.option("--out", default=str(EVIDENCE / "mutation_results.json"), show_default=True)
def mutate(packages, bench, click_dir, out):
    """Mutation-test the exported Harbor packages (answer mutants + click repository mutants)."""
    from .harbor_export.exporter import P2P_FILES
    from .harbor_export.mutation import run_answer_mutation, run_repo_mutation
    from .pipeline import load_benchmark

    pk = sorted(p for p in Path(packages).iterdir() if (p / "task.toml").is_file())
    labels = {}
    for t in load_benchmark(Path(bench), groups=("base", "abstention")):
        s = t.ground_truth["spec"]
        labels[t.task_id] = (s.get("categories") or s.get("periods") or [n["label"] for n in s.get("nodes", [])])
    ans = run_answer_mutation(pk, labels, log=_log)
    repo = run_repo_mutation(Path(click_dir), P2P_FILES, log=_log)
    res = {"answer_mutation": ans, "repository_mutation": repo}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(res, indent=1))
    _log(f"answer mutation score {ans['mutation_score']} ({ans['killed']}/{ans['non_equivalent_mutants']} killed; "
         f"{ans['accepted']}/{ans['equivalent_mutants_and_oracle']} equivalent+oracle accepted); repository mutants "
         f"detected {repo['detected']}/{repo['mutants']} (baseline green: {repo['baseline_green']})")


@main.command()
@click.option("--models", "models_path", default=DEFAULT_MODELS, show_default=True, type=click.Path(exists=True))
def models(models_path):
    """Show configured models, whether their API keys are set, and (if set) whether the model id is available."""
    import yaml

    from .models.providers import build_adapter

    for c in yaml.safe_load(Path(models_path).read_text())["models"]:
        has_key = bool(os.environ.get(c["api_key_env"], "").strip())
        line = f"{c['provider']:7s} {c['model_id']:45s} key {'set' if has_key else 'MISSING'}"
        if has_key:
            try:
                avail = build_adapter(c).list_models()
                line += "  available" if c["model_id"] in avail else f"  NOT in provider list ({len(avail)} models)"
            except Exception as exc:  # noqa: BLE001 - report any provider failure
                line += f"  (could not list models: {exc})"
        click.echo(line)


@main.command()
@click.option("--config", "config_path", default=DEFAULT_CONFIG, show_default=True)
@click.option("--bench", default="data/benchmark_v1", show_default=True)
@click.option("--quick", is_flag=True, help="Regenerate only the base set at reduced size (fast check).")
def reproduce(config_path, bench, quick):
    """Judge-facing reproducibility check (no API keys needed):
    1) regenerate the benchmark from the saved config + seed and diff it against the committed one;
    2) re-score the committed benchmark from the committed response cache and diff metrics."""
    from .generate import build_base_benchmark
    from .pipeline import load_config, stage_eval, stage_report
    from .schema import load_tasks

    cfg = load_config(config_path)
    committed = {t.task_id: t for t in load_tasks(Path(bench) / "tasks.jsonl")}
    with tempfile.TemporaryDirectory() as tmp:
        per_family = {k: (5 if quick else v) for k, v in cfg["base"]["per_family"].items()}
        regen = build_base_benchmark(Path(tmp), int(cfg["seed"]), per_family, cfg["base"]["difficulty_mix"],
                                     log=_log)
    fields = ("task_category", "question", "expected_answer", "answer_type", "ground_truth", "tolerance", "seed")
    diffs = [t.task_id for t in regen if t.task_id not in committed or any(
        json.dumps(getattr(t, f), sort_keys=True) != json.dumps(getattr(committed[t.task_id], f), sort_keys=True)
        for f in fields)]
    _log(f"[reproduce] regenerated {len(regen)} base tasks; specification/question/answer mismatches: {len(diffs)}"
         + (f" e.g. {diffs[:5]}" if diffs else " (identical)"))
    import yaml

    models_cfg = yaml.safe_load(Path(DEFAULT_MODELS).read_text())["models"]
    old = json.loads((RESULTS / "metrics.json").read_text()) if (RESULTS / "metrics.json").is_file() else None
    with tempfile.TemporaryDirectory() as tmp:
        stage_eval(Path(bench), Path(tmp), models_cfg, offline=True, cache_path=CACHE, log=_log)
        new = json.loads((Path(tmp) / "metrics.json").read_text())
        stage_report(Path(bench), Path(tmp), Path(tmp) / "report")
    if old is None:
        _log("[reproduce] no committed metrics.json to compare against")
    else:
        same = json.dumps(old["per_model"], sort_keys=True) == json.dumps(new["per_model"], sort_keys=True)
        _log(f"[reproduce] offline re-scoring from cache reproduces committed metrics: {same}")
    sys.exit(1 if diffs else 0)


@main.command()
@click.argument("task_id")
@click.option("--bench", default="data/benchmark_v1", show_default=True)
def inspect(task_id, bench):
    """Print one task (any group) with its validation log."""
    from .pipeline import TASK_FILES
    from .schema import read_jsonl

    for f in TASK_FILES.values():
        for d in read_jsonl(Path(bench) / f):
            if d["task_id"] == task_id:
                click.echo(json.dumps(d, indent=1))
                return
    raise click.ClickException(f"task {task_id!r} not found")


@main.command(name="all")
@click.option("--config", "config_path", default=DEFAULT_CONFIG, show_default=True)
@click.option("--offline/--online", default=None)
@click.pass_context
def all_cmd(ctx, config_path, offline):
    """build -> export-harbor -> mutate -> eval -> report."""
    ctx.invoke(build, config_path=config_path)
    ctx.invoke(export_harbor)
    ctx.invoke(mutate)
    ctx.invoke(eval_cmd, offline=offline)
    ctx.invoke(report)


if __name__ == "__main__":
    main()
