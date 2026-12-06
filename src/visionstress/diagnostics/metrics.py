"""Diagnostic evaluation engine (PRD F9, §8). Individual metrics, never one composite score."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict

from ..eval.normalize import answers_match, parse_list, parse_number
from ..schema import (A_NONE, ANSWERABLE, G_ABSTENTION, G_BASE, G_METAMORPHIC, G_PERTURBED, UNANSWERABLE,
                      EvalRecord, Task)
from .stats import mcnemar_exact, paired_bootstrap_diff, wilson

SCORED = {"correct", "wrong", "false_abstention", "correct_abstention", "hallucination"}


def _prop(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": [lo, hi]}


def _acc(recs: list[dict]) -> dict:
    s = [r for r in recs if r["outcome"] in SCORED]
    return _prop(sum(bool(r["correct"]) for r in s), len(s))


def compute_metrics(tasks: list[Task], records: list[EvalRecord | dict]) -> dict:
    tmap = {t.task_id: t for t in tasks}
    recs = [r.to_dict() if hasattr(r, "to_dict") else r for r in records]
    models = sorted({r["model_id"] for r in recs})
    out: dict = {"models": models, "per_model": {}, "comparisons": {}}
    idx = {(r["model_id"], r["task_id"], r["condition"]): r for r in recs}

    for m in models:
        mr = [r for r in recs if r["model_id"] == m]
        a = [r for r in mr if r["condition"] == "A"]
        base = [r for r in a if tmap[r["task_id"]].group == G_BASE]
        pm: dict = {"provider": mr[0]["provider"] if mr else None}
        pm["coverage"] = {
            "records": len(mr), "scored": sum(r["outcome"] in SCORED for r in mr),
            "api_errors": sum(r["outcome"] == "error" for r in mr),
            "missing_offline": sum(r["outcome"] == "missing" for r in mr),
            "sources": dict(Counter(r["source"] for r in mr)),
        }
        # ---------------- task accuracy (answerable base tasks)
        pm["task_accuracy"] = _acc(base)
        pm["accuracy_by_image_type"] = {k: _acc([r for r in base if tmap[r["task_id"]].image_type == k])
                                        for k in ("bar", "line", "flowchart")}
        pm["accuracy_by_category"] = _by(base, tmap, lambda t: f"{t.image_type}:{t.task_category}")
        pm["accuracy_by_difficulty"] = _by(base, tmap, lambda t: t.difficulty.get("level", "?"))
        pm["accuracy_by_value_labels"] = _by(
            [r for r in base if tmap[r["task_id"]].image_type != "flowchart"], tmap,
            lambda t: "value labels shown" if t.difficulty.get("value_labels") else "no value labels")
        pm["false_abstention_rate_base"] = _prop(sum(r["outcome"] == "false_abstention" for r in base),
                                                 sum(r["outcome"] in SCORED for r in base))
        pm["format_error_rate"] = _prop(sum(r.get("failure_category") == "format_error" for r in a),
                                        sum(r["outcome"] in SCORED for r in a))

        # ---------------- robustness retention (matched pairs)
        rob = {}
        pert = [r for r in a if tmap[r["task_id"]].group == G_PERTURBED]
        by_type = defaultdict(list)
        for r in pert:
            t = tmap[r["task_id"]]
            parent = idx.get((m, t.parent_task_id, "A"))
            if parent and parent["outcome"] in SCORED and r["outcome"] in SCORED:
                by_type[t.transformations[0]["type"]].append((int(bool(parent["correct"])), int(bool(r["correct"]))))
        all_pairs = [p for v in by_type.values() for p in v]
        for k, pairs in sorted(by_type.items()) + [("ALL", all_pairs)]:
            o = [p[0] for p in pairs]
            q = [p[1] for p in pairs]
            acc_o, acc_p = (sum(o) / len(o)) if o else None, (sum(q) / len(q)) if q else None
            b = sum(1 for x, y in pairs if x == 1 and y == 0)
            c = sum(1 for x, y in pairs if x == 0 and y == 1)
            rob[k] = {"pairs": len(pairs), "acc_original": _r(acc_o), "acc_perturbed": _r(acc_p),
                      "retention": _r(acc_p / acc_o) if acc_o else None,
                      "paired_diff": paired_bootstrap_diff(o, q, seed=7),
                      "broken_by_perturbation": b, "fixed_by_perturbation": c,
                      "mcnemar_p": mcnemar_exact(b, c)}
        pm["robustness"] = rob

        # ---------------- abstention (both prompting conditions, reported separately)
        ab = {}
        for cond in ("A", "B"):
            rs = [r for r in mr if r["condition"] == cond and tmap[r["task_id"]].group == G_ABSTENTION]
            un = [r for r in rs if tmap[r["task_id"]].answerability == UNANSWERABLE and r["outcome"] in SCORED]
            an = [r for r in rs if tmap[r["task_id"]].answerability == ANSWERABLE and r["outcome"] in SCORED]
            ab[cond] = {
                "abstention_accuracy": _prop(sum(r["outcome"] == "correct_abstention" for r in un), len(un)),
                "hallucination_rate": _prop(sum(r["outcome"] == "hallucination" for r in un), len(un)),
                "false_abstention_rate": _prop(sum(r["outcome"] == "false_abstention" for r in an), len(an)),
                "answerable_accuracy": _prop(sum(bool(r["correct"]) for r in an), len(an)),
                "by_unanswerable_type": {
                    k: _prop(sum(r["outcome"] == "correct_abstention" for r in un
                                 if tmap[r["task_id"]].task_category == k),
                             sum(1 for r in un if tmap[r["task_id"]].task_category == k))
                    for k in sorted({tmap[r["task_id"]].task_category for r in un})},
            }
        pm["abstention"] = ab

        # ---------------- metamorphic consistency
        meta = defaultdict(lambda: {"pairs": 0, "consistent": 0, "consistent_correct": 0, "consistent_wrong": 0,
                                    "inconsistent": 0})
        for r in a:
            t = tmap[r["task_id"]]
            if t.group != G_METAMORPHIC:
                continue
            parent = idx.get((m, t.parent_task_id, "A"))
            if not parent or parent["outcome"] not in SCORED or r["outcome"] not in SCORED:
                continue
            tr = t.metamorphic["transform"]
            for key in (tr, "ALL"):
                d = meta[key]
                d["pairs"] += 1
                same = _same_answer(t, parent, r)
                if t.metamorphic["relation"] == "identical_answer":
                    ok = same
                else:
                    ok = True
                if ok:
                    d["consistent"] += 1
                    if bool(parent["correct"]) and bool(r["correct"]):
                        d["consistent_correct"] += 1
                    else:
                        d["consistent_wrong"] += 1
                else:
                    d["inconsistent"] += 1
        pm["metamorphic"] = {k: {**v, "consistency": _prop(v["consistent"], v["pairs"])} for k, v in sorted(meta.items())}

        # ---------------- failure taxonomy + latency
        fails = [r for r in a if r.get("failure_category")]
        pm["failure_categories"] = dict(Counter(r["failure_category"] for r in fails).most_common())
        lat = [r["latency_ms"] for r in mr if r.get("latency_ms") and r["source"] == "live"]
        lat = lat or [r["latency_ms"] for r in mr if r.get("latency_ms")]
        pm["latency_ms"] = {"n": len(lat), "median": _r(statistics.median(lat)) if lat else None,
                            "p90": _r(sorted(lat)[int(0.9 * (len(lat) - 1))]) if lat else None,
                            "note": "measured at original live call time (cached responses keep their latency)"}
        out["per_model"][m] = pm

    # ---------------- pairwise model comparison on identical base tasks
    for i, m1 in enumerate(models):
        for m2 in models[i + 1:]:
            pairs = []
            for t in tasks:
                if t.group != G_BASE:
                    continue
                r1, r2 = idx.get((m1, t.task_id, "A")), idx.get((m2, t.task_id, "A"))
                if r1 and r2 and r1["outcome"] in SCORED and r2["outcome"] in SCORED:
                    pairs.append((int(bool(r1["correct"])), int(bool(r2["correct"]))))
            b = sum(1 for x, y in pairs if x == 1 and y == 0)
            c = sum(1 for x, y in pairs if x == 0 and y == 1)
            out["comparisons"][f"{m1} vs {m2}"] = {
                "shared_tasks": len(pairs), f"{m1}_only_correct": b, f"{m2}_only_correct": c,
                "accuracy_diff": paired_bootstrap_diff([p[0] for p in pairs], [p[1] for p in pairs], seed=11),
                "mcnemar_p": mcnemar_exact(b, c),
                "interpretation": ("difference is statistically significant at 0.05" if mcnemar_exact(b, c) < 0.05
                                   else "difference is NOT statistically significant at 0.05"),
            }
    return out


def _by(recs, tmap, keyfn) -> dict:
    groups = defaultdict(list)
    for r in recs:
        groups[keyfn(tmap[r["task_id"]])].append(r)
    return {k: _acc(v) for k, v in sorted(groups.items())}


def _same_answer(t: Task, r1: dict, r2: dict) -> bool:
    """Do two responses agree (within the task's tolerance)? Abstention agrees only with abstention."""
    s1, s2 = r1["parsed_status"], r2["parsed_status"]
    if s1 != s2:
        return False
    if s1 != "ANSWERED" or t.answer_type == A_NONE:
        return True
    a1 = r1["parsed_answer"]
    if t.answer_type == "number":
        a1 = parse_number(a1)
        if a1 is None:
            return False
    elif t.answer_type == "list":
        a1 = parse_list(a1)
    try:
        return answers_match(a1, r2["parsed_answer"], t.answer_type, t.tolerance)
    except (TypeError, ValueError):
        return False


def _r(x):
    return round(x, 4) if isinstance(x, float) else x


def failure_catalogue(tasks: list[Task], records: list[dict]) -> list[dict]:
    """Evidence for every failure (PRD F9 'Diagnostic output')."""
    tmap = {t.task_id: t for t in tasks}
    rows = []
    for r in records:
        if r["outcome"] not in ("wrong", "false_abstention", "hallucination"):
            continue
        t = tmap[r["task_id"]]
        parent = tmap.get(t.parent_task_id) if t.parent_task_id else None
        rows.append({
            "task_id": t.task_id, "model_id": r["model_id"], "condition": r["condition"], "group": t.group,
            "image_type": t.image_type, "task_category": t.task_category, "difficulty": t.difficulty.get("level"),
            "image_path": t.image_path, "original_image_path": parent.image_path if parent else None,
            "question": t.question, "expected_answer": t.expected_answer, "answerability": t.answerability,
            "model_answer": r["parsed_answer"], "model_status": r["parsed_status"], "raw_response": r["raw_response"],
            "transformations": t.transformations, "failure_category": r["failure_category"], "outcome": r["outcome"],
            "source": r["source"],
        })
    return rows
