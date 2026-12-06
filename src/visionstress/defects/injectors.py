"""Planted-defect injectors (PRD F4).

Each injector takes a *validated* task and returns a corrupted copy. Defects are
injected at one of three levels, recorded in ``defect_metadata.injection_level``:

* ``spec``   - the task record is corrupted (answer key, question text)
* ``render`` - the image is re-rendered from a corrupted configuration while the
               spec (ground truth) is left intact, i.e. image and spec disagree
* ``pixel``  - the PNG is edited after rendering (paint-over / drawn text); the
               render artifacts are *not* updated, so only pixel-level checks
               (OpenCV / OCR) can notice.

The experiment counts a defect as *detected* only if the automated validator
returns REJECTED or FLAGGED for it; nothing is ever marked detected by hand.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..generate import render_spec
from ..schema import A_BOOL, A_LABEL, A_LIST, A_NUMBER, G_DEFECT, PENDING, Task
from ..generators.domains import ABSENT_CATEGORY_POOL, BAR_DOMAINS, FLOW_DOMAINS, LINE_DOMAINS

FONT_PATH = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"

DEFECT_TYPES = [
    "incorrect_answer_key",
    "incorrect_axis_label",
    "incorrect_axis_scale",
    "missing_chart_element",
    "incorrect_flowchart_connection",
    "altered_node_label",
    "answer_leakage",
    "nonexistent_reference",
]

EXPECTED_DETECTION = {
    "incorrect_answer_key": "Ground-truth consistency check (L1 answer re-derivation)",
    "incorrect_axis_label": "Spec/rendering comparison (L2 manifest, L4 OCR)",
    "incorrect_axis_scale": "Axis and data consistency check (L2 tick labels, L4 OCR ticks)",
    "missing_chart_element": "Rendering & visibility validation (L2 manifest/SVG, L4 pixel analysis)",
    "incorrect_flowchart_connection": "Graph/rendering consistency check (L2 SVG edges)",
    "altered_node_label": "OCR and specification comparison (L2 SVG, L4 region OCR)",
    "answer_leakage": "Leakage detection (L2 annotations, L4 whole-image OCR)",
    "nonexistent_reference": "Question validation (L1 references + re-derivation)",
}


def applicable(defect: str, task: Task) -> bool:
    t = task.image_type
    if defect in ("incorrect_axis_label", "incorrect_axis_scale"):
        return t in ("bar", "line")
    if defect in ("incorrect_flowchart_connection", "altered_node_label"):
        return t == "flowchart"
    if defect == "answer_leakage":
        return task.answer_type in (A_NUMBER, A_LABEL) and task.expected_answer is not None
    if defect == "nonexistent_reference":
        return bool(task.question_refs)
    return True


def _clone(task: Task, defect: str, idx: int) -> Task:
    t = Task.from_dict(copy.deepcopy(task.to_dict()))
    t.task_id = f"{task.task_id}__{defect}-{idx}"
    t.parent_task_id = task.task_id
    t.group = G_DEFECT
    t.validation_status = PENDING
    t.validation_log = []
    return t


def _rerender(t: Task, root: Path, opts: dict) -> None:
    ro = dict(t.ground_truth.get("render_opts") or {})
    ro.update(opts)
    img, arts = render_spec(t.ground_truth["spec"], root, t.task_id.replace("/", "_"), ro)
    t.image_path, t.render_artifacts = img, arts


def _copy_render(src: Task, t: Task, root: Path) -> None:
    """Duplicate the original image + artifacts under the defect task's name (for pixel edits)."""
    stem = t.task_id
    new_img = Path("images") / f"{stem}.png"
    shutil.copy(root / src.image_path, root / new_img)
    arts = {}
    for k, rel in src.render_artifacts.items():
        ext = "".join(Path(rel).suffixes)
        new = Path("artifacts") / f"{stem}{ext}"
        shutil.copy(root / rel, root / new)
        arts[k] = str(new)
    t.image_path, t.render_artifacts = str(new_img), arts


