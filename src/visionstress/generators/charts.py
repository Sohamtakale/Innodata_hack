"""Bar-chart and line-chart generators.

Generation principle (PRD F1): the structured *spec* is produced first; the
image is rendered from the spec; questions and answers are later derived from
the same spec. Rendering also emits a *render manifest*: a machine-readable
record of what was actually drawn (text boxes, bar rectangles, point pixels),
used by the rendering-validation layer.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .domains import BAR_COLORS, BAR_DOMAINS, LINE_COLORS, LINE_DOMAINS  # noqa: E402

DPI = 100
BASE_FIGSIZE = (8.0, 5.0)
FONT = {"family": "DejaVu Sans"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "axes.titlesize": 15,
                     "axes.labelsize": 13, "xtick.labelsize": 12, "ytick.labelsize": 12,
                     "legend.fontsize": 11})


# --------------------------------------------------------------------------- helpers

def nice_axis(max_value: float, target_ticks: int = 6) -> tuple[float, float]:
    """Return (axis_max, tick_step) with a 'nice' step (1, 2, 2.5, 5 x 10^k)."""
    raw = max_value * 1.12 / target_ticks
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    axis_max = math.ceil(max_value * 1.08 / step) * step
    if axis_max <= max_value:
        axis_max += step
    return float(axis_max), float(step)


def _fmt_num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def _bbox_px(artist, renderer, height: int) -> list[float]:
    bb = artist.get_window_extent(renderer)
    return [round(bb.x0, 1), round(height - bb.y1, 1), round(bb.x1, 1), round(height - bb.y0, 1)]


def _text_entry(role: str, artist, renderer, height: int, **extra) -> dict | None:
    txt = artist.get_text() if hasattr(artist, "get_text") else ""
    if not txt or not artist.get_visible():
        return None
    return {"role": role, "text": txt, "bbox_px": _bbox_px(artist, renderer, height), **extra}


def _common_manifest(fig, ax, renderer) -> dict:
    W, H = fig.canvas.get_width_height()
    texts = []
    for role, art in (("title", ax.title), ("xlabel", ax.xaxis.label), ("ylabel", ax.yaxis.label)):
        e = _text_entry(role, art, renderer, H)
        if e:
            texts.append(e)
    for lab in ax.get_xticklabels():
        e = _text_entry("xtick", lab, renderer, H)
        if e:
            texts.append(e)
    for lab in ax.get_yticklabels():
        e = _text_entry("ytick", lab, renderer, H)
        if e:
            texts.append(e)
    for t in ax.texts:
        e = _text_entry(t.get_gid() or "annotation", t, renderer, H)
        if e:
            texts.append(e)
    leg = ax.get_legend()
    if leg:
        for t in leg.get_texts():
            e = _text_entry("legend", t, renderer, H)
            if e:
                texts.append(e)
    ylo, yhi = ax.get_ylim()
    px_lo = H - ax.transData.transform((0, ylo))[1]
    px_hi = H - ax.transData.transform((0, yhi))[1]
    return {
        "image_size": [W, H],
        "axes_bbox_px": _bbox_px(ax.patch, renderer, H),
        "y_axis": {"data_min": ylo, "data_max": yhi, "px_at_min": round(px_lo, 2), "px_at_max": round(px_hi, 2)},
        "texts": texts,
    }


def _finish(fig, out_png: Path, out_manifest: Path, manifest: dict) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=DPI, facecolor="white")
    plt.close(fig)
    out_manifest.write_text(json.dumps(manifest, indent=1))


# --------------------------------------------------------------------------- bar charts

def make_bar_spec(rng: np.random.Generator, difficulty: str = "medium") -> dict:
    dom = BAR_DOMAINS[rng.integers(len(BAR_DOMAINS))]
    n = {"easy": rng.integers(4, 6), "medium": rng.integers(5, 7), "hard": rng.integers(6, 9)}[difficulty]
    n = int(n)
    if dom.get("ordered"):
        start = int(rng.integers(0, len(dom["categories"]) - n + 1))
        cats = dom["categories"][start:start + n]
    else:
        cats = list(rng.choice(dom["categories"], size=n, replace=False))
    magnitude = int(rng.choice(dom["magnitudes"]))
    # distinct values with a minimum gap so ordinal questions stay unambiguous
    for _ in range(200):
        vals = sorted(set(int(v) for v in rng.integers(int(magnitude * 0.15), magnitude, size=n)))
        if len(vals) < n:
            continue
        gaps = np.diff(sorted(vals))
        if gaps.min() >= max(2, magnitude * 0.035):
            break
    vals = [int(v) for v in rng.permutation(vals)]
    axis_max, step = nice_axis(max(vals))
    show_labels = bool(rng.random() < {"easy": 0.9, "medium": 0.6, "hard": 0.25}[difficulty])
    return {
        "chart": "bar",
        "title": dom["title"],
        "x_label": dom["x_label"],
        "y_label": dom["y_label"],
        "measure": dom["measure"],
        "unit": dom["unit"],
        "categories": [str(c) for c in cats],
        "values": vals,
        "y_min": 0.0,
        "y_max": axis_max,
        "y_tick_step": step,
        "show_value_labels": show_labels,
        "color": BAR_COLORS[int(rng.integers(len(BAR_COLORS)))],
        "difficulty_level": difficulty,
    }


def render_bar(spec: dict, out_png: Path, out_manifest: Path, opts: dict | None = None) -> dict:
    """Render a bar chart. ``opts`` holds semantics-preserving render variations
    (metamorphic transforms) *and* defect overrides (planted-defect suite)."""
    opts = opts or {}
    scale = opts.get("size_scale", 1.0)
    fig, ax = plt.subplots(figsize=(BASE_FIGSIZE[0] * scale, BASE_FIGSIZE[1] * scale), dpi=DPI)
    cats = list(spec["categories"])
    vals = list(spec["values"])
    order = opts.get("category_order")
    if order:
        cats = [spec["categories"][i] for i in order]
        vals = [spec["values"][i] for i in order]
    # --- defect overrides
    tick_factor = opts.get("defect_tick_scale", 1.0)
    drop = set(opts.get("defect_drop_categories", []))
    label_override = opts.get("defect_tick_label_override", {})  # {orig: shown}
    color = opts.get("color", spec["color"])
    occluded = set(opts.get("occluded_categories", []))  # abstention: value deliberately withheld
    xs = np.arange(len(cats))
    heights = [0 if (c in drop or c in occluded) else v for c, v in zip(cats, vals)]
    bars = ax.bar(xs, heights, color=color, width=0.62, zorder=3)
    for c, x in zip(cats, xs):
        if c in occluded:
            ax.bar([x], [spec["y_max"]], width=0.62, color="#eeeeee", hatch="//", edgecolor="#bbbbbb", zorder=2)
            t = ax.text(x, spec["y_max"] * 0.5, "no data", ha="center", va="center", rotation=90, fontsize=11,
                        color="#666666", zorder=4)
            t.set_gid("occlusion")
    ax.set_xticks(xs)
    ax.set_xticklabels([label_override.get(c, c) for c in cats])
    ax.set_ylim(spec["y_min"], spec["y_max"])
    ticks = np.arange(spec["y_min"], spec["y_max"] + spec["y_tick_step"] / 2, spec["y_tick_step"])
    ax.set_yticks(ticks)
    ax.set_yticklabels([_fmt_num(round(t * tick_factor, 6)) for t in ticks])
    ax.grid(axis="y", color="#dddddd", zorder=0)
    ax.set_axisbelow(True)
    ax.set_title(opts.get("defect_title", spec["title"]))
    ax.set_xlabel(opts.get("defect_x_label", spec["x_label"]))
    ax.set_ylabel(opts.get("defect_y_label", spec["y_label"]))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    if spec.get("show_value_labels") and not opts.get("hide_value_labels"):
        pos = opts.get("label_position", "above")
        for c, v, b in zip(cats, vals, bars):
            if c in drop or c in occluded:
                continue
            if pos == "inside" and v > spec["y_max"] * 0.12:
                t = ax.text(b.get_x() + b.get_width() / 2, v - spec["y_max"] * 0.02, _fmt_num(v),
                            ha="center", va="top", color="white", fontsize=11, fontweight="bold", zorder=4)
            else:
                t = ax.text(b.get_x() + b.get_width() / 2, v + spec["y_max"] * 0.01, _fmt_num(v),
                            ha="center", va="bottom", fontsize=11, zorder=4)
            t.set_gid("value_label")
    for txt in opts.get("defect_extra_text", []):
        t = ax.text(0.98, 0.96, txt, transform=ax.transAxes, ha="right", va="top", fontsize=12,
                    bbox={"facecolor": "white", "edgecolor": "#999999"})
        t.set_gid("annotation")
    fig.tight_layout()
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    W, H = fig.canvas.get_width_height()
    manifest = _common_manifest(fig, ax, renderer)
    manifest["chart"] = "bar"
    manifest["bars"] = []
    for c, v, b in zip(cats, vals, bars):
        if c in drop or c in occluded:
            continue
        manifest["bars"].append({"category": c, "value": v, "bbox_px": _bbox_px(b, renderer, H)})
    manifest["x_categories"] = [
        {"label": c, "x_px": round(float(ax.transData.transform((x, 0))[0]), 1)} for c, x in zip(cats, xs)
    ]
    manifest["bar_color"] = color
    _finish(fig, out_png, out_manifest, manifest)
    return manifest


# --------------------------------------------------------------------------- line charts

def make_line_spec(rng: np.random.Generator, difficulty: str = "medium") -> dict:
    dom = LINE_DOMAINS[rng.integers(len(LINE_DOMAINS))]
    n_periods = int({"easy": rng.integers(5, 7), "medium": rng.integers(6, 9),
                     "hard": rng.integers(8, len(dom["periods"]) + 1)}[difficulty])
    n_periods = min(n_periods, len(dom["periods"]))
    n_series = int({"easy": 1, "medium": rng.integers(1, 3), "hard": rng.integers(2, 4)}[difficulty])
    start = int(rng.integers(0, len(dom["periods"]) - n_periods + 1))
    periods = dom["periods"][start:start + n_periods]
    names = list(rng.choice(dom["series"], size=n_series, replace=False))
    magnitude = int(rng.choice(dom["magnitudes"]))
    series = []
    for _ in range(n_series):
        # piecewise trend: pick a regime (rising / falling / mixed) so that trend
        # questions have a balanced mix of yes/no answers
        regime = rng.choice(["up", "down", "mixed"], p=[0.35, 0.2, 0.45])
        base = rng.uniform(0.3, 0.6) * magnitude
        vals = []
        v = base
        for i in range(n_periods):
            if regime == "up":
                d = rng.uniform(0.02, 0.12)
            elif regime == "down":
                d = -rng.uniform(0.02, 0.10)
            else:
                d = rng.uniform(-0.15, 0.15)
            v = max(magnitude * 0.08, v * (1 + d)) if i else v
            vals.append(int(round(v)))
        # avoid exact repeats of consecutive values (keeps trend questions crisp)
        for i in range(1, len(vals)):
            if vals[i] == vals[i - 1]:
                vals[i] += 1
        series.append({"name": str(names[len(series)]), "values": vals})
    vmax = max(max(s["values"]) for s in series)
    axis_max, step = nice_axis(vmax)
    show_labels = bool(n_series == 1 and rng.random() < {"easy": 0.8, "medium": 0.5, "hard": 0.2}[difficulty])
    return {
        "chart": "line",
        "title": dom["title"],
        "x_label": dom["x_label"],
        "y_label": dom["y_label"],
        "measure": dom["measure"],
        "unit": dom["unit"],
        "periods": list(periods),
        "series": series,
        "y_min": 0.0,
        "y_max": axis_max,
        "y_tick_step": step,
        "show_value_labels": show_labels,
        "colors": [LINE_COLORS[i] for i in rng.permutation(len(LINE_COLORS))[:n_series]],
        "difficulty_level": difficulty,
        "all_periods": dom["periods"],
    }


def render_line(spec: dict, out_png: Path, out_manifest: Path, opts: dict | None = None) -> dict:
    opts = opts or {}
    scale = opts.get("size_scale", 1.0)
    fig, ax = plt.subplots(figsize=(BASE_FIGSIZE[0] * scale, BASE_FIGSIZE[1] * scale), dpi=DPI)
    periods = spec["periods"]
    xs = np.arange(len(periods))
    colors = opts.get("colors", spec["colors"])
    tick_factor = opts.get("defect_tick_scale", 1.0)
    hidden_points = opts.get("hide_points", {})  # {series_name: [period, ...]} -> gaps
    drop_series = set(opts.get("defect_drop_series", []))
    lines = []
    for s, col in zip(spec["series"], colors):
        if s["name"] in drop_series:
            continue
        y = np.array(s["values"], dtype=float)
        for p in hidden_points.get(s["name"], []):
            y[periods.index(p)] = np.nan
        (ln,) = ax.plot(xs, y, marker="o", color=col, linewidth=2.2, markersize=6, label=s["name"], zorder=3)
        lines.append((s, ln))
    ax.set_xticks(xs)
    ax.set_xticklabels(periods)
    ax.set_ylim(spec["y_min"], spec["y_max"])
    ticks = np.arange(spec["y_min"], spec["y_max"] + spec["y_tick_step"] / 2, spec["y_tick_step"])
    ax.set_yticks(ticks)
    ax.set_yticklabels([_fmt_num(round(t * tick_factor, 6)) for t in ticks])
    ax.grid(color="#e3e3e3", zorder=0)
    ax.set_title(opts.get("defect_title", spec["title"]))
    ax.set_xlabel(opts.get("defect_x_label", spec["x_label"]))
    ax.set_ylabel(opts.get("defect_y_label", spec["y_label"]))
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if len(spec["series"]) > 1:
        # legend outside the plot area so it can never hide data points
        if opts.get("legend_side", "right") == "right":
            ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=True)
        else:
            ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.06), ncol=len(spec["series"]), frameon=False)
    if spec.get("show_value_labels") and not opts.get("hide_value_labels"):
        s = spec["series"][0]
        dy = spec["y_max"] * (0.025 if opts.get("label_position", "above") == "above" else -0.05)
        for i, v in enumerate(s["values"]):
            if periods[i] in hidden_points.get(s["name"], []):
                continue
            t = ax.text(i, v + dy, _fmt_num(v), ha="center", va="bottom", fontsize=10, zorder=4)
            t.set_gid("value_label")
    for txt in opts.get("defect_extra_text", []):
        t = ax.text(0.98, 0.04, txt, transform=ax.transAxes, ha="right", va="bottom", fontsize=12,
                    bbox={"facecolor": "white", "edgecolor": "#999999"})
        t.set_gid("annotation")
    fig.tight_layout()
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    W, H = fig.canvas.get_width_height()
    manifest = _common_manifest(fig, ax, renderer)
    manifest["chart"] = "line"
    manifest["series"] = []
    for s, ln in lines:
        pts = []
        for i, v in enumerate(s["values"]):
            if periods[i] in hidden_points.get(s["name"], []):
                continue
            px, py = ax.transData.transform((i, v))
            pts.append({"period": periods[i], "value": v, "x_px": round(float(px), 1),
                        "y_px": round(float(H - py), 1)})
        manifest["series"].append({"name": s["name"], "color": ln.get_color(), "points": pts})
    manifest["x_categories"] = [
        {"label": p, "x_px": round(float(ax.transData.transform((x, 0))[0]), 1)} for p, x in zip(periods, xs)
    ]
    _finish(fig, out_png, out_manifest, manifest)
    return manifest
