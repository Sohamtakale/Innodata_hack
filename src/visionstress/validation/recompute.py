"""Independent re-derivation of expected answers.

Deliberately shares no code with ``questions.py``: charts are recomputed with
numpy, flowcharts with networkx. A disagreement between the two
implementations, or between either and the stored answer key, means the task
is defective.

Returns ``UNDETERMINABLE`` when the question cannot be answered from the
specification + render options (i.e. the task is genuinely unanswerable).
"""

from __future__ import annotations

import networkx as nx
import numpy as np


class _Undeterminable:
    def __repr__(self) -> str:
        return "UNDETERMINABLE"


UNDETERMINABLE = _Undeterminable()


class InvalidReference(Exception):
    """The question refers to an element that does not exist in the specification."""


def _graph(spec: dict) -> nx.DiGraph:
    g = nx.DiGraph()
    for n in spec["nodes"]:
        g.add_node(n["id"], label=n["label"], kind=n["kind"])
    for e in spec["edges"]:
        g.add_edge(e["src"], e["dst"], label=e.get("label", ""))
    return g


def _label(g: nx.DiGraph, nid: str) -> str:
    if nid not in g:
        raise InvalidReference(f"node {nid!r} not in graph")
    return g.nodes[nid]["label"]


def recompute(spec: dict, qspec: dict, render_opts: dict | None = None):
    render_opts = render_opts or {}
    k = qspec["kind"]
    if spec["chart"] == "bar":
        cats = list(spec["categories"])
        v = np.asarray(spec["values"], dtype=float)

        def val(c):
            if c not in cats:
                raise InvalidReference(f"category {c!r} not in chart")
            return float(v[cats.index(c)])

        if k == "bar_value":
            return val(qspec["category"])
        if k == "bar_argmax":
            return cats[int(np.argmax(v))]
        if k == "bar_argmin":
            return cats[int(np.argmin(v))]
        if k == "bar_diff":
            return val(qspec["a"]) - val(qspec["b"])
        if k == "bar_range":
            return float(v.max() - v.min())
        if k == "bar_pct":
            a, b = val(qspec["a"]), val(qspec["b"])
            return float(np.round((b - a) / a * 100.0, 1))
        if k == "bar_rank":
            return [cats[i] for i in np.argsort(-v, kind="stable")]
        if k in ("bar_value_absent",):
            if qspec["category"] in cats:
                return val(qspec["category"])
            return UNDETERMINABLE
        if k == "bar_value_occluded":
            c = qspec["category"]
            if c in render_opts.get("occluded_categories", []):
                return UNDETERMINABLE
            return val(c)
    elif spec["chart"] == "line":
        periods = list(spec["periods"])
        ser = {s["name"]: np.asarray(s["values"], dtype=float) for s in spec["series"]}

        def series(name):
            if name not in ser:
                raise InvalidReference(f"series {name!r} not in chart")
            return ser[name]

        def pidx(p):
            if p not in periods:
                raise InvalidReference(f"period {p!r} not in chart")
            return periods.index(p)

        if k == "line_value":
            return float(series(qspec["series"])[pidx(qspec["period"])])
        if k == "line_change":
            s = series(qspec["series"])
            return float(s[pidx(qspec["p2"])] - s[pidx(qspec["p1"])])
        if k == "line_peak":
            return periods[int(np.argmax(series(qspec["series"])))]
        if k == "line_trough":
            return periods[int(np.argmin(series(qspec["series"])))]
        if k == "line_top_series":
            i = pidx(qspec["period"])
            names = list(ser)
            return names[int(np.argmax([ser[n][i] for n in names]))]
        if k == "line_largest_change":
            d = np.diff(series(qspec["series"]))
            i = int(np.argmin(d)) if qspec["direction"] == "decrease" else int(np.argmax(d))
            return [periods[i], periods[i + 1]]
        if k == "line_monotonic_up":
            s = series(qspec["series"])
            seg = s[pidx(qspec["p1"]): pidx(qspec["p2"]) + 1]
            return bool(np.all(np.diff(seg) > 0))
        if k == "line_value_out_of_range":
            if qspec["period"] in periods:
                return float(series(qspec["series"])[pidx(qspec["period"])])
            return UNDETERMINABLE
        if k == "line_value_hidden":
            hidden = render_opts.get("hide_points", {}).get(qspec["series"], [])
            if qspec["period"] in hidden:
                # render_line drops both the marker and the value label of hidden points
                return UNDETERMINABLE
            return float(series(qspec["series"])[pidx(qspec["period"])])
    else:
        g = _graph(spec)
        by_label = {d["label"]: n for n, d in g.nodes(data=True)}
        if k == "flow_next":
            succ = list(g.successors(qspec["node"])) if qspec["node"] in g else None
            if succ is None:
                raise InvalidReference(qspec["node"])
            return _label(g, succ[0]) if len(succ) == 1 else UNDETERMINABLE
        if k == "flow_prev":
            if qspec["node"] not in g:
                raise InvalidReference(qspec["node"])
            pred = list(g.predecessors(qspec["node"]))
            return _label(g, pred[0]) if len(pred) == 1 else UNDETERMINABLE
        if k == "flow_branch":
            if qspec["node"] not in g:
                raise InvalidReference(qspec["node"])
            for _, dst, lab in g.out_edges(qspec["node"], data="label"):
                if lab == qspec["branch"]:
                    return _label(g, dst)
            return UNDETERMINABLE
        if k == "flow_reach":
            for n in (qspec["a"], qspec["b"]):
                if n not in g:
                    raise InvalidReference(n)
            return bool(nx.has_path(g, qspec["a"], qspec["b"]))
        if k == "flow_path":
            paths = list(nx.all_simple_paths(g, qspec["a"], qspec["b"]))
            if len(paths) != 1:
                return UNDETERMINABLE
            return [_label(g, n) for n in paths[0]]
        if k == "flow_count_decisions":
            return sum(1 for _, d in g.nodes(data=True) if d["kind"] == "decision")
        if k == "flow_count_ends":
            return sum(1 for n in g if g.out_degree(n) == 0)
        if k == "flow_absent_node":
            if qspec["label"] in by_label:
                return _label(g, list(g.successors(by_label[qspec["label"]]))[0])
            return UNDETERMINABLE
        if k == "flow_missing_attribute":
            # flowcharts encode structure only; durations / owners / costs are never drawn
            return UNDETERMINABLE
    raise ValueError(f"unknown qspec kind {k!r} for chart {spec['chart']!r}")

