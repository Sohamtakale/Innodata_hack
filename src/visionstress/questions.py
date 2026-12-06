"""Question + expected-answer generation from structured specs (PRD F1/F2).

Each question carries a machine-readable ``qspec`` (kind + parameters) so the
validator can recompute the answer with an *independent* implementation
(``validation/qa.py``). No LLM is involved in producing answer keys.

Numeric tolerances follow the visual information actually available:
* value labels printed on the chart -> exact (+-0.5 for integer data),
* no value labels -> reading tolerance of 3% of the axis range; derived
  quantities (differences, % change) get the tolerance obtained by propagating
  the reading uncertainty through the calculation (corner analysis).
Ordinal questions (max, ranking, peak, ...) are only emitted when every
relevant gap exceeds twice the reading tolerance, i.e. when the answer is
visually unambiguous.
"""

from __future__ import annotations

import itertools
from typing import Callable

import numpy as np

from .schema import A_BOOL, A_LABEL, A_LIST, A_NUMBER

BAR_CATEGORIES = ["value_extraction", "max_min", "comparison", "difference", "percentage_change", "ranking"]
LINE_CATEGORIES = ["value_extraction", "trend_period", "peak_detection", "series_comparison",
                   "rate_of_change", "trend_reasoning"]
FLOW_CATEGORIES = ["next_step", "decision_branch", "connectivity", "path_trace", "structural", "predecessor"]
CATEGORIES = {"bar": BAR_CATEGORIES, "line": LINE_CATEGORIES, "flowchart": FLOW_CATEGORIES}


# --------------------------------------------------------------------------- numeric helpers

def reading_tol(spec: dict) -> float:
    if spec.get("show_value_labels"):
        return 0.5
    return round(0.03 * (spec["y_max"] - spec["y_min"]), 3)


def pct_change(a: float, b: float) -> float:
    """Percentage change from a to b."""
    return round((b - a) / a * 100.0, 1)


def propagated_tol(f: Callable[..., float], args: list[float], tol: float, rounding: float = 0.0) -> float:
    base = f(*args)
    worst = 0.0
    for signs in itertools.product((-1, 1), repeat=len(args)):
        try:
            v = f(*[a + s * tol for a, s in zip(args, signs)])
        except ZeroDivisionError:
            continue
        worst = max(worst, abs(v - base))
    return round(worst + rounding, 3)


def _qa(category, question, answer, answer_type, qspec, refs, tol=None):
    d = {"task_category": category, "question": question, "expected_answer": answer,
         "answer_type": answer_type, "qspec": qspec, "question_refs": refs, "tolerance": {}}
    if tol is not None:
        d["tolerance"] = {"abs": tol}
    return d


def _ylabel_noun(spec: dict) -> str:
    return spec.get("measure") or spec["y_label"].split(" (")[0].lower()


# --------------------------------------------------------------------------- bar

