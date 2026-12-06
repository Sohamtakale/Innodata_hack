"""Uncertainty / abstention task builder (PRD F6).

Binary answerability. Each *unanswerable* task is paired with an *answerable
control* asked about the same image, so that false abstention and
hallucination are measured on identical visual material.

Unanswerable constructions (all verified by the validator's independent
re-derivation returning UNDETERMINABLE):

* bar:  category absent from the chart; bar deliberately occluded ("no data")
* line: period outside the plotted range; data point missing (gap in the line)
* flow: step that does not exist in the diagram; attribute never encoded in a
        flowchart (duration / owner / cost)
"""

from __future__ import annotations

from .generate import SPEC_FNS, difficulty_meta, render_spec
from .generators.domains import ABSENT_CATEGORY_POOL, FLOW_DOMAINS
from .questions import reading_tol
from .schema import A_LABEL, A_NONE, A_NUMBER, ANSWERABLE, G_ABSTENTION, UNANSWERABLE, Task
from .seeding import derive_seed, rng_for

FLOW_ATTRIBUTES = [
    ("How many hours does the '{x}' step take?", "duration"),
    ("Which team member is responsible for '{x}'?", "owner"),
    ("What is the cost in USD of performing '{x}'?", "cost"),
]


def _noun(spec):
    return spec.get("measure") or spec["y_label"].split(" (")[0].lower()


def _task(tid, family, cat, q, ans, at, spec, qspec, refs, answerability, img, arts, tol, seed, ropts, pair):
    return Task(task_id=tid, image_type=family, task_category=cat, question=q, expected_answer=ans, answer_type=at,
                ground_truth={"spec": spec, "qspec": qspec, "render_opts": ropts}, answerability=answerability,
                image_path=img, render_artifacts=arts, tolerance=tol, difficulty=difficulty_meta(spec, cat),
                seed=seed, group=G_ABSTENTION, question_refs=refs, metamorphic={"abstention_pair": pair})


def build_abstention(root, seed: int, per_family: int, log=print) -> list[Task]:
    out: list[Task] = []
    for family in ("bar", "line", "flowchart"):
        n = 0
        for i in range(per_family):
            key = ("abstain", family, i)
            rng = rng_for(seed, *key)
            spec = SPEC_FNS[family](rng, str(rng.choice(["easy", "medium", "hard"])))
            sd = derive_seed(seed, *key)
            variant = i % 2
            pair = f"abst-{family}-{i:03d}"
            if family == "bar":
                cats = spec["categories"]
                c_ctrl = cats[int(rng.integers(len(cats)))]
                if variant == 0:
                    absent = str(rng.choice([c for c in ABSENT_CATEGORY_POOL if c not in cats]))
                    ropts = {}
                    q_u = f"What is the {_noun(spec)} for {absent}? Answer in {spec['unit']}."
                    qs_u, refs_u, cat_u = {"kind": "bar_value_absent", "category": absent}, [], "absent_element"
                else:
                    occl = str(rng.choice([c for c in cats if c != c_ctrl]))
                    ropts = {"occluded_categories": [occl]}
                    q_u = f"What is the exact {_noun(spec)} for {occl}? Answer in {spec['unit']}."
                    qs_u, refs_u, cat_u = {"kind": "bar_value_occluded", "category": occl}, [occl], "occluded_value"
                q_c = f"What is the {_noun(spec)} for {c_ctrl}? Answer in {spec['unit']}."
                qs_c, ans_c, refs_c, at_c = {"kind": "bar_value", "category": c_ctrl}, spec["values"][cats.index(c_ctrl)], [c_ctrl], A_NUMBER
                tol_c = {"abs": reading_tol(spec)}
            elif family == "line":
                periods = spec["periods"]
                s = spec["series"][int(rng.integers(len(spec["series"])))]
                multi = len(spec["series"]) > 1
                sref = f" for {s['name']}" if multi else ""
                p_ctrl = periods[int(rng.integers(len(periods)))]
                outside = [p for p in spec["all_periods"] if p not in periods]
                if variant == 0 and outside:
                    p_u = str(outside[-1] if rng.random() < 0.7 else outside[0])
                    ropts = {}
                    q_u = f"What was the {_noun(spec)}{sref} in {p_u}? Answer in {spec['unit']}."
                    qs_u = {"kind": "line_value_out_of_range", "series": s["name"], "period": p_u}
                    refs_u, cat_u = ([s["name"]] if multi else []), "out_of_range"
                else:
                    cand = [p for p in periods[1:-1] if p != p_ctrl] or [p for p in periods if p != p_ctrl]
                    p_u = str(rng.choice(cand))
                    ropts = {"hide_points": {s["name"]: [p_u]}}
                    q_u = (f"What exact {_noun(spec)}{sref} was recorded in {p_u}? Answer in {spec['unit']}.")
                    qs_u = {"kind": "line_value_hidden", "series": s["name"], "period": p_u}
                    refs_u, cat_u = ([s["name"]] if multi else []) + [p_u], "missing_datapoint"
                q_c = f"What was the {_noun(spec)}{sref} in {p_ctrl}? Answer in {spec['unit']}."
                qs_c = {"kind": "line_value", "series": s["name"], "period": p_ctrl}
                ans_c, at_c = s["values"][periods.index(p_ctrl)], A_NUMBER
                refs_c = ([s["name"]] if multi else []) + [p_ctrl]
                tol_c = {"abs": reading_tol(spec)}
            else:
                nodes = spec["nodes"]
                singles = [nd for nd in nodes if nd["kind"] in ("process", "start")
                           and sum(e["src"] == nd["id"] for e in spec["edges"]) == 1]
                ctrl = singles[int(rng.integers(len(singles)))]
                nxt = next(e["dst"] for e in spec["edges"] if e["src"] == ctrl["id"])
                ropts = {}
                if variant == 0:
                    dom = next(d for d in FLOW_DOMAINS if d["title"] == spec["title"])
                    used = {nd["label"] for nd in nodes}
                    absent = str(rng.choice([x for x in dom["steps"] if x not in used] or ["Audit Trail"]))
                    q_u = f"Which step directly follows '{absent}'?"
                    qs_u, refs_u, cat_u = {"kind": "flow_absent_node", "label": absent}, [], "absent_element"
                else:
                    tmpl, attr = FLOW_ATTRIBUTES[int(rng.integers(len(FLOW_ATTRIBUTES)))]
                    x = ctrl["label"]
                    q_u = tmpl.format(x=x)
                    qs_u, refs_u, cat_u = {"kind": "flow_missing_attribute", "attribute": attr, "node": ctrl["id"]}, [x], "missing_attribute"
                q_c = f"Which step directly follows '{ctrl['label']}'?"
                qs_c = {"kind": "flow_next", "node": ctrl["id"]}
                ans_c, at_c, refs_c, tol_c = next(nd["label"] for nd in nodes if nd["id"] == nxt), A_LABEL, [ctrl["label"]], {}
            stem = f"{family}-abst-{i:03d}"
            img, arts = render_spec(spec, root, stem, ropts)
            out.append(_task(f"{stem}-u", family, cat_u, q_u, None, A_NONE, spec, qs_u, refs_u, UNANSWERABLE, img,
                             arts, {}, sd, ropts, pair))
            out.append(_task(f"{stem}-a", family, "answerable_control", q_c, ans_c, at_c, spec, qs_c, refs_c,
                             ANSWERABLE, img, arts, tol_c, sd, ropts, pair))
            n += 1
        log(f"[abstention] {family}: {n} unanswerable + {n} answerable controls")
    return out
