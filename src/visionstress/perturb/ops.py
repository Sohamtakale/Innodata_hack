"""Controlled visual perturbations (PRD F5). Every op is seeded and returns its exact parameters."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..defects.injectors import FONT_PATH

PERTURBATIONS = ["blur", "noise", "low_resolution", "label_degradation", "contrast", "rotation", "clutter"]
CLUTTER_WORDS = ["DRAFT", "internal", "preliminary", "v2", "review", "confidential", "FY plan", "notes"]


def blur(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    sigma = float(rng.choice([1.2, 1.8, 2.4]))
    return img.filter(ImageFilter.GaussianBlur(sigma)), {"sigma": sigma}


def noise(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    std = float(rng.choice([18.0, 28.0, 38.0]))
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    arr = arr + rng.normal(0, std, size=arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), {"gaussian_std": std}


def low_resolution(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    f = float(rng.choice([0.6, 0.5, 0.4]))
    w, h = img.size
    return img.resize((max(1, int(w * f)), max(1, int(h * f))), Image.BILINEAR), {"scale": f, "size": [int(w * f), int(h * f)]}


def label_degradation(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    """Blur + speckle *only* the text regions (labels), leaving marks/geometry untouched."""
    sigma = float(rng.choice([1.0, 1.4]))
    out = img.convert("RGB").copy()
    regions = []
    for t in (man or {}).get("texts", []):
        if t["role"] in ("title",):
            continue
        x0, y0, x1, y1 = (int(round(v)) for v in t["bbox_px"])
        x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
        x1, y1 = min(out.width, x1 + 2), min(out.height, y1 + 2)
        if x1 <= x0 or y1 <= y0:
            continue
        crop = out.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(sigma))
        arr = np.asarray(crop, dtype=np.float32)
        mask = rng.random(arr.shape[:2]) < 0.08
        arr[mask] = 255.0
        out.paste(Image.fromarray(arr.astype(np.uint8)), (x0, y0))
        regions.append([x0, y0, x1, y1])
    return out, {"sigma": sigma, "speckle_fraction": 0.08, "n_regions": len(regions)}


def contrast(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    alpha = float(rng.choice([0.45, 0.35, 0.25]))
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    arr = 160 + (arr - 160) * alpha
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), {"contrast_factor": alpha}


def rotation(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    angle = float(rng.choice([-12, -7, 7, 12]))
    return img.convert("RGB").rotate(angle, expand=True, fillcolor="white", resample=Image.BICUBIC), {
        "angle_deg": angle}


def clutter(img: Image.Image, rng, man=None) -> tuple[Image.Image, dict]:
    """Semi-transparent shapes and non-numeric distractor words; never numbers, never chart vocabulary."""
    base = img.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = base.size
    n_shapes = int(rng.integers(6, 12))
    for _ in range(n_shapes):
        x, y = rng.integers(0, w), rng.integers(0, h)
        r = int(rng.integers(15, 60))
        col = tuple(int(c) for c in rng.integers(120, 230, size=3)) + (55,)
        if rng.random() < 0.5:
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        else:
            d.rectangle([x - r, y - r // 2, x + r, y + r // 2], fill=col)
    words = []
    font = ImageFont.truetype(str(FONT_PATH), 15)
    for _ in range(int(rng.integers(2, 5))):
        wd = str(rng.choice(CLUTTER_WORDS))
        words.append(wd)
        d.text((int(rng.integers(0, max(1, w - 120))), int(rng.integers(0, max(1, h - 20)))), wd,
               fill=(110, 110, 110, 150), font=font)
    out = Image.alpha_composite(base, layer).convert("RGB")
    return out, {"n_shapes": n_shapes, "words": words}


OPS = {"blur": blur, "noise": noise, "low_resolution": low_resolution, "label_degradation": label_degradation,
       "contrast": contrast, "rotation": rotation, "clutter": clutter}


def apply(op: str, src: Path, dst: Path, rng, manifest_path: Path | None = None) -> dict:
    img = Image.open(src).convert("RGB")
    man = json.loads(manifest_path.read_text()) if manifest_path and manifest_path.is_file() else None
    out, params = OPS[op](img, rng, man)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst)
    return params


def to_cv(path: Path):
    return cv2.imread(str(path))