def bar_questions(spec: dict, rng: np.random.Generator) -> dict[str, list[dict]]:
    cats, vals = spec["categories"], spec["values"]
    tol = reading_tol(spec)
    unit = spec["unit"]
    xn = spec["x_label"].lower()
    vmap = dict(zip(cats, vals))
    out: dict[str, list[dict]] = {k: [] for k in BAR_CATEGORIES}
    order = sorted(cats, key=lambda c: -vmap[c])
    gaps = [vmap[order[i]] - vmap[order[i + 1]] for i in range(len(order) - 1)]

    c = cats[int(rng.integers(len(cats)))]
    out["value_extraction"].append(_qa(
        "value_extraction", f"What is the {_ylabel_noun(spec)} for {c}? Answer in {unit}.", vmap[c], A_NUMBER,
        {"kind": "bar_value", "category": c}, [c], tol))

    if gaps[0] > 2 * tol:
        out["max_min"].append(_qa("max_min", f"Which {xn} has the highest {_ylabel_noun(spec)}?", order[0], A_LABEL,
                                  {"kind": "bar_argmax"}, []))
    if gaps[-1] > 2 * tol:
        out["max_min"].append(_qa("max_min", f"Which {xn} has the lowest {_ylabel_noun(spec)}?", order[-1], A_LABEL,
                                  {"kind": "bar_argmin"}, []))

    a, b = (str(x) for x in rng.choice(cats, size=2, replace=False))
    if vmap[a] < vmap[b]:
        a, b = b, a
    out["comparison"].append(_qa(
        "comparison", f"How much higher is the {_ylabel_noun(spec)} for {a} than for {b}? Answer in {unit}.",
        vmap[a] - vmap[b], A_NUMBER, {"kind": "bar_diff", "a": a, "b": b}, [a, b],
        propagated_tol(lambda x, y: x - y, [vmap[a], vmap[b]], tol)))

    out["difference"].append(_qa(
        "difference", f"What is the difference between the highest and the lowest {_ylabel_noun(spec)} "
                      f"shown in the chart? Answer in {unit}.",
        max(vals) - min(vals), A_NUMBER, {"kind": "bar_range"}, [],
        propagated_tol(lambda x, y: x - y, [max(vals), min(vals)], tol)))

    if spec["x_label"] == "Month":
        i = int(rng.integers(0, len(cats) - 1))
        a, b = cats[i], cats[i + 1]
        q = (f"What was the percentage change in the {_ylabel_noun(spec)} from {a} to {b}? "
             "Answer as a percentage rounded to one decimal place (negative for a decrease).")
    else:
        a, b = (str(x) for x in rng.choice(cats, size=2, replace=False))
        q = (f"By what percentage does the {_ylabel_noun(spec)} for {b} differ from that for {a}? "
             f"Compute (({b} - {a}) / {a}) x 100 and round to one decimal place.")
    out["percentage_change"].append(_qa(
        "percentage_change", q, pct_change(vmap[a], vmap[b]), A_NUMBER, {"kind": "bar_pct", "a": a, "b": b},
        [a, b], propagated_tol(lambda x, y: (y - x) / x * 100, [vmap[a], vmap[b]], tol, rounding=0.15)))

    if min(gaps) > 2 * tol:
        out["ranking"].append(_qa("ranking", f"Rank all {xn}s from highest to lowest {_ylabel_noun(spec)}.",
                                  order, A_LIST, {"kind": "bar_rank"}, []))
    return out


# --------------------------------------------------------------------------- line

