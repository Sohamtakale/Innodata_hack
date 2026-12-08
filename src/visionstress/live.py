"""Interactive single-task pipeline for the dashboard's "Try it live" tab.

These are thin wrappers that run the *same* pipeline code used to build benchmark v1 on one task at a time:
generate -> validate -> plant a defect -> perturb / metamorphic transform -> score an answer. No model API is called.
"""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Any

from .defects.injectors import DEFECT_TYPES, EXPECTED_DETECTION, applicable, inject
from .eval.scoring import parse_response, score
from .generate import SPEC_FNS, difficulty_meta, render_spec
from .metamorphic import TRANSFORMS, expected_relation, make_pair
from .perturb.engine import information_check
from .perturb.ops import PERTURBATIONS, apply
from .questions import CATEGORIES, QUESTION_FNS
from .schema import ANSWERABLE, FLAGGED, G_BASE, G_PERTURBED, PASS, REJECTED, Task
from .seeding import derive_seed, rng_for
from .validation import ocr
from .validation.engine import layer1_spec, layer3_qa, validate_task
from .versions import PERTURBATION_VERSION

FAMILIES = ("bar", "line", "flowchart")
DIFFICULTIES = ("easy", "medium", "hard")
LAYER_NAMES = {
    1: "L1 Spec & answer re-derivation",
    2: "L2 Render artifacts (manifest / SVG)",
    3: "L3 Question & answer checks",
    4: "L4 Pixels (OCR + OpenCV)",
}

__all__ = ["FAMILIES", "DIFFICULTIES", "CATEGORIES", "DEFECT_TYPES", "PERTURBATIONS", "TRANSFORMS",
           "EXPECTED_DETECTION", "LAYER_NAMES", "generate_one", "validate", "applicable_defects", "plant",
           "perturb", "metamorphic", "score_answer", "summarise_findings", "ocr_available"]


def ocr_available() -> bool:
    return ocr.available()


def generate_one(root: Path, family: str, difficulty: str, seed: int, category: str | None = None,
                 max_tries: int = 25) -> Task:
    """Spec -> render -> question -> programmatic answer, exactly as ``build_base_benchmark`` does for one task.

    If the requested category has no candidate question for this spec, the next attempt index is tried
    (deterministically), so the same (family, difficulty, seed, category) always yields the same task.
    """
    if family not in SPEC_FNS:
        raise ValueError(f"unknown chart type {family!r}")
    if category and category not in CATEGORIES[family]:
        raise ValueError(f"category {category!r} does not exist for {family}")
    for attempt in range(max_tries):
        key = ("live", family, difficulty, attempt)
        rng = rng_for(seed, "spec", *key)
        spec = SPEC_FNS[family](rng, difficulty)
        qrng = rng_for(seed, "question", *key)
        cands = QUESTION_FNS[family](spec, qrng)
        available = [c for c in CATEGORIES[family] if cands.get(c)]
        if not available or (category and category not in available):
            continue
        cat = category or available[int(qrng.integers(len(available)))]
        qa = cands[cat][int(qrng.integers(len(cands[cat])))]
        tid = f"live-{family}-{seed}-{attempt}"
        img, arts = render_spec(spec, root, tid)
        return Task(
            task_id=tid, image_type=family, task_category=cat, question=qa["question"],
            expected_answer=qa["expected_answer"], answer_type=qa["answer_type"],
            ground_truth={"spec": spec, "qspec": qa["qspec"]}, image_path=img, render_artifacts=arts,
            tolerance=qa["tolerance"], difficulty=difficulty_meta(spec, cat),
            seed=derive_seed(seed, "spec", *key), group=G_BASE, question_refs=qa["question_refs"])
    raise ValueError(f"no {category or 'question'} found for {family}/{difficulty} with seed {seed}; "
                     f"try another seed")


def validate(task: Task, root: Path) -> tuple[Task, float]:
    """Run the 4-layer validator; returns the task and the elapsed seconds."""
    t0 = time.perf_counter()
    validate_task(task, root, use_ocr=ocr.available())
    return task, time.perf_counter() - t0


def applicable_defects(task: Task) -> list[str]:
    return [d for d in DEFECT_TYPES if applicable(d, task)]