def _font(size: int):
    return ImageFont.truetype(str(FONT_PATH), size)


def _manifest(t: Task, root: Path) -> dict:
    return json.loads((root / t.render_artifacts["manifest"]).read_text())


# --------------------------------------------------------------------------- individual defects

def inj_incorrect_answer_key(task, root, rng, idx):
    t = _clone(task, "incorrect_answer_key", idx)
    a, at = t.expected_answer, t.answer_type
    if at == A_NUMBER:
        tol = float(t.tolerance.get("abs", 0.5))
        delta = max(3 * tol, abs(float(a)) * 0.15, 1.0)
        new = round(float(a) + float(rng.choice([-1, 1])) * delta, 1)
        if float(new).is_integer():
            new = int(new)
        desc = f"answer key changed {a} -> {new}"
    elif at == A_LABEL:
        pool = _labels_in(t)
        pool = [p for p in pool if p != a] or [a + " (wrong)"]
        new = str(rng.choice(pool))
        desc = f"answer key changed {a!r} -> {new!r}"
    elif at == A_LIST:
        new = list(a)
        i = int(rng.integers(0, len(new) - 1))
        new[i], new[i + 1] = new[i + 1], new[i]
        if new == a:
            new = list(reversed(a))
        desc = "two adjacent list items swapped in answer key"
    elif at == A_BOOL:
        new = not a
        desc = f"boolean answer flipped {a} -> {new}"
    else:
        new = "42"
        desc = "unanswerable task given a concrete answer"
    t.expected_answer = new
    return t, "spec", desc


def _labels_in(t: Task) -> list[str]:
    s = t.ground_truth["spec"]
    if s["chart"] == "bar":
        return list(s["categories"])
    if s["chart"] == "line":
        return list(s["periods"]) + [x["name"] for x in s["series"]]
    return [n["label"] for n in s["nodes"]]


def inj_incorrect_axis_label(task, root, rng, idx):
    t = _clone(task, "incorrect_axis_label", idx)
    spec = t.ground_truth["spec"]
    doms = BAR_DOMAINS if spec["chart"] == "bar" else LINE_DOMAINS
    wrong = str(rng.choice([d["y_label"] for d in doms if d["y_label"] != spec["y_label"]]))
    if rng.random() < 0.5:
        _rerender(t, root, {"defect_y_label": wrong})
        return t, "render", f"y-axis label rendered as {wrong!r} (spec: {spec['y_label']!r})"
    # pixel level: paint over the y label and draw a different one
    _copy_render(task, t, root)
    man = _manifest(t, root)
    yl = next(x for x in man["texts"] if x["role"] == "ylabel")
    img = Image.open(root / t.image_path).convert("RGB")
    x0, y0, x1, y1 = yl["bbox_px"]
    d = ImageDraw.Draw(img)
    d.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], fill="white")
    txt = Image.new("RGB", (int(y1 - y0) + 40, int(x1 - x0) + 6), "white")
    ImageDraw.Draw(txt).text((2, 0), wrong, fill="black", font=_font(16))
    txt = txt.rotate(90, expand=True)
    img.paste(txt, (int(x0) - 2, int(max(0, (y0 + y1) / 2 - txt.size[1] / 2))))
    img.save(root / t.image_path)
    return t, "pixel", f"y-axis label painted over with {wrong!r}"


def inj_incorrect_axis_scale(task, root, rng, idx):
    t = _clone(task, "incorrect_axis_scale", idx)
    f = float(rng.choice([2.0, 10.0, 0.5, 5.0]))
    _rerender(t, root, {"defect_tick_scale": f})
    return t, "render", f"y-axis tick labels multiplied by {f} (data unchanged)"