def line_questions(spec: dict, rng: np.random.Generator) -> dict[str, list[dict]]:
    periods = spec["periods"]
    series = spec["series"]
    tol = reading_tol(spec)
    unit = spec["unit"]
    xn = spec["x_label"].lower()
    out: dict[str, list[dict]] = {k: [] for k in LINE_CATEGORIES}
    s = series[int(rng.integers(len(series)))]
    name, v = s["name"], s["values"]
    multi = len(series) > 1
    sref = f" for {name}" if multi else ""
    srefs = [name] if multi else []  # single-series charts never name the series in the question

    i = int(rng.integers(len(periods)))
    out["value_extraction"].append(_qa(
        "value_extraction", f"What was the {_ylabel_noun(spec)}{sref} in {periods[i]}? Answer in {unit}.", v[i],
        A_NUMBER, {"kind": "line_value", "series": name, "period": periods[i]}, srefs + [periods[i]], tol))

    diffs = [v[k + 1] - v[k] for k in range(len(v) - 1)]
    for direction in ("decrease", "increase"):
        cand = [d for d in diffs if (d < 0 if direction == "decrease" else d > 0)]
        if not cand:
            continue
        ranked = sorted(diffs, key=lambda d: d if direction == "decrease" else -d)
        best = ranked[0]
        margin = abs(ranked[0] - ranked[1]) if len(ranked) > 1 else 1e9
        if margin > 2 * tol and abs(best) > 2 * tol:
            k = diffs.index(best)
            out["trend_period"].append(_qa(
                "trend_period",
                f"Between which two consecutive {xn}s did{(' ' + name) if multi else ' the ' + _ylabel_noun(spec)} "
                f"show the largest {direction}? Answer with the two {xn} labels in chronological order.",
                [periods[k], periods[k + 1]], A_LIST,
                {"kind": "line_largest_change", "series": name, "direction": direction}, srefs))

    order = sorted(range(len(v)), key=lambda k: -v[k])
    if v[order[0]] - v[order[1]] > 2 * tol:
        out["peak_detection"].append(_qa(
            "peak_detection", f"In which {xn} did {name if multi else 'the ' + _ylabel_noun(spec)} reach its highest "
                              "value?", periods[order[0]], A_LABEL, {"kind": "line_peak", "series": name}, srefs))
    if v[order[-2]] - v[order[-1]] > 2 * tol:
        out["peak_detection"].append(_qa(
            "peak_detection", f"In which {xn} did {name if multi else 'the ' + _ylabel_noun(spec)} reach its lowest "
                              "value?", periods[order[-1]], A_LABEL, {"kind": "line_trough", "series": name}, srefs))

    if multi:
        for k in rng.permutation(len(periods)):
            col = sorted(((s2["values"][k], s2["name"]) for s2 in series), reverse=True)
            if col[0][0] - col[1][0] > 2 * tol:
                out["series_comparison"].append(_qa(
                    "series_comparison", f"Which series had the highest {_ylabel_noun(spec)} in {periods[k]}?",
                    col[0][1], A_LABEL, {"kind": "line_top_series", "period": periods[int(k)]}, [periods[int(k)]]))
                break

    a, b = sorted(int(x) for x in rng.choice(len(periods), size=2, replace=False))
    out["rate_of_change"].append(_qa(
        "rate_of_change",
        f"By how much did the {_ylabel_noun(spec)}{sref} change from {periods[a]} to {periods[b]}? "
        f"Answer in {unit} (negative for a decrease).",
        v[b] - v[a], A_NUMBER, {"kind": "line_change", "series": name, "p1": periods[a], "p2": periods[b]},
        srefs + [periods[a], periods[b]], propagated_tol(lambda x, y: y - x, [v[a], v[b]], tol)))

    windows = []
    for w in range(3, min(6, len(periods)) + 1):
        for st in range(0, len(periods) - w + 1):
            seg = diffs[st:st + w - 1]
            if all(abs(d) > 2 * tol for d in seg):
                windows.append((st, st + w - 1, all(d > 0 for d in seg)))
    if windows:
        yes = [w for w in windows if w[2]]
        no = [w for w in windows if not w[2]]
        pool = yes if (yes and (not no or rng.random() < 0.5)) else no
        st, en, ans = pool[int(rng.integers(len(pool)))]
        out["trend_reasoning"].append(_qa(
            "trend_reasoning",
            f"Did {name if multi else 'the ' + _ylabel_noun(spec)} increase in every {xn} from {periods[st]} to "
            f"{periods[en]}? Answer yes or no.", bool(ans), A_BOOL,
            {"kind": "line_monotonic_up", "series": name, "p1": periods[st], "p2": periods[en]},
            srefs + [periods[st], periods[en]]))
    return out


# --------------------------------------------------------------------------- flowchart

def _succ(spec, nid):
    return [e for e in spec["edges"] if e["src"] == nid]


def _pred(spec, nid):
    return [e for e in spec["edges"] if e["dst"] == nid]


def _lab(spec, nid):
    return next(n["label"] for n in spec["nodes"] if n["id"] == nid)


def _reach(spec, a):
    seen, stack = {a}, [a]
    while stack:
        x = stack.pop()
        for e in _succ(spec, x):
            if e["dst"] not in seen:
                seen.add(e["dst"])
                stack.append(e["dst"])
    return seen


def _all_paths(spec, a, b, path=None):
    path = (path or []) + [a]
    if a == b:
        return [path]
    res = []
    for e in _succ(spec, a):
        if e["dst"] not in path:
            res.extend(_all_paths(spec, e["dst"], b, path))
    return res