def plant(task: Task, root: Path, defect: str, seed: int) -> Task:
    """Inject one planted defect into a copy of ``task`` and validate the corrupted copy."""
    if not applicable(defect, task):
        raise ValueError(f"{defect} does not apply to this task")
    rng = rng_for(seed, "live-defect", task.task_id, defect)
    bad = inject(defect, task, root, rng, idx=seed)
    validate_task(bad, root, use_ocr=ocr.available())
    return bad


def perturb(task: Task, root: Path, op: str, seed: int) -> Task:
    """Apply one perturbation; the answer is unchanged by construction, answerability is re-checked."""
    if op not in PERTURBATIONS:
        raise ValueError(f"unknown perturbation {op!r}")
    prng = rng_for(seed, "perturb", task.task_id, op)
    tid = f"{task.task_id}__p-{op}"
    rel = Path("images") / "perturbed" / f"{tid}.png"
    params = apply(op, root / task.image_path, root / rel, prng, root / task.render_artifacts.get("manifest", ""))
    t = Task.from_dict(copy.deepcopy(task.to_dict()))
    t.task_id, t.group, t.parent_task_id, t.image_path = tid, G_PERTURBED, task.task_id, str(rel)
    info = information_check(task, root, op, params, root / rel)
    t.transformations = [{"type": op, "params": params, "version": PERTURBATION_VERSION,
                          "information_check": info}]
    findings = layer1_spec(t) + layer3_qa(t)
    if info.get("checked") and not info["information_preserved"]:
        findings.append({"layer": 3, "check": "information_loss_suspected", "severity": "flag",
                         "message": f"answer-critical labels illegible after {op}: {info['lost_after']}"})
    t.validation_log = findings
    t.validation_status = FLAGGED if any(f["severity"] in ("flag", "reject") for f in findings) else PASS
    return t


def metamorphic(task: Task, root: Path, transform: str, seed: int) -> Task:
    """Apply one layout transform with a declared expected relation, then validate the variant."""
    if transform not in TRANSFORMS[task.image_type]:
        raise ValueError(f"{transform} is not a transform for {task.image_type}")
    rng = rng_for(seed, "meta", task.task_id, transform)
    pair = make_pair(task, transform, root, rng)
    validate_task(pair, root, use_ocr=ocr.available())
    pair.metamorphic["no_op"] = (root / pair.image_path).read_bytes() == (root / task.image_path).read_bytes()
    return pair


def _as_response(answer: str) -> str:
    """Wrap a typed answer in the JSON response format models are asked for (pass JSON through)."""
    text = (answer or "").strip()
    if text.startswith("{"):
        return text
    if text.upper().replace(" ", "_") in ("CANNOT_DETERMINE", "CANNOT_BE_DETERMINED"):
        return json.dumps({"status": "CANNOT_DETERMINE", "answer": None})
    val: Any = text
    if text.startswith("["):
        try:
            val = json.loads(text)
        except ValueError:
            pass
    return json.dumps({"status": "ANSWERED", "answer": val})


def score_answer(task: Task, answer: str) -> dict:
    """Score a human's typed answer with the deterministic scorer used for every model response."""
    parsed, status = parse_response(_as_response(answer), "A")
    correct, outcome, failure = score(task, parsed, status)
    return {"parsed_answer": parsed, "parsed_status": status, "correct": bool(correct), "outcome": outcome,
            "failure_category": failure, "expected_answer": task.expected_answer,
            "tolerance": task.tolerance, "answerable": task.answerability == ANSWERABLE}


def summarise_findings(task: Task) -> list[dict]:
    """One row per validation layer: worst severity and the checks that fired."""
    rank = {"info": 0, "flag": 1, "reject": 2}
    rows = []
    for layer, name in LAYER_NAMES.items():
        fs = [f for f in task.validation_log if f.get("layer") == layer and f.get("check") != "summary"]
        worst = max((f["severity"] for f in fs), key=lambda s: rank.get(s, 0), default=None)
        verdict = {None: "passed", "info": "passed", "flag": FLAGGED, "reject": REJECTED}[worst]
        rows.append({"layer": name, "result": verdict,
                     "details": "; ".join(f"{f['check']}: {f['message']}" for f in fs if f["severity"] != "info")
                     or "all checks consistent"})
    return rows
