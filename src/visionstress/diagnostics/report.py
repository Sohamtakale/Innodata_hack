"""Evidence-backed report: Markdown + figures generated from metrics.json (no AI-written summaries)."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# reference categorical palette (fixed order, never cycled) + neutral text inks
SERIES = ["#257de0", "#f47230", "#00b894", "#6a4ce2"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
STATUS = {"rejected": "#257de0", "flagged": "#f2a600", "missed": "#ec4647"}


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, color=TEXT)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=TEXT2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def _ci(d):
    lo, hi = d.get("ci95", [None, None])
    if lo is None:
        return "n/a"
    return f"{_pct(d['rate'])} [{_pct(lo)}, {_pct(hi)}] (n={d['n']})"


def _short(m):
    return m.split("/")[-1]


def _grouped_barh(ax, labels, models, getter, title, xlabel="accuracy"):
    y = np.arange(len(labels))
    h = 0.8 / max(1, len(models))
    for i, m in enumerate(models):
        vals, errs = [], [[], []]
        for lab in labels:
            d = getter(m, lab) or {}
            r = d.get("rate")
            vals.append(r if r is not None else 0)
            lo, hi = d.get("ci95", [None, None])
            errs[0].append((r - lo) if (r is not None and lo is not None) else 0)
            errs[1].append((hi - r) if (r is not None and hi is not None) else 0)
        ax.barh(y + i * h - 0.4 + h / 2, vals, height=h * 0.9, color=SERIES[i % len(SERIES)], label=_short(m),
                xerr=errs, error_kw={"elinewidth": 0.8, "ecolor": TEXT2, "capsize": 2})
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.05)
    ax.set_xlabel(xlabel, color=TEXT2, fontsize=9)
    _style(ax, title)
    if len(models) >= 2:
        ax.legend(frameon=False, fontsize=9, loc="lower right")


def make_figures(metrics: dict, defect: dict | None, out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    figs = []
    models = metrics.get("models", [])
    pm = metrics.get("per_model", {})
    if models:
        cats = sorted({k for m in models for k in pm[m]["accuracy_by_category"]})
        fig, ax = plt.subplots(figsize=(8, 0.32 * len(cats) * max(1, len(models)) + 1.5), dpi=130)
        _grouped_barh(ax, cats, models, lambda m, c: pm[m]["accuracy_by_category"].get(c),
                      "Accuracy by image type and task category (95% Wilson CI)")
        fig.tight_layout()
        fig.savefig(out_dir / "accuracy_by_category.png")
        plt.close(fig)
        figs.append("accuracy_by_category.png")

        perts = sorted({k for m in models for k in pm[m]["robustness"] if k != "ALL"})
        if perts:
            fig, ax = plt.subplots(figsize=(8, 0.4 * len(perts) * max(1, len(models)) + 1.5), dpi=130)
            _grouped_barh(ax, perts, models, lambda m, p: {"rate": pm[m]["robustness"].get(p, {}).get("retention")},
                          "Robustness retention = accuracy(perturbed) / accuracy(original), matched pairs",
                          xlabel="retention (1.0 = no degradation)")
            ax.axvline(1.0, color=TEXT2, linewidth=0.8, linestyle=":")
            ax.set_xlim(0, 1.3)
            fig.tight_layout()
            fig.savefig(out_dir / "robustness_retention.png")
            plt.close(fig)
            figs.append("robustness_retention.png")

        labels = ["A: halluc. rate", "B: halluc. rate", "A: false abstention", "B: false abstention"]
        getters = {"A: halluc. rate": ("A", "hallucination_rate"), "B: halluc. rate": ("B", "hallucination_rate"),
                   "A: false abstention": ("A", "false_abstention_rate"),
                   "B: false abstention": ("B", "false_abstention_rate")}
        fig, ax = plt.subplots(figsize=(8, 3.2), dpi=130)
        _grouped_barh(ax, labels, models, lambda m, k: pm[m]["abstention"][getters[k][0]][getters[k][1]],
                      "Uncertainty handling: A = explicit CANNOT_DETERMINE option, B = no option", xlabel="rate")
        fig.tight_layout()
        fig.savefig(out_dir / "abstention.png")
        plt.close(fig)
        figs.append("abstention.png")

        trs = sorted({k for m in models for k in pm[m]["metamorphic"]})
        if trs:
            fig, ax = plt.subplots(figsize=(8, 0.4 * len(trs) * max(1, len(models)) + 1.5), dpi=130)
            _grouped_barh(ax, trs, models, lambda m, t: pm[m]["metamorphic"].get(t, {}).get("consistency"),
                          "Metamorphic consistency (answer unchanged under presentation-only transforms)",
                          xlabel="consistency")
            fig.tight_layout()
            fig.savefig(out_dir / "metamorphic.png")
            plt.close(fig)
            figs.append("metamorphic.png")

    if defect:
        rows = defect["per_defect_type"]
        names = list(rows)
        fig, ax = plt.subplots(figsize=(8, 3.6), dpi=130)
        left = np.zeros(len(names))
        for key in ("rejected", "flagged", "missed"):
            vals = np.array([rows[n][key] / rows[n]["n"] if rows[n]["n"] else 0 for n in names])
            ax.barh(names, vals, left=left, color=STATUS[key], label=key, height=0.6, edgecolor="white",
                    linewidth=1)
            left += vals
        ax.invert_yaxis()
        ax.set_xlim(0, 1.0)
        ax.set_xlabel("share of injected defects", color=TEXT2, fontsize=9)
        _style(ax, "Planted-defect detection by defect type")
        ax.legend(frameon=False, fontsize=9, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.38))
        fig.tight_layout()
        fig.savefig(out_dir / "defect_detection.png")
        plt.close(fig)
        figs.append("defect_detection.png")
    return figs


def write_report(metrics: dict, defect: dict | None, bench_manifest: dict | None, run_manifest: dict | None,
                 out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    figs = make_figures(metrics, defect, out_dir / "figures")
    L = ["# VisionStress evaluation report", ""]
    L.append("_Generated automatically from `data/results/metrics.json`, `data/results/defect_experiment.json` "
             "and `data/benchmark_v1/benchmark_manifest.json`. Every number below is computed by code; no "
             "AI-written summaries._")
    L.append("")
    if run_manifest:
        L += ["## Run", "", f"- run id: `{run_manifest.get('run_id')}`",
              f"- mode: **{run_manifest.get('mode')}**; prompt `{run_manifest.get('prompt_version')}`, scoring "
              f"`{run_manifest.get('scoring_version')}`, benchmark `{run_manifest.get('benchmark_version')}`",
              f"- response sources: `{run_manifest.get('sources')}`", ""]
    if bench_manifest:
        c = bench_manifest["counts"]
        L += ["## Benchmark", "",
              "| set | status counts |", "|---|---|"]
        for k in ("base", "abstention", "metamorphic", "perturbed", "defects"):
            L.append(f"| {k} | {c.get(k)} |")
        th = bench_manifest.get("throughput", {})
        L += ["", f"Generation throughput: **{th.get('generation_tasks_per_s')} tasks/s**; validation throughput: "
                  f"**{th.get('validation_tasks_per_s')} tasks/s** ({th.get('validation_workers')} workers, OCR on).",
              ""]
    if defect:
        L += ["## Benchmark self-validation: planted-defect experiment", "",
              f"- Defect detection rate (REJECTED or FLAGGED): **{_ci(defect['defect_detection_rate'])}**",
              f"- Defect rejection rate (REJECTED only): {_ci(defect['defect_rejection_rate'])}",
              f"- False rejection rate on valid tasks: **{_ci(defect['false_rejection_rate'])}**",
              f"- False flag rate on valid tasks: {_ci(defect['false_flag_rate'])}", "",
              "| defect type | n | rejected | flagged | missed | by injection level |", "|---|---|---|---|---|---|"]
        for d, r in defect["per_defect_type"].items():
            lv = "; ".join(f"{k}: {v['rejected']}R/{v['flagged']}F/{v['missed']}M" for k, v in r["by_level"].items())
            L.append(f"| {d} | {r['n']} | {r['rejected']} | {r['flagged']} | {r['missed']} | {lv} |")
        L += ["", "![defects](figures/defect_detection.png)", ""]
    pm = metrics.get("per_model", {})
    if pm:
        L += ["## Model results", ""]
        L += ["| metric | " + " | ".join(_short(m) for m in metrics["models"]) + " |",
              "|---|" + "---|" * len(metrics["models"])]

        def row(name, fn):
            L.append(f"| {name} | " + " | ".join(fn(pm[m]) for m in metrics["models"]) + " |")

        row("task accuracy (base, cond. A)", lambda p: _ci(p["task_accuracy"]))
        for f in ("bar", "line", "flowchart"):
            row(f"  {f}", lambda p, f=f: _ci(p["accuracy_by_image_type"][f]))
        row("robustness retention (all perturbations)",
            lambda p: str(p["robustness"].get("ALL", {}).get("retention")))
        row("paired accuracy change under perturbation", lambda p: str(p["robustness"].get("ALL", {}).get("paired_diff")))
        for cond in ("A", "B"):
            row(f"abstention accuracy (cond. {cond})", lambda p, c=cond: _ci(p["abstention"][c]["abstention_accuracy"]))
            row(f"hallucination rate (cond. {cond})", lambda p, c=cond: _ci(p["abstention"][c]["hallucination_rate"]))
            row(f"false abstention rate (cond. {cond})", lambda p, c=cond: _ci(p["abstention"][c]["false_abstention_rate"]))
        row("metamorphic consistency (all)", lambda p: _ci(p["metamorphic"].get("ALL", {}).get("consistency", {})))
        row("format error rate", lambda p: _ci(p["format_error_rate"]))
        row("median latency (ms)", lambda p: str(p["latency_ms"]["median"]))
        L.append("")
        for cmp, d in metrics.get("comparisons", {}).items():
            L.append(f"**{cmp}** on {d['shared_tasks']} shared base tasks: accuracy difference "
                     f"{d['accuracy_diff']['diff']} (95% CI {d['accuracy_diff']['ci95']}), exact McNemar p = "
                     f"{d['mcnemar_p']} - {d['interpretation']}.")
        L.append("")
        for f in figs:
            if f != "defect_detection.png":
                L.append(f"![{f}](figures/{f})")
        L.append("")
        L += ["## Robustness by perturbation", ""]
        for m in metrics["models"]:
            L += [f"### {_short(m)}", "", "| perturbation | pairs | acc original | acc perturbed | retention | "
                  "broken / fixed | McNemar p |", "|---|---|---|---|---|---|---|"]
            for k, v in pm[m]["robustness"].items():
                L.append(f"| {k} | {v['pairs']} | {v['acc_original']} | {v['acc_perturbed']} | {v['retention']} | "
                         f"{v['broken_by_perturbation']} / {v['fixed_by_perturbation']} | {v['mcnemar_p']} |")
            L.append("")
        L += ["## Failure taxonomy (condition A)", ""]
        for m in metrics["models"]:
            L.append(f"- **{_short(m)}**: " + ", ".join(f"{k} ({v})" for k, v in pm[m]["failure_categories"].items()))
        L.append("")
    L += ["## Reading these numbers", "",
          "- Confidence intervals are 95% Wilson intervals; paired differences use a percentile bootstrap.",
          "- Small differences whose CI includes 0 (or McNemar p >= 0.05) are not treated as findings.",
          "- Robustness pairs only include perturbed tasks whose answer-critical labels passed the "
          "information-preservation check.", ""]
    out = out_dir / "report.md"
    out.write_text("\n".join(L))
    return out