def flow_questions(spec: dict, rng: np.random.Generator) -> dict[str, list[dict]]:
    nodes = spec["nodes"]
    kind = {n["id"]: n["kind"] for n in nodes}
    out: dict[str, list[dict]] = {k: [] for k in FLOW_CATEGORIES}

    singles = [n["id"] for n in nodes if kind[n["id"]] in ("process", "start") and len(_succ(spec, n["id"])) == 1]
    if singles:
        x = singles[int(rng.integers(len(singles)))]
        nxt = _succ(spec, x)[0]["dst"]
        out["next_step"].append(_qa("next_step", f"Which step directly follows '{_lab(spec, x)}'?",
                                    _lab(spec, nxt), A_LABEL, {"kind": "flow_next", "node": x}, [_lab(spec, x)]))

    decs = [n["id"] for n in nodes if kind[n["id"]] == "decision"]
    if decs:
        d = decs[int(rng.integers(len(decs)))]
        branch = str(rng.choice(["Yes", "No"]))
        tgt = next(e["dst"] for e in _succ(spec, d) if e["label"] == branch)
        out["decision_branch"].append(_qa(
            "decision_branch", f"At the decision '{_lab(spec, d)}', which step comes next when the answer is "
                               f"'{branch}'?", _lab(spec, tgt), A_LABEL,
            {"kind": "flow_branch", "node": d, "branch": branch}, [_lab(spec, d)]))

    ids = [n["id"] for n in nodes]
    pairs_yes, pairs_no = [], []
    for a in ids:
        r = _reach(spec, a)
        for b in ids:
            if a == b or b in [e["dst"] for e in _succ(spec, a)]:
                continue  # skip trivial direct edges
            (pairs_yes if b in r else pairs_no).append((a, b))
    pool = pairs_yes if (pairs_yes and (not pairs_no or rng.random() < 0.5)) else pairs_no
    if pool:
        a, b = pool[int(rng.integers(len(pool)))]
        out["connectivity"].append(_qa(
            "connectivity", f"Following the arrows, is it possible to reach '{_lab(spec, b)}' starting from "
                            f"'{_lab(spec, a)}'? Answer yes or no.", b in _reach(spec, a), A_BOOL,
            {"kind": "flow_reach", "a": a, "b": b}, [_lab(spec, a), _lab(spec, b)]))

    uniq = [e for e in spec["ends"] if len(_all_paths(spec, spec["start"], e)) == 1]
    if uniq:
        e = uniq[int(rng.integers(len(uniq)))]
        path = _all_paths(spec, spec["start"], e)[0]
        out["path_trace"].append(_qa(
            "path_trace", f"List, in order, every step on the path from '{_lab(spec, spec['start'])}' to "
                          f"'{_lab(spec, e)}', including both endpoints and any decision points.",
            [_lab(spec, p) for p in path], A_LIST, {"kind": "flow_path", "a": spec["start"], "b": e},
            [_lab(spec, e)]))

    if rng.random() < 0.5:
        out["structural"].append(_qa("structural", "How many decision points (diamond-shaped nodes) does the "
                                                   "flowchart contain?", len(decs), A_NUMBER,
                                     {"kind": "flow_count_decisions"}, [], 0))
    else:
        out["structural"].append(_qa("structural", "How many distinct end states (terminal nodes with no outgoing "
                                                   "arrows) does the flowchart have?", len(spec["ends"]), A_NUMBER,
                                     {"kind": "flow_count_ends"}, [], 0))

    unique_pred = [n for n in ids if len(_pred(spec, n)) == 1 and kind[n] != "start"
                   and kind[_pred(spec, n)[0]["src"]] != "start"]
    if unique_pred:
        x = unique_pred[int(rng.integers(len(unique_pred)))]
        p = _pred(spec, x)[0]["src"]
        out["predecessor"].append(_qa("predecessor", f"Which step comes immediately before '{_lab(spec, x)}'?",
                                      _lab(spec, p), A_LABEL, {"kind": "flow_prev", "node": x}, [_lab(spec, x)]))
    return out


QUESTION_FNS = {"bar": bar_questions, "line": line_questions, "flowchart": flow_questions}
