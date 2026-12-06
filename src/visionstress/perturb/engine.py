"""Perturbed-task builder (PRD F5 'Experimental design').

For every selected task and perturbation:
1. the original task is preserved;
2. a transformed copy is generated with recorded type + parameters;
3. the underlying spec is untouched (ground truth unchanged by construction);
4. answerability is re-evaluated: an *information-preservation* check OCRs the
   answer-critical labels (question references, label answers) on the
   geometrically re-aligned perturbed image. If labels that were legible in the
   original become illegible, the pair is FLAGGED 'information_loss_suspected'
   and excluded from robustness scoring (it is still kept for inspection);
5. the transformed task is scored independently and compared pairwise.
"""

from __future__ import annotations

import copy
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from ..schema import A_LABEL, A_LIST, FLAGGED, G_PERTURBED, PASS, Task
from ..seeding import derive_seed, rng_for
from ..validation import ocr
from ..validation.engine import layer1_spec, layer3_qa
from ..versions import PERTURBATION_VERSION
from .ops import PERTURBATIONS, apply


def _critical_labels(task: Task) -> list[str]:
    labs = list(task.question_refs)
    if task.answer_type == A_LABEL and task.expected_answer:
        labs.append(str(task.expected_answer))
    if task.answer_type == A_LIST and task.expected_answer:
        labs.extend(str(x) for x in task.expected_answer)
    return list(dict.fromkeys(labs))


def _realign(op: str, params: dict, img: np.ndarray, orig_shape) -> np.ndarray:
    H, W = orig_shape[:2]
    if op == "low_resolution":
        return cv2.resize(img, (W, H), interpolation=cv2.INTER_CUBIC)
    if op == "rotation":
        h, w = img.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), -params["angle_deg"], 1.0)
        un = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
        y0, x0 = (h - H) // 2, (w - W) // 2
        return un[max(0, y0):max(0, y0) + H, max(0, x0):max(0, x0) + W]
    return img


def _sharpen(img: np.ndarray) -> np.ndarray:
    blur = cv2.GaussianBlur(img, (0, 0), 2.0)
    return cv2.addWeighted(img, 1.8, blur, -0.8, 0)


def _legible(img: np.ndarray, man: dict, label: str) -> bool | None:
    """Conservative legibility test: Tesseract is a much weaker reader than a person or a VLM, so
    a label counts as legible if at least half of its words (or a 60% fuzzy match) are recovered
    from the raw *or* sharpened region."""
    import difflib

    boxes = [t["bbox_px"] for t in man.get("texts", []) if t.get("text") == label]
    if not boxes:
        return None
    for bb in boxes:
        for variant in (img, _sharpen(img)):
            toks = ocr.ocr_region(variant, (bb[0] - 3, bb[1] - 3, bb[2] + 3, bb[3] + 3), scale=3.0, psm=7,
                                  clear_border=True)
            got = " ".join(t.text for t in toks)
            if ocr.phrase_coverage(label, toks) >= 0.5 or difflib.SequenceMatcher(
                    None, got.lower(), label.lower()).ratio() >= 0.6:
                return True
    return False


def information_check(task: Task, root: Path, op: str, params: dict, pert_path: Path) -> dict:
    man_path = root / task.render_artifacts.get("manifest", "")
    if not (ocr.available() and man_path.is_file()):
        return {"checked": False}
    man = json.loads(man_path.read_text())
    orig = cv2.imread(str(root / task.image_path))
    pert = _realign(op, params, cv2.imread(str(pert_path)), orig.shape)
    labels = _critical_labels(task)
    before = {lab: _legible(orig, man, lab) for lab in labels}
    after = {lab: _legible(pert, man, lab) for lab in labels if before.get(lab)}
    lost = [lab for lab, ok in after.items() if ok is False]
    return {"checked": True, "critical_labels": labels, "legible_before": [k for k, v in before.items() if v],
            "lost_after": lost, "information_preserved": not lost}


def build_perturbed(valid_tasks: list[Task], root: Path, seed: int, per_family: int,
                    ops: list[str] | None = None, log=print) -> list[Task]:
    ops = ops or PERTURBATIONS
    by_family = defaultdict(list)
    for t in valid_tasks:
        by_family[t.image_type].append(t)
    out: list[Task] = []
    for fam, ts in sorted(by_family.items()):
        rng = rng_for(seed, "perturb-pick", fam)
        # stratify by category so every reasoning type is represented
        by_cat = defaultdict(list)
        for i in rng.permutation(len(ts)):
            by_cat[ts[i].task_category].append(ts[i])
        picked = []
        while len(picked) < min(per_family, len(ts)):
            for c in sorted(by_cat):
                if by_cat[c] and len(picked) < per_family:
                    picked.append(by_cat[c].pop())
        for src in picked:
            for op in ops:
                prng = rng_for(seed, "perturb", src.task_id, op)
                tid = f"{src.task_id}__p-{op}"
                rel = Path("images") / "perturbed" / f"{tid}.png"
                params = apply(op, root / src.image_path, root / rel, prng,
                               root / src.render_artifacts.get("manifest", ""))
                t = Task.from_dict(copy.deepcopy(src.to_dict()))
                t.task_id, t.group, t.parent_task_id = tid, G_PERTURBED, src.task_id
                t.image_path = str(rel)
                t.transformations = [{"type": op, "params": params, "version": PERTURBATION_VERSION,
                                      "seed": derive_seed(seed, "perturb", src.task_id, op)}]
                info = information_check(src, root, op, params, root / rel)
                t.transformations[0]["information_check"] = info
                findings = layer1_spec(t) + layer3_qa(t)
                if info.get("checked") and not info["information_preserved"]:
                    findings.append({"layer": 3, "check": "information_loss_suspected", "severity": "flag",
                                     "message": f"answer-critical labels illegible after {op}: {info['lost_after']}"})
                t.validation_log = findings
                t.validation_status = FLAGGED if any(f["severity"] in ("flag", "reject") for f in findings) else PASS
                out.append(t)
        log(f"[perturb] {fam}: {len(picked)} tasks x {len(ops)} perturbations")
    return out
