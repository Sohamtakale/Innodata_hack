"""Planted-defect experiment (PRD F4 'Required experiment').

1. take the validated benchmark (valid tasks);
2. measure false rejections / flags on those valid tasks;
3. create controlled corrupted copies (N per defect type);
4. run the *same* validation engine on them;
5. record detected (REJECTED), flagged (FLAGGED) and missed (PASS) defects;
6. compute detection rates overall, per defect type and per injection level.
"""

from __future__ import annotations

import time
from collections import defaultdict
from pathlib import Path

from ..diagnostics.stats import wilson
from ..schema import FLAGGED, PASS, REJECTED, Task
from ..seeding import rng_for
from ..validation.engine import validate_task
from .injectors import DEFECT_TYPES, applicable, inject


def run_defect_experiment(valid_tasks: list[Task], all_clean_tasks: list[Task], root: Path, seed: int,
                          per_type: int = 20, use_ocr: bool = True, log=print,
                          validate_fn=None) -> tuple[list[Task], dict]:
    corrupted: list[Task] = []
    for d in DEFECT_TYPES:
        pool = [t for t in valid_tasks if applicable(d, t)]
        rng = rng_for(seed, "defect-pick", d)
        order = rng.permutation(len(pool))
        # spread across image families
        by_family = defaultdict(list)
        for i in order:
            by_family[pool[i].image_type].append(pool[i])
        picked = []
        while len(picked) < min(per_type, len(pool)):
            for fam in sorted(by_family):
                if by_family[fam] and len(picked) < per_type:
                    picked.append(by_family[fam].pop())
        for k, src in enumerate(picked):
            t = inject(d, src, root, rng_for(seed, "defect", d, src.task_id), k)
            corrupted.append(t)
        log(f"[defects] {d}: injected {len(picked)}")

    t0 = time.perf_counter()
    if validate_fn is not None:
        corrupted = validate_fn(corrupted)
    else:
        for t in corrupted:
            validate_task(t, root, use_ocr=use_ocr)
    val_secs = time.perf_counter() - t0

    # ---------------- metrics
    def rate(k, n):
        lo, hi = wilson(k, n)
        return {"k": k, "n": n, "rate": (k / n) if n else None, "ci95": [lo, hi]}

    per_type_rows = {}
    for d in DEFECT_TYPES:
        ts = [t for t in corrupted if t.defect_metadata["defect_type"] == d]
        rej = sum(t.validation_status == REJECTED for t in ts)
        flg = sum(t.validation_status == FLAGGED for t in ts)
        per_type_rows[d] = {
            "n": len(ts), "rejected": rej, "flagged": flg, "missed": len(ts) - rej - flg,
            "detection_rate": rate(rej + flg, len(ts)), "rejection_rate": rate(rej, len(ts)),
            "by_level": _by_level(ts),
            "firing_checks": _firing_checks(ts),
        }
    n = len(corrupted)
    rej = sum(t.validation_status == REJECTED for t in corrupted)
    flg = sum(t.validation_status == FLAGGED for t in corrupted)
    clean_n = len(all_clean_tasks)
    clean_rej = sum(t.validation_status == REJECTED for t in all_clean_tasks)
    clean_flag = sum(t.validation_status == FLAGGED for t in all_clean_tasks)
    summary = {
        "n_valid_tasks": clean_n,
        "n_injected_defects": n,
        "defect_detection_rate": rate(rej + flg, n),
        "defect_rejection_rate": rate(rej, n),
        "defects_flagged_only": flg,
        "defects_missed": n - rej - flg,
        "false_rejection_rate": rate(clean_rej, clean_n),
        "false_flag_rate": rate(clean_flag, clean_n),
        "per_defect_type": per_type_rows,
        "by_injection_level": _by_level(corrupted),
        "validation_seconds": round(val_secs, 2),
        "validation_throughput_tasks_per_s": round(n / val_secs, 3) if val_secs else None,
        "note": ("Detected = automated validator returned REJECTED or FLAGGED. No manual discoveries are "
                 "counted. FLAGGED is reported separately from REJECTED."),
    }
    return corrupted, summary


def _by_level(ts: list[Task]) -> dict:
    out = {}
    for lvl in ("spec", "render", "pixel"):
        sub = [t for t in ts if t.defect_metadata["injection_level"] == lvl]
        if not sub:
            continue
        rej = sum(t.validation_status == REJECTED for t in sub)
        flg = sum(t.validation_status == FLAGGED for t in sub)
        out[lvl] = {"n": len(sub), "rejected": rej, "flagged": flg, "missed": len(sub) - rej - flg}
    return out


def _firing_checks(ts: list[Task]) -> dict:
    c: dict[str, int] = defaultdict(int)
    for t in ts:
        for f in t.validation_log:
            if f["severity"] in ("reject", "flag"):
                c[f"L{f['layer']}:{f['check']}:{f['severity']}"] += 1
    return dict(sorted(c.items(), key=lambda kv: -kv[1]))


def missed_examples(corrupted: list[Task]) -> list[dict]:
    return [{"task_id": t.task_id, **t.defect_metadata, "status": t.validation_status}
            for t in corrupted if t.validation_status == PASS]
