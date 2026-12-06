"""Metamorphic consistency tests (PRD F7).

A metamorphic pair is (original task, transformed task) where the transform
changes the *presentation* but not the *information*. Each transform declares
the expected relation between the two answers explicitly. All question
categories in VisionStress v1 are presentation-invariant (no question refers to
a position, colour or orientation), so every relation below is
``identical_answer``; the relation table is still checked per question type so
that a future position-based category would be handled correctly rather than
silently mis-scored.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from PIL import Image

from .generate import render_spec
from .generators.domains import BAR_COLORS, LINE_COLORS
from .schema import G_METAMORPHIC, PENDING, Task
from .seeding import rng_for

TRANSFORMS = {
    "bar": ["resize", "translate", "recolor", "label_reposition", "category_reorder"],
    "line": ["resize", "translate", "recolor", "label_reposition"],
    "flowchart": ["translate", "layout_lr", "node_reorder", "recolor"],
}

# question categories whose answer *would* change under a transform (none in v1)
POSITION_DEPENDENT = {"category_reorder": set(), "layout_lr": set(), "node_reorder": set()}


def expected_relation(transform: str, category: str) -> str:
    if category in POSITION_DEPENDENT.get(transform, set()):
        return "answer_may_change"
    return "identical_answer"


def _shift_manifest(man: dict, dx: int, dy: int) -> dict:
    def sh(v, key):
        if key.startswith("x"):
            return v + dx
        if key.startswith("y"):
            return v + dy
        return v

    def walk(o, key=""):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if k == "bbox_px":
                    out[k] = [v[0] + dx, v[1] + dy, v[2] + dx, v[3] + dy]
                elif k == "axes_bbox_px":
                    out[k] = [v[0] + dx, v[1] + dy, v[2] + dx, v[3] + dy]
                elif k in ("x_px", "y_px"):
                    out[k] = sh(v, k)
                elif k in ("px_at_min", "px_at_max"):
                    out[k] = v + dy
                elif k == "image_size":
                    out[k] = v
                else:
                    out[k] = walk(v, k)
            return out
        if isinstance(o, list):
            return [walk(x, key) for x in o]
        return o

    return walk(man)


def make_pair(src: Task, transform: str, root: Path, rng) -> Task:
    t = Task.from_dict(copy.deepcopy(src.to_dict()))
    t.task_id = f"{src.task_id}__m-{transform}"
    t.group, t.parent_task_id, t.validation_status, t.validation_log = G_METAMORPHIC, src.task_id, PENDING, []
    spec = t.ground_truth["spec"]
    ropts = dict(t.ground_truth.get("render_opts") or {})
    params: dict = {}
    if transform == "resize":
        params["size_scale"] = float(rng.choice([0.75, 1.3]))
        ropts["size_scale"] = params["size_scale"]
    elif transform == "recolor":
        if spec["chart"] == "bar":
            params["color"] = str(rng.choice([c for c in BAR_COLORS if c != spec["color"]]))
            ropts["color"] = params["color"]
        elif spec["chart"] == "line":
            # every series gets a new colour, distinct from its original and from the other series. Unused palette
            # colours come first; when there are fewer of them than series, used colours are swapped between series.
            perm = [LINE_COLORS[i] for i in rng.permutation(len(LINE_COLORS))]
            order = [c for c in perm if c not in spec["colors"]] + [c for c in perm if c in spec["colors"]]
            new_cols: list[str] = []
            for orig in spec["colors"][:len(spec["series"])]:
                new_cols.append(next(c for c in order if c != orig and c not in new_cols))
            params["colors"] = new_cols
            ropts["colors"] = params["colors"]
        else:
            params["fill"] = str(rng.choice(["#E8F8F5", "#F4ECF7", "#FDF2E9"]))
            ropts["fill"] = params["fill"]
    elif transform == "label_reposition":
        if spec["chart"] == "bar":
            params["label_position"] = "inside"
            ropts["label_position"] = "inside"
        else:
            params["legend_side"] = "top"
            ropts["legend_side"] = "top"
    elif transform == "category_reorder":
        order = [int(i) for i in rng.permutation(len(spec["categories"]))]
        params["category_order"] = order
        ropts["category_order"] = order
    elif transform == "layout_lr":
        params["rankdir"] = "LR"
        ropts["rankdir"] = "LR"
    elif transform == "node_reorder":
        order = [int(i) for i in rng.permutation(len(spec["nodes"]))]
        params["node_order"] = order
        ropts["node_order"] = order
    t.ground_truth["render_opts"] = ropts
    img, arts = render_spec(spec, root, t.task_id, ropts)
    t.image_path, t.render_artifacts = img, arts
    if transform == "translate":
        dx, dy = int(rng.integers(40, 140)), int(rng.integers(30, 110))
        params = {"dx": dx, "dy": dy}
        im = Image.open(root / img).convert("RGB")
        canvas = Image.new("RGB", (im.width + 160, im.height + 120), "white")
        canvas.paste(im, (dx, dy))
        canvas.save(root / img)
        mp = root / arts["manifest"]
        mp.write_text(json.dumps(_shift_manifest(json.loads(mp.read_text()), dx, dy), indent=1))
    t.transformations = [{"type": f"metamorphic:{transform}", "params": params}]
    t.metamorphic = {"pair_id": src.task_id, "transform": transform,
                     "relation": expected_relation(transform, src.task_category)}
    return t


def build_metamorphic(valid_tasks: list[Task], root: Path, seed: int, per_family: int, transforms_per_task: int = 2,
                      log=print) -> list[Task]:
    out: list[Task] = []
    for fam in ("bar", "line", "flowchart"):
        ts = [t for t in valid_tasks if t.image_type == fam]
        rng = rng_for(seed, "meta-pick", fam)
        picked = [ts[i] for i in rng.permutation(len(ts))[:per_family]]
        for src in picked:
            trng = rng_for(seed, "meta", src.task_id)
            src_bytes = (Path(root) / src.image_path).read_bytes()
            made = 0
            for tr in trng.permutation(TRANSFORMS[fam]):
                if made == transforms_per_task:
                    break
                pair = make_pair(src, str(tr), root, trng)  # validated by the caller
                img = Path(root) / pair.image_path
                # A transform can be a no-op for a given chart (e.g. label repositioning on a chart without value
                # labels, or a node reorder Graphviz lays out identically). Such a "variant" would make
                # consistency trivially true, so it is discarded and the next transform is tried.
                if img.read_bytes() == src_bytes:
                    img.unlink()
                    continue
                out.append(pair)
                made += 1
        log(f"[metamorphic] {fam}: {len(picked)} tasks x {transforms_per_task} transforms")
    return out