def inj_missing_chart_element(task, root, rng, idx):
    t = _clone(task, "missing_chart_element", idx)
    spec = t.ground_truth["spec"]
    if spec["chart"] == "flowchart":
        cand = [n["id"] for n in spec["nodes"] if n["kind"] == "process"]
        nid = str(rng.choice(cand))
        lab = next(n["label"] for n in spec["nodes"] if n["id"] == nid)
        if rng.random() < 0.5:
            _rerender(t, root, {"defect_drop_nodes": [nid]})
            return t, "render", f"node {lab!r} omitted from rendering"
        _copy_render(task, t, root)
        man = _manifest(t, root)
        bb = next(x["bbox_px"] for x in man["texts"] if x.get("node") == nid)
        img = Image.open(root / t.image_path).convert("RGB")
        ImageDraw.Draw(img).rectangle([bb[0] - 6, bb[1] - 8, bb[2] + 6, bb[3] + 8], fill="white")
        img.save(root / t.image_path)
        return t, "pixel", f"node {lab!r} painted out of the image"
    _copy_render(task, t, root)
    man = _manifest(t, root)
    img = Image.open(root / t.image_path).convert("RGB")
    d = ImageDraw.Draw(img)
    if spec["chart"] == "bar":
        b = man["bars"][int(rng.integers(len(man["bars"])))]
        x0, y0, x1, y1 = b["bbox_px"]
        d.rectangle([x0 - 1, y0 - 22, x1 + 1, y1 - 1], fill="white")
        desc = f"bar {b['category']!r} (and its value label) erased from the image"
    else:
        s = man["series"][int(rng.integers(len(man["series"])))]
        k = int(rng.integers(len(s["points"])))
        p = s["points"][k]
        d.rectangle([p["x_px"] - 14, p["y_px"] - 14, p["x_px"] + 14, p["y_px"] + 14], fill="white")
        desc = f"data point {s['name']}@{p['period']} erased from the image"
    img.save(root / t.image_path)
    return t, "pixel", desc


def inj_incorrect_flowchart_connection(task, root, rng, idx):
    t = _clone(task, "incorrect_flowchart_connection", idx)
    spec = t.ground_truth["spec"]
    edges = [dict(e) for e in spec["edges"]]
    ids = [n["id"] for n in spec["nodes"]]
    for _ in range(50):
        k = int(rng.integers(len(edges)))
        new_dst = str(rng.choice(ids))
        if new_dst not in (edges[k]["dst"], edges[k]["src"], spec["start"]):
            break
    old = edges[k]["dst"]
    edges[k]["dst"] = new_dst
    _rerender(t, root, {"defect_edges": edges})
    return t, "render", f"edge {edges[k]['src']}->{old} rendered as {edges[k]['src']}->{new_dst}"


def inj_altered_node_label(task, root, rng, idx):
    t = _clone(task, "altered_node_label", idx)
    spec = t.ground_truth["spec"]
    dom = next((d for d in FLOW_DOMAINS if d["title"] == spec["title"]), FLOW_DOMAINS[0])
    used = {n["label"] for n in spec["nodes"]}
    cand = [n for n in spec["nodes"] if n["kind"] in ("process", "end")]
    node = cand[int(rng.integers(len(cand)))]
    pool = [s for s in dom["steps"] if s not in used] or ["Unknown Step"]
    new = str(rng.choice(pool))
    if rng.random() < 0.5:
        _rerender(t, root, {"defect_label_override": {node["id"]: new}})
        return t, "render", f"node {node['label']!r} rendered as {new!r}"
    _copy_render(task, t, root)
    man = _manifest(t, root)
    bb = next(x["bbox_px"] for x in man["texts"] if x.get("node") == node["id"])
    img = Image.open(root / t.image_path).convert("RGB")
    px = img.getpixel((int((bb[0] + bb[2]) / 2), int(bb[1]) + 1))
    d = ImageDraw.Draw(img)
    d.rectangle([bb[0] + 1, bb[1] + 1, bb[2] - 1, bb[3] - 1], fill=px)
    f = _font(18)
    w = d.textlength(new, font=f)
    d.text(((bb[0] + bb[2]) / 2 - w / 2, bb[1] + 1), new, fill="black", font=f)
    img.save(root / t.image_path)
    return t, "pixel", f"node {node['label']!r} text painted over with {new!r}"


