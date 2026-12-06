"""Benchmark validation engine (PRD F3).

Four layers, each producing findings with a severity:

* Layer 1: specification validation (structure, references, answer key re-derivation)
* Layer 2: rendering validation (image integrity; render manifest / Graphviz SVG vs spec)
* Layer 3: question & answer validation (answerability, ambiguity, leakage into question text)
* Layer 4: visual sanity checks on the *pixels* (Tesseract OCR + OpenCV image analysis)

Status: any ``reject`` finding -> REJECTED; otherwise any ``flag`` -> FLAGGED;
otherwise PASS. Only PASS tasks enter the evaluation set.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from pathlib import Path

import cv2
import networkx as nx
import numpy as np

from ..eval.normalize import answers_match, norm_label
from ..schema import A_LABEL, A_LIST, A_NUMBER, ANSWERABLE, FLAGGED, PASS, REJECTED, UNANSWERABLE, Task
from . import ocr
from .recompute import UNDETERMINABLE, InvalidReference, recompute

REJECT, FLAG = "reject", "flag"
DERIVED_NUMERIC = {"comparison", "difference", "percentage_change", "rate_of_change", "structural"}


def _f(layer: int, check: str, severity: str, message: str) -> dict:
    return {"layer": layer, "check": check, "severity": severity, "message": message}


def _fmt(v) -> str:
    v = float(v)
    return str(int(v)) if v.is_integer() else f"{v:g}"


# ============================================================================ layer 1

def layer1_spec(task: Task) -> list[dict]:
    out: list[dict] = []
    spec = task.ground_truth.get("spec") or {}
    qspec = task.ground_truth.get("qspec") or {}
    ropts = task.ground_truth.get("render_opts") or {}
    chart = spec.get("chart")
    if chart != task.image_type:
        out.append(_f(1, "image_type", REJECT, f"spec chart {chart!r} != task image_type {task.image_type!r}"))
        return out
    if chart in ("bar", "line"):
        req = ["title", "x_label", "y_label", "y_min", "y_max", "y_tick_step"]
        req += ["categories", "values"] if chart == "bar" else ["periods", "series"]
        missing = [k for k in req if k not in spec or spec[k] in (None, "", [])]
        if missing:
            out.append(_f(1, "required_fields", REJECT, f"missing spec fields: {missing}"))
            return out
        if chart == "bar":
            labels, values = spec["categories"], spec["values"]
            if len(labels) != len(values):
                out.append(_f(1, "label_value_count", REJECT, "categories and values differ in length"))
            if len(set(labels)) != len(labels):
                out.append(_f(1, "unique_labels", REJECT, "duplicate category labels"))
            series_vals = [values]
        else:
            labels = spec["periods"]
            series_vals = [s["values"] for s in spec["series"]]
            if any(len(v) != len(labels) for v in series_vals):
                out.append(_f(1, "label_value_count", REJECT, "series length != number of periods"))
            if len({s["name"] for s in spec["series"]}) != len(spec["series"]):
                out.append(_f(1, "unique_labels", REJECT, "duplicate series names"))
        flat = [float(v) for vs in series_vals for v in vs]
        if any(not math.isfinite(v) for v in flat):
            out.append(_f(1, "finite_values", REJECT, "non-finite data value"))
        elif flat and (min(flat) < spec["y_min"] or max(flat) > spec["y_max"]):
            out.append(_f(1, "axis_range", REJECT,
                          f"data range [{min(flat)}, {max(flat)}] exceeds axis [{spec['y_min']}, {spec['y_max']}]"))
        step = spec["y_tick_step"]
        if step <= 0 or (spec["y_max"] - spec["y_min"]) / step > 25:
            out.append(_f(1, "axis_scale", REJECT, f"implausible tick step {step}"))
    else:
        ids = [n["id"] for n in spec.get("nodes", [])]
        labels = [n["label"] for n in spec.get("nodes", [])]
        if not ids:
            out.append(_f(1, "required_fields", REJECT, "flowchart has no nodes"))
            return out
        if len(set(labels)) != len(labels):
            out.append(_f(1, "unique_labels", REJECT, "duplicate node labels"))
        g = nx.DiGraph()
        g.add_nodes_from(ids)
        for e in spec["edges"]:
            if e["src"] not in ids or e["dst"] not in ids:
                out.append(_f(1, "edge_refs", REJECT, f"edge {e['src']}->{e['dst']} references unknown node"))
            g.add_edge(e["src"], e["dst"])
        kinds = {n["id"]: n["kind"] for n in spec["nodes"]}
        if spec.get("start") not in ids or g.in_degree(spec["start"]) != 0:
            out.append(_f(1, "start_node", REJECT, "start node missing or has incoming edges"))
        else:
            unreachable = set(ids) - nx.descendants(g, spec["start"]) - {spec["start"]}
            if unreachable:
                out.append(_f(1, "reachability", REJECT, f"nodes unreachable from start: {sorted(unreachable)}"))
        for nid, k in kinds.items():
            if k == "decision":
                labs = sorted(e.get("label", "") for e in spec["edges"] if e["src"] == nid)
                if labs != ["No", "Yes"]:
                    out.append(_f(1, "decision_edges", REJECT, f"decision {nid} has outgoing labels {labs}"))
            if k == "end" and g.out_degree(nid) != 0:
                out.append(_f(1, "end_nodes", REJECT, f"end node {nid} has outgoing edges"))
        if not nx.is_directed_acyclic_graph(g):
            out.append(_f(1, "acyclic", FLAG, "flowchart contains a cycle (path questions may be ill-posed)"))

    # ---- question references must exist (for answerable tasks)
    vocab = _vocab(spec)
    for ref in task.question_refs:
        if norm_label(ref) not in vocab:
            sev = REJECT if task.answerability == ANSWERABLE else FLAG
            out.append(_f(1, "question_refs", sev, f"question references unknown element {ref!r}"))
        if ref.lower() not in task.question.lower():
            out.append(_f(1, "question_text_refs", FLAG, f"reference {ref!r} not mentioned in question text"))

    # ---- answer key re-derivation (independent implementation)
    try:
        re_ans = recompute(spec, qspec, ropts)
    except InvalidReference as exc:
        out.append(_f(1, "answer_rederivation", REJECT, f"answer cannot be derived: {exc}"))
        return out
    except (KeyError, ValueError, IndexError) as exc:
        out.append(_f(1, "answer_rederivation", REJECT, f"qspec invalid: {exc!r}"))
        return out
    if task.answerability == UNANSWERABLE:
        if re_ans is not UNDETERMINABLE:
            out.append(_f(1, "answerability_label", REJECT,
                          f"task labelled unanswerable but answer is derivable ({re_ans!r})"))
        if task.expected_answer is not None:
            out.append(_f(1, "answer_key", REJECT, "unanswerable task must have a null expected answer"))
    else:
        if re_ans is UNDETERMINABLE:
            out.append(_f(1, "answerability_label", REJECT, "task labelled answerable but answer is not derivable"))
        elif not answers_match(re_ans, task.expected_answer, task.answer_type, {"abs": 1e-6}) or (
                task.answer_type == A_NUMBER and not answers_match(task.expected_answer, re_ans, A_NUMBER,
                                                                   {"abs": 1e-6})):
            out.append(_f(1, "answer_key", REJECT,
                          f"stored answer {task.expected_answer!r} != re-derived answer {re_ans!r}"))
    return out


def _vocab(spec: dict) -> set[str]:
    v: set[str] = set()
    if spec.get("chart") == "bar":
        v |= {norm_label(c) for c in spec["categories"]}
    elif spec.get("chart") == "line":
        v |= {norm_label(p) for p in spec["periods"]} | {norm_label(s["name"]) for s in spec["series"]}
    else:
        v |= {norm_label(n["label"]) for n in spec.get("nodes", [])}
    return v


# ============================================================================ layer 2

def layer2_render(task: Task, root: Path) -> list[dict]:
    out: list[dict] = []
    spec = task.ground_truth["spec"]
    ropts = task.ground_truth.get("render_opts") or {}
    img_path = root / task.image_path
    img = cv2.imread(str(img_path)) if img_path.exists() else None
    if img is None:
        return [_f(2, "image_loads", REJECT, f"image missing or unreadable: {task.image_path}")]
    h, w = img.shape[:2]
    if w < 150 or h < 150:
        out.append(_f(2, "image_size", REJECT, f"image too small: {w}x{h}"))
    if float(img.std()) < 4.0:
        out.append(_f(2, "image_blank", REJECT, "image is (near) blank"))
    man_path = root / task.render_artifacts.get("manifest", "")
    if not man_path.is_file():
        return out + [_f(2, "render_manifest", FLAG, "render manifest missing; rendering checks skipped")]
    man = json.loads(man_path.read_text())
    legit_annot = _legit_texts(spec, ropts)
    answer_strs = _answer_strings(task)

    if spec["chart"] in ("bar", "line"):
        texts = man["texts"]

        def first(role):
            return next((t["text"] for t in texts if t["role"] == role), None)

        for role, key in (("title", "title"), ("xlabel", "x_label"), ("ylabel", "y_label")):
            got = first(role)
            if got != spec[key]:
                out.append(_f(2, f"{role}_matches_spec", REJECT, f"rendered {role} {got!r} != spec {spec[key]!r}"))
        xt = [t["text"] for t in texts if t["role"] == "xtick"]
        exp_x = spec["categories"] if spec["chart"] == "bar" else spec["periods"]
        if sorted(xt) != sorted(exp_x):
            out.append(_f(2, "xticks_match_spec", REJECT, f"rendered x labels {xt} != spec {exp_x}"))
        # y tick labels must equal the true tick values (detects mis-scaled axes)
        ticks = np.arange(spec["y_min"], spec["y_max"] + spec["y_tick_step"] / 2, spec["y_tick_step"])
        yt = [t["text"] for t in texts if t["role"] == "ytick"]
        try:
            ytv = [float(t.replace("−", "-")) for t in yt]
        except ValueError:
            ytv = []
        if len(ytv) != len(ticks) or any(abs(a - b) > 1e-6 for a, b in zip(ytv, ticks)):
            out.append(_f(2, "yaxis_scale", REJECT, f"rendered y tick labels {yt} inconsistent with axis scale"))
        if spec["chart"] == "bar":
            drawn = {b["category"]: b["value"] for b in man.get("bars", [])}
            for c, v in zip(spec["categories"], spec["values"]):
                if c in ropts.get("occluded_categories", []):
                    continue
                if c not in drawn:
                    out.append(_f(2, "bars_present", REJECT, f"bar for {c!r} not drawn"))
                elif abs(drawn[c] - v) > 1e-6:
                    out.append(_f(2, "bars_values", REJECT, f"bar {c!r} drawn with {drawn[c]} != spec {v}"))
                else:
                    bb = next(b["bbox_px"] for b in man["bars"] if b["category"] == c)
                    ya = man["y_axis"]
                    px_per = (ya["px_at_min"] - ya["px_at_max"]) / (ya["data_max"] - ya["data_min"])
                    if abs((bb[3] - bb[1]) - v * px_per) > 2.0:
                        out.append(_f(2, "bars_geometry", REJECT, f"bar {c!r} pixel height disagrees with value"))
            if spec.get("show_value_labels") and not ropts.get("hide_value_labels"):
                vl = Counter(t["text"] for t in texts if t["role"] == "value_label")
                exp_vl = Counter(_fmt(v) for c, v in zip(spec["categories"], spec["values"])
                                 if c not in ropts.get("occluded_categories", []))
                if vl != exp_vl:
                    out.append(_f(2, "value_labels", REJECT, f"value labels {dict(vl)} != spec {dict(exp_vl)}"))
        else:
            names = {s["name"] for s in man.get("series", [])}
            for s in spec["series"]:
                if s["name"] not in names:
                    out.append(_f(2, "series_present", REJECT, f"series {s['name']!r} not drawn"))
                    continue
                pts = next(x["points"] for x in man["series"] if x["name"] == s["name"])
                hidden = set(ropts.get("hide_points", {}).get(s["name"], []))
                exp = {p: v for p, v in zip(spec["periods"], s["values"]) if p not in hidden}
                got = {p["period"]: p["value"] for p in pts}
                if got != exp:
                    out.append(_f(2, "series_points", REJECT, f"series {s['name']!r} drawn points differ from spec"))
            if len(spec["series"]) > 1:
                leg = sorted(t["text"] for t in texts if t["role"] == "legend")
                if leg != sorted(s["name"] for s in spec["series"]):
                    out.append(_f(2, "legend", REJECT, f"legend {leg} != series names"))
        for t in texts:
            if t["role"] == "annotation" and norm_label(t["text"]) not in legit_annot:
                sev, chk = (REJECT, "answer_leakage") if _contains_answer(t["text"], answer_strs) else (
                    FLAG, "unexpected_annotation")
                out.append(_f(2, chk, sev, f"unexpected text drawn on chart: {t['text']!r}"))
    else:
        svg_nodes = man["nodes"]
        spec_nodes = {n["id"]: n["label"] for n in spec["nodes"]}
        for nid, lab in spec_nodes.items():
            if nid not in svg_nodes:
                out.append(_f(2, "nodes_present", REJECT, f"node {nid} ({lab!r}) not rendered"))
            elif norm_label(svg_nodes[nid]) != norm_label(lab):
                out.append(_f(2, "node_labels", REJECT, f"node {nid} rendered as {svg_nodes[nid]!r}, spec {lab!r}"))
        for nid, lab in svg_nodes.items():
            if nid not in spec_nodes:
                sev, chk = (REJECT, "answer_leakage") if _contains_answer(lab, answer_strs) else (
                    FLAG, "unexpected_node")
                out.append(_f(2, chk, sev, f"rendered element not in spec: {lab!r}"))
        exp_edges = {(e["src"], e["dst"], e.get("label", "")) for e in spec["edges"]}
        got_edges = {(e["src"], e["dst"], e.get("label", "")) for e in man["edges"]}
        if exp_edges != got_edges:
            out.append(_f(2, "edges_match_spec", REJECT,
                          f"rendered edges differ: missing={sorted(exp_edges - got_edges)} "
                          f"extra={sorted(got_edges - exp_edges)}"))
        if spec["title"] not in man.get("graph_text", []):
            out.append(_f(2, "title_matches_spec", REJECT, f"rendered title {man.get('graph_text')} != spec"))
    return out


# ============================================================================ layer 3

def layer3_qa(task: Task) -> list[dict]:
    out: list[dict] = []
    spec = task.ground_truth["spec"]
    ropts = task.ground_truth.get("render_opts") or {}
    q = task.question.strip()
    if len(q) < 15 or not q.endswith(("?", ".")):
        out.append(_f(3, "question_form", FLAG, "question is malformed"))
    if task.answerability == ANSWERABLE:
        occl = set(ropts.get("occluded_categories", []))
        hidden = {p for v in ropts.get("hide_points", {}).values() for p in v}
        for r in task.question_refs:
            if r in occl or r in hidden:
                out.append(_f(3, "answerability", REJECT, f"referenced element {r!r} is not visible"))
        if task.answer_type == A_NUMBER and spec["chart"] != "flowchart":
            tol = task.tolerance.get("abs")
            if tol is None:
                out.append(_f(3, "tolerance", FLAG, "numeric answer without tolerance"))
        if task.answer_type in (A_LABEL, A_LIST) and spec["chart"] in ("bar", "line"):
            amb = _ordinal_ambiguity(task)
            if amb:
                out.append(_f(3, "ambiguity", REJECT, amb))
    else:
        if task.expected_answer is not None:
            out.append(_f(3, "answerability", REJECT, "unanswerable task has an answer key"))
        if spec["chart"] == "bar" and task.ground_truth["qspec"]["kind"] == "bar_value_occluded":
            c = task.ground_truth["qspec"]["category"]
            if spec.get("show_value_labels") and c not in ropts.get("occluded_categories", []):
                out.append(_f(3, "answerability", REJECT, f"value for {c!r} is printed; task is answerable"))
    # leakage into the question text: derived numeric answers must not appear in the question
    if task.answer_type == A_NUMBER and task.task_category in DERIVED_NUMERIC and task.expected_answer is not None:
        nums = re.findall(r"-?\d+(?:\.\d+)?", q)
        if _fmt(task.expected_answer) in nums or f"{float(task.expected_answer):.1f}" in nums:
            out.append(_f(3, "answer_leakage_question", REJECT, "expected answer appears in the question text"))
    return out


def _ordinal_ambiguity(task: Task) -> str | None:
    spec = task.ground_truth["spec"]
    tol = task.ground_truth.get("reading_tol")
    if tol is None:
        tol = 0.5 if spec.get("show_value_labels") else 0.03 * (spec["y_max"] - spec["y_min"])
    k = task.ground_truth["qspec"]["kind"]
    if k in ("bar_argmax", "bar_argmin", "bar_rank"):
        v = sorted(spec["values"], reverse=True)
        gaps = [v[i] - v[i + 1] for i in range(len(v) - 1)]
        rel = gaps if k == "bar_rank" else ([gaps[0]] if k == "bar_argmax" else [gaps[-1]])
        if min(rel) <= 2 * tol:
            return f"ordinal answer not visually separable (gap {min(rel)} <= 2x tolerance {tol})"
    return None


# ============================================================================ layer 4

def layer4_visual(task: Task, root: Path, use_ocr: bool = True) -> list[dict]:
    out: list[dict] = []
    spec = task.ground_truth["spec"]
    ropts = task.ground_truth.get("render_opts") or {}
    img_path = root / task.image_path
    img = cv2.imread(str(img_path))
    if img is None:
        return out
    man_path = root / task.render_artifacts.get("manifest", "")
    man = json.loads(man_path.read_text()) if man_path.is_file() else None

    # ---- OpenCV pixel checks against the spec
    if man and spec["chart"] == "bar":
        out += _pixel_bars(img, spec, man, ropts)
    if man and spec["chart"] == "line":
        out += _pixel_lines(img, spec, man, ropts)

    if not (use_ocr and ocr.available()):
        return out
    # ---- region OCR: the render artifact says *where* each text was drawn; OCR reads the
    # pixels there and the result is compared with what the *spec* says should be there.
    if man:
        out += _region_ocr(img, spec, man, ropts)
    # ---- whole-image OCR for answer leakage
    out += _ocr_leakage(task, ocr.ocr_image(img_path), root)
    return out


def _expected_region_texts(spec: dict, man: dict, ropts: dict) -> list[tuple[str, str, list, bool]]:
    """(role, expected text from spec, bbox, numeric) for every text region in the render artifact."""
    exp = []
    if spec["chart"] in ("bar", "line"):
        cats = spec["categories"] if spec["chart"] == "bar" else spec["periods"]
        if ropts.get("category_order"):
            cats = [cats[i] for i in ropts["category_order"]]
        ticks = np.arange(spec["y_min"], spec["y_max"] + spec["y_tick_step"] / 2, spec["y_tick_step"])
        xi = yi = 0
        for t in man["texts"]:
            r = t["role"]
            if r == "title":
                exp.append((r, spec["title"], t["bbox_px"], False))
            elif r == "xlabel":
                exp.append((r, spec["x_label"], t["bbox_px"], False))
            elif r == "ylabel":
                exp.append((r, spec["y_label"], t["bbox_px"], False))
            elif r == "xtick":
                if xi < len(cats):
                    exp.append((r, cats[xi], t["bbox_px"], False))
                xi += 1
            elif r == "ytick":
                if yi < len(ticks):
                    exp.append((r, _fmt(ticks[yi]), t["bbox_px"], True))
                yi += 1
    else:
        labels = {n["id"]: n["label"] for n in spec["nodes"]}
        for t in man.get("texts", []):
            if t["role"] == "node" and t["node"] in labels:
                exp.append(("node", labels[t["node"]], t["bbox_px"], False))
            elif t["role"] == "title":
                exp.append(("title", spec["title"], t["bbox_px"], False))
    return exp


def _ink_fraction(img, box, rotate=False, clear=False) -> float:
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    h, w = img.shape[:2]
    crop = img[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
    if crop.size == 0:
        return 0.0
    if clear:
        crop = ocr.clear_border_ink(crop)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return float((gray < 110).mean())


def _region_ocr(img, spec, man, ropts) -> list[dict]:
    import difflib

    hard, soft = [], []
    for role, expected, bb, numeric in _expected_region_texts(spec, man, ropts):
        pad = 3
        box = (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)
        toks = ocr.ocr_region(img, box, scale=3.0, psm=7, rotate=90 if role == "ylabel" else 0,
                              whitelist="0123456789.-" if numeric else None, clear_border=(role == "node"))
        got = " ".join(t.text for t in toks).strip()
        conf = float(np.mean([t.conf for t in toks])) if toks else 0.0
        if _ink_fraction(img, box, rotate=role == "ylabel", clear=(role == "node")) < 0.004:
            hard.append(f"{role}: expected {expected!r} but the region contains no text pixels")
            continue
        digits_only = None
        if numeric:
            got = re.sub(r"\s+", "", got).strip(".")
            try:
                ok = abs(float(got.replace(",", "")) - float(expected)) < 1e-6
            except ValueError:
                ok = False
            # OCR frequently drops a decimal point ("7.5" -> "75"); that alone is not evidence of a defect
            digits_only = re.sub(r"\D", "", got) == re.sub(r"\D", "", expected)
        else:
            ok = ocr.phrase_coverage(expected, toks) >= 0.99 or difflib.SequenceMatcher(
                None, norm_label(got), norm_label(expected)).ratio() >= 0.8
        if ok:
            continue
        sim = difflib.SequenceMatcher(None, norm_label(got), norm_label(expected)).ratio()
        item = f"{role}: expected {expected!r}, OCR read {got!r}"
        if got and conf >= 70 and (sim < 0.5 or numeric) and not digits_only:
            hard.append(item)
        else:
            soft.append(item)
    out = []
    if hard:
        out.append(_f(4, "ocr_text_mismatch", REJECT, "; ".join(hard[:6])))
    if soft:
        out.append(_f(4, "ocr_text_unconfirmed", FLAG, "; ".join(soft[:6])))
    return out


def _hex_bgr(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], dtype=np.int32)


def _pixel_bars(img, spec, man, ropts) -> list[dict]:
    out = []
    color = _hex_bgr(man.get("bar_color", spec["color"]))
    x0, y0, x1, y1 = (int(round(v)) for v in man["axes_bbox_px"])
    ya = man["y_axis"]
    span_px = ya["px_at_min"] - ya["px_at_max"]
    rng_data = ya["data_max"] - ya["data_min"]
    vmap = dict(zip(spec["categories"], spec["values"]))
    for xc in man["x_categories"]:
        c = xc["label"]
        if c in ropts.get("occluded_categories", []):
            continue
        x = int(round(xc["x_px"]))
        band = img[max(0, y0):y1 + 1, max(0, x - 4):x + 5].astype(np.int32)
        dist = np.abs(band - color).sum(axis=2)
        rows = np.where((dist < 60).any(axis=1))[0]
        if rows.size == 0:
            out.append(_f(4, "pixel_bars_present", REJECT, f"no bar pixels found for {c!r}"))
            continue
        top = y0 + int(rows.min())
        val = ya["data_min"] + (ya["px_at_min"] - top) / span_px * rng_data
        if abs(val - vmap[c]) > 0.02 * rng_data + 0.5:
            out.append(_f(4, "pixel_bar_height", REJECT,
                          f"bar {c!r} measures {val:.1f} in pixels, spec says {vmap[c]}"))
    return out


def _pixel_lines(img, spec, man, ropts) -> list[dict]:
    out = []
    all_pts = [(s["name"], _hex_bgr(s["color"]), p) for s in man.get("series", []) for p in s["points"]]

    def has_color(x, y, color, r=4, thr=90):
        win = img[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].astype(np.int32)
        return win.size > 0 and bool((np.abs(win - color).sum(axis=2) < thr).any())

    for s in man.get("series", []):
        color = _hex_bgr(s["color"])
        missing = []
        for p in s["points"]:
            x, y = int(round(p["x_px"])), int(round(p["y_px"]))
            if has_color(x, y, color):
                continue
            # explained occlusion: another series' marker drawn on top at (almost) the same place
            covered = any(n != s["name"] and abs(q["x_px"] - p["x_px"]) < 2 and abs(q["y_px"] - p["y_px"]) < 10
                          and has_color(x, y, c) for n, c, q in all_pts)
            if not covered:
                missing.append(p["period"])
        if missing:
            out.append(_f(4, "pixel_line_points", REJECT, f"series {s['name']!r}: no line pixels at {missing}"))
    return out


def _legit_texts(spec: dict, ropts: dict) -> set[str]:
    t = {norm_label(spec.get("title", ""))}
    if spec["chart"] in ("bar", "line"):
        t |= {norm_label(spec["x_label"]), norm_label(spec["y_label"])}
    return t


def _answer_strings(task: Task) -> list[str]:
    a = task.expected_answer
    if a is None:
        return []
    if isinstance(a, bool):
        return []
    if isinstance(a, (int, float)):
        return [_fmt(a), f"{float(a):.1f}"]
    if isinstance(a, list):
        return [" ".join(str(x) for x in a)] if task.task_category == "ranking" else []
    return [str(a)]


def _contains_answer(text: str, answer_strs: list[str]) -> bool:
    nt = norm_label(text)
    for a in answer_strs:
        na = norm_label(a)
        if not na:
            continue
        if re.search(rf"(?<![\w.]){re.escape(na)}(?![\w])", nt):
            return True
    return False


def _legit_boxes(task: Task, root: Path) -> list[list[float]]:
    """Pixel boxes where the render artifact says legitimate (spec-derived) text was drawn."""
    man_path = root / task.render_artifacts.get("manifest", "")
    if not man_path.is_file():
        return []
    man = json.loads(man_path.read_text())
    return [t["bbox_px"] for t in man.get("texts", []) if t["role"] not in ("annotation",)]


def _stray_text_tokens(img_path: Path, boxes: list[list[float]]) -> list:
    """Second OCR pass for text that the chart is NOT supposed to contain: legitimate text regions are
    whitened, long ruled lines (frames, axes, grid lines, box borders) are removed and only dark ink is
    kept, so boxed or overlaid annotations become readable."""
    img = cv2.imread(str(img_path))
    if img is None:
        return []
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ink = (gray < 100).astype(np.uint8) * 255
    for b in boxes:
        x0, y0, x1, y1 = (int(round(v)) for v in b)
        ink[max(0, y0 - 3):y1 + 4, max(0, x0 - 3):x1 + 4] = 0
    for k in ((35, 1), (1, 35)):
        lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, k))
        ink = cv2.subtract(ink, cv2.dilate(lines, np.ones((3, 3), np.uint8)))
    clean = cv2.cvtColor(255 - ink, cv2.COLOR_GRAY2BGR)
    return [t for t in ocr._ocr(clean, 2.0, 11) if t.conf >= 30]


def _ocr_leakage(task: Task, toks, root: Path | None = None) -> list[dict]:
    """Answer leakage: the answer is printed somewhere in the image *outside* every region where
    the chart legitimately shows text (tick labels, value labels, node labels, titles)."""
    if task.expected_answer is None or task.answer_type not in (A_NUMBER, A_LABEL):
        return []
    boxes = _legit_boxes(task, root) if root else []

    def inside(t) -> bool:
        cx, cy = (t.box[0] + t.box[2]) / 2, (t.box[1] + t.box[3]) / 2
        return any(b[0] - 4 <= cx <= b[2] + 4 and b[1] - 4 <= cy <= b[3] + 4 for b in boxes)

    stray = [t for t in toks if t.conf >= 30 and not inside(t)]
    if root is not None:
        stray += _stray_text_tokens(root / task.image_path, boxes)
    norm = [re.sub(r"[^a-z0-9.\-]", "", t.text.lower()).strip(".") for t in stray]
    if task.answer_type == A_NUMBER:
        keys = {_fmt(task.expected_answer), f"{float(task.expected_answer):.1f}",
                _fmt(abs(float(task.expected_answer)))}
        for k in keys:  # '%' and other punctuation are already stripped from OCR tokens
            if k.lower() in norm:
                return [_f(4, "ocr_answer_leakage", REJECT, f"answer value {k!r} is printed in the image")]
    else:
        words = [re.sub(r"[^a-z0-9.\-]", "", w.lower()) for w in str(task.expected_answer).split()]
        words = [w for w in words if len(w) >= 2]
        if words and sum(w in norm for w in words) / len(words) >= 0.66:
            return [_f(4, "ocr_answer_leakage", REJECT,
                       f"answer {task.expected_answer!r} is printed outside the chart's legitimate text")]
    return []


# ============================================================================ engine

def validate_task(task: Task, root: Path, use_ocr: bool = True, layers=(1, 2, 3, 4)) -> Task:
    t0 = time.perf_counter()
    findings: list[dict] = []
    if 1 in layers:
        findings += layer1_spec(task)
    hard_spec_fail = any(f["severity"] == REJECT and f["check"] in ("required_fields", "image_type")
                         for f in findings)
    if not hard_spec_fail:
        if 2 in layers:
            findings += layer2_render(task, root)
        if 3 in layers:
            findings += layer3_qa(task)
        if 4 in layers:
            findings += layer4_visual(task, root, use_ocr=use_ocr)
    if any(f["severity"] == REJECT for f in findings):
        status = REJECTED
    elif any(f["severity"] == FLAG for f in findings):
        status = FLAGGED
    else:
        status = PASS
    task.validation_status = status
    task.validation_log = findings + [
        {"layer": 0, "check": "summary", "severity": "info",
         "message": f"{status} in {1000 * (time.perf_counter() - t0):.0f} ms"}]
    return task
