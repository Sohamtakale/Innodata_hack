"""Flowchart generator: structured process graph -> Graphviz DOT -> PNG + SVG.

The graph (nodes, directed edges, decision labels) is the authoritative ground
truth. The SVG emitted by the *same* Graphviz invocation that produced the PNG
is kept as a render artifact so the validator can check that what was drawn
matches the specification (nodes, edges, labels).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from .domains import FLOW_DOMAINS

DOT_BIN = shutil.which("dot") or "dot"
DPI = 96
SVG_NS = "{http://www.w3.org/2000/svg}"


def make_flow_spec(rng: np.random.Generator, difficulty: str = "medium") -> dict:
    dom = FLOW_DOMAINS[rng.integers(len(FLOW_DOMAINS))]
    n_steps = int({"easy": rng.integers(3, 5), "medium": rng.integers(4, 7), "hard": rng.integers(6, 9)}[difficulty])
    n_dec = int({"easy": 1, "medium": rng.integers(1, 3), "hard": rng.integers(2, 4)}[difficulty])
    dec_idx = sorted(rng.choice(len(dom["decisions"]), size=n_dec, replace=False).tolist())
    chosen = [dom["decisions"][i] for i in dec_idx]
    side_for = {q: side for q, side, _ in chosen}
    after = {anchor: q for q, _, anchor in chosen}
    # every decision's anchor step is part of the main flow; the remaining steps are sampled
    anchors = list(after)
    rest = [s for s in dom["steps"] if s not in after]
    n_extra = max(0, n_steps - len(anchors))
    steps = anchors + [str(x) for x in rng.choice(rest, size=min(n_extra, len(rest)), replace=False)]
    steps.sort(key=dom["steps"].index)  # keep the natural process order of the domain
    ends = list(dom["ends"])

    nodes: list[dict] = []
    edges: list[dict] = []

    def add(label: str, kind: str) -> str:
        nid = f"n{len(nodes)}"
        nodes.append({"id": nid, "label": str(label), "kind": kind})
        return nid

    start = add(dom["start"], "start")
    main: list[tuple[str, str]] = []  # (node_id, kind)
    for s in steps:
        main.append((add(s, "process"), "process"))
        if s in after:  # the decision directly follows the step that produces its information
            main.append((add(after[s], "decision"), "decision"))
    success_end = add(ends[0], "end")
    main.append((success_end, "end"))

    prev = start
    alt_end_ids: dict[str, str] = {}
    pending_no: list[tuple[str, int]] = []  # decisions whose No-branch must be attached
    for idx, (nid, kind) in enumerate(main):
        edges.append({"src": prev, "dst": nid, "label": "Yes" if _kind(nodes, prev) == "decision" else ""})
        if kind == "decision":
            pending_no.append((nid, idx))
        prev = nid
    # attach No-branches
    for nid, idx in pending_no:
        mode = rng.choice(["side_to_end", "side_rejoin", "direct_end"], p=[0.45, 0.35, 0.2])
        if mode == "side_rejoin" and idx + 2 >= len(main) - 1:
            mode = "side_to_end"
        if mode in ("side_to_end", "side_rejoin"):
            side = add(side_for[_label(nodes, nid)], "process")
            edges.append({"src": nid, "dst": side, "label": "No"})
            if mode == "side_rejoin":
                # rejoin the main flow at (or one step after) the Yes-successor; graph stays a DAG
                target_idx = min(len(main) - 1, idx + 1 + int(rng.integers(0, 2)))
                edges.append({"src": side, "dst": main[target_idx][0], "label": ""})
            else:
                end_label = ends[1 + int(rng.integers(0, len(ends) - 1))]
                if end_label not in alt_end_ids:
                    alt_end_ids[end_label] = add(end_label, "end")
                edges.append({"src": side, "dst": alt_end_ids[end_label], "label": ""})
        else:
            end_label = ends[1 + int(rng.integers(0, len(ends) - 1))]
            if end_label not in alt_end_ids:
                alt_end_ids[end_label] = add(end_label, "end")
            edges.append({"src": nid, "dst": alt_end_ids[end_label], "label": "No"})

    return {
        "chart": "flowchart",
        "title": dom["title"],
        "nodes": nodes,
        "edges": edges,
        "start": start,
        "ends": [n["id"] for n in nodes if n["kind"] == "end"],
        "rankdir": "TB",
        "difficulty_level": difficulty,
        "fill": "#EAF2FB",
    }


def _label(nodes: list[dict], nid: str) -> str:
    return next(n["label"] for n in nodes if n["id"] == nid)


def _kind(nodes: list[dict], nid: str) -> str:
    return next(n["kind"] for n in nodes if n["id"] == nid)


SHAPES = {"start": "ellipse", "end": "ellipse", "process": "box", "decision": "diamond"}


def to_dot(spec: dict, opts: dict | None = None) -> str:
    opts = opts or {}
    rankdir = opts.get("rankdir", spec.get("rankdir", "TB"))
    fill = opts.get("fill", spec.get("fill", "#EAF2FB"))
    label_override = opts.get("defect_label_override", {})  # node_id -> shown label
    drop_nodes = set(opts.get("defect_drop_nodes", []))
    edges = opts.get("defect_edges", spec["edges"])
    nodes = list(spec["nodes"])
    if opts.get("node_order"):
        nodes = [nodes[i] for i in opts["node_order"]]
    lines = [
        "digraph G {",
        f'  graph [rankdir={rankdir}, splines=ortho, nodesep=0.5, ranksep=0.45, label="{spec["title"]}", '
        'labelloc=t, fontsize=20, fontname="DejaVu Sans", pad=0.3, bgcolor=white];',
        '  node [fontname="DejaVu Sans", fontsize=14, style="filled,rounded", penwidth=1.4];',
        '  edge [fontname="DejaVu Sans", fontsize=13, penwidth=1.3, arrowsize=0.9];',
    ]
    for n in nodes:
        if n["id"] in drop_nodes:
            continue
        shape = SHAPES[n["kind"]]
        style = '"filled"' if n["kind"] == "decision" else '"filled,rounded"'
        color = {"start": "#D5F5E3", "end": "#FADBD8", "decision": "#FEF9E7"}.get(n["kind"], fill)
        lab = label_override.get(n["id"], n["label"]).replace('"', "'")
        lines.append(f'  {n["id"]} [label="{lab}", shape={shape}, style={style}, fillcolor="{color}"];')
    for e in edges:
        if e["src"] in drop_nodes or e["dst"] in drop_nodes:
            continue
        lab = f' [xlabel="{e["label"]}"]' if e.get("label") else ""
        lines.append(f'  {e["src"]} -> {e["dst"]}{lab};')
    for i, txt in enumerate(opts.get("defect_extra_text", [])):
        lines.append(f'  note{i} [label="{txt}", shape=note, fillcolor="#FFFFFF", style=filled];')
    lines.append("}")
    return "\n".join(lines)


def render_flow(spec: dict, out_png: Path, out_svg: Path, out_manifest: Path, opts: dict | None = None) -> dict:
    dot = to_dot(spec, opts)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([DOT_BIN, "-Tpng", f"-Gdpi={DPI}", "-o", str(out_png)], input=dot.encode(), check=True)
    subprocess.run([DOT_BIN, "-Tsvg", "-o", str(out_svg)], input=dot.encode(), check=True)
    manifest = parse_svg(out_svg)
    manifest["chart"] = "flowchart"
    manifest["dot"] = dot
    out_manifest.write_text(json.dumps(manifest, indent=1))
    return manifest


def parse_svg(svg_path: Path, dpi: int = DPI) -> dict:
    """Recover nodes, edges, text and text pixel boxes from a Graphviz SVG (independent of the spec)."""
    root = ET.parse(svg_path).getroot()
    scale = dpi / 72.0
    tx, ty = 0.0, 0.0
    g0 = root.find(f"{SVG_NS}g")
    if g0 is not None and "translate(" in (g0.get("transform") or ""):
        tr = g0.get("transform").split("translate(")[1].split(")")[0].replace(",", " ").split()
        tx, ty = float(tr[0]), float(tr[1])

    def box(t) -> list[float]:
        x, y = float(t.get("x", 0)), float(t.get("y", 0))
        fs = float(t.get("font-size", 14))
        w = 0.62 * fs * len(t.text or "")
        return [round((x + tx - w / 2 - 3) * scale, 1), round((y + ty - 0.95 * fs) * scale, 1),
                round((x + tx + w / 2 + 3) * scale, 1), round((y + ty + 0.35 * fs) * scale, 1)]

    nodes, edges, other_text, text_boxes = {}, [], [], []
    for g in root.iter(f"{SVG_NS}g"):
        cls = g.get("class")
        title_el = g.find(f"{SVG_NS}title")
        title = title_el.text if title_el is not None else ""
        text_els = list(g.iter(f"{SVG_NS}text"))
        texts = [t.text or "" for t in text_els]
        if cls == "node":
            nodes[title] = " ".join(t.strip() for t in texts).strip()
            for t in text_els:
                text_boxes.append({"role": "node", "node": title, "text": t.text or "", "bbox_px": box(t)})
        elif cls == "edge":
            src, _, dst = title.partition("->")
            edges.append({"src": src.strip(), "dst": dst.strip(), "label": " ".join(texts).strip()})
        elif cls == "graph":
            for t in g.findall(f"{SVG_NS}text"):
                other_text.append(t.text or "")
                text_boxes.append({"role": "title", "text": t.text or "", "bbox_px": box(t)})
    return {"nodes": nodes, "edges": edges, "graph_text": other_text, "texts": text_boxes}