def _leak_text(t: Task, rng) -> str:
    a = t.expected_answer
    if t.answer_type == A_NUMBER:
        s = str(int(a)) if float(a).is_integer() else f"{a:g}"
        if t.task_category == "percentage_change":
            s += "%"
        return str(rng.choice([f"Answer: {s}", f"Difference: {s}", f"Note: {s}", f"Change = {s}"]))
    return str(rng.choice([f"Answer: {a}", f"Top: {a}", f"Note: {a}"]))


def inj_answer_leakage(task, root, rng, idx):
    t = _clone(task, "answer_leakage", idx)
    txt = _leak_text(t, rng)
    if rng.random() < 0.5:
        _rerender(t, root, {"defect_extra_text": [txt]})
        return t, "render", f"answer printed in the chart: {txt!r}"
    _copy_render(task, t, root)
    img = Image.open(root / t.image_path).convert("RGB")
    d = ImageDraw.Draw(img)
    f = _font(17)
    w = d.textlength(txt, font=f)
    W, H = img.size
    x, y = W - w - 24, 8
    d.rectangle([x - 6, y - 4, x + w + 6, y + 24], fill="white", outline="#888888")
    d.text((x, y), txt, fill="black", font=f)
    img.save(root / t.image_path)
    return t, "pixel", f"answer drawn onto image: {txt!r}"


def inj_nonexistent_reference(task, root, rng, idx):
    t = _clone(task, "nonexistent_reference", idx)
    spec = t.ground_truth["spec"]
    ref = t.question_refs[int(rng.integers(len(t.question_refs)))]
    if spec["chart"] == "flowchart":
        dom = next((d for d in FLOW_DOMAINS if d["title"] == spec["title"]), FLOW_DOMAINS[0])
        used = {n["label"] for n in spec["nodes"]}
        new = str(rng.choice([s for s in dom["steps"] if s not in used] or ["Audit Trail"]))
    elif spec["chart"] == "line" and ref in spec["periods"]:
        new = str(rng.choice([p for p in spec.get("all_periods", []) if p not in spec["periods"]] or ["2031"]))
    else:
        new = str(rng.choice([c for c in ABSENT_CATEGORY_POOL if c not in _labels_in(t)]))
    t.question = t.question.replace(ref, new)
    t.question_refs = [new if r == ref else r for r in t.question_refs]
    # the qspec is rewritten consistently with the question; ids are mapped for flowcharts
    q = t.ground_truth["qspec"]
    for k, v in list(q.items()):
        if v == ref:
            q[k] = new
        elif spec["chart"] == "flowchart" and isinstance(v, str) and v.startswith("n"):
            lab = next((n["label"] for n in spec["nodes"] if n["id"] == v), None)
            if lab == ref:
                q[k] = "n_missing"
    return t, "spec", f"question references {new!r}, which is not in the chart (was {ref!r})"


INJECTORS = {
    "incorrect_answer_key": inj_incorrect_answer_key,
    "incorrect_axis_label": inj_incorrect_axis_label,
    "incorrect_axis_scale": inj_incorrect_axis_scale,
    "missing_chart_element": inj_missing_chart_element,
    "incorrect_flowchart_connection": inj_incorrect_flowchart_connection,
    "altered_node_label": inj_altered_node_label,
    "answer_leakage": inj_answer_leakage,
    "nonexistent_reference": inj_nonexistent_reference,
}


def inject(defect: str, task: Task, root: Path, rng: np.random.Generator, idx: int) -> Task:
    t, level, desc = INJECTORS[defect](task, root, rng, idx)
    t.defect_metadata = {"defect_type": defect, "injection_level": level, "description": desc,
                         "expected_detection": EXPECTED_DETECTION[defect], "source_task_id": task.task_id}
    return t
