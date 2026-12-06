"""Tesseract OCR helpers (validation layer 4).

OCR is an *independent safeguard*: the structured specification stays the
authoritative ground truth (PRD F3). Results are cached per image content hash.
"""

from __future__ import annotations

import difflib
import hashlib
import re
import shutil
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pytesseract

TESSERACT = shutil.which("tesseract")
if TESSERACT:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT


def available() -> bool:
    return TESSERACT is not None


@dataclass
class Token:
    text: str
    conf: float
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 in original image pixels


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9.\-]", "", s.lower())


def _ocr(img: np.ndarray, scale: float, psm: int, whitelist: str | None = None) -> list[Token]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    up = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    cfg = f"--psm {psm}"
    if whitelist:
        cfg += f" -c tessedit_char_whitelist={whitelist}"
    d = pytesseract.image_to_data(up, config=cfg, output_type=pytesseract.Output.DICT)
    toks = []
    for i, t in enumerate(d["text"]):
        t = (t or "").strip()
        if not t:
            continue
        x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
        toks.append(Token(t, float(d["conf"][i]), (int(x / scale), int(y / scale), int((x + w) / scale),
                                                     int((y + h) / scale))))
    return toks


@lru_cache(maxsize=4096)
def _ocr_cached(digest: str, path: str, scale: float, psm: int) -> tuple[Token, ...]:
    img = cv2.imread(path)
    return tuple(_ocr(img, scale, psm))


def ocr_image(path: Path, scale: float = 2.0, psm: int = 11) -> list[Token]:
    data = Path(path).read_bytes()
    return list(_ocr_cached(hashlib.sha1(data).hexdigest(), str(path), scale, psm))


def clear_border_ink(crop: np.ndarray) -> np.ndarray:
    """Remove dark connected components that touch the crop border (box/diamond outlines,
    arrow segments) so that only the enclosed glyphs reach the OCR engine."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    ink = (gray < 140).astype(np.uint8)
    n, lab = cv2.connectedComponents(ink, connectivity=8)
    if n <= 1:
        return crop
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    out = gray.copy()
    for k in border:
        out[lab == k] = 255
    return cv2.cvtColor(out, cv2.COLOR_GRAY2BGR)


def ocr_region(img: np.ndarray, box, scale: float = 3.0, psm: int = 7, rotate: int = 0,
               whitelist: str | None = None, clear_border: bool = False) -> list[Token]:
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    h, w = img.shape[:2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return []
    crop = img[y0:y1, x0:x1]
    if clear_border:
        crop = clear_border_ink(crop)
    if rotate:
        crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE if rotate == 90 else cv2.ROTATE_90_COUNTERCLOCKWISE)
    crop = cv2.copyMakeBorder(crop, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    return _ocr(crop, scale, psm, whitelist)


def word_found(word: str, tokens: list[Token], threshold: float = 0.8) -> bool:
    w = _norm(word)
    if not w:
        return True
    for t in tokens:
        n = _norm(t.text)
        if not n:
            continue
        if n == w or (len(w) >= 4 and w in n):
            return True
        if difflib.SequenceMatcher(None, n, w).ratio() >= threshold:
            return True
    return False


def phrase_coverage(phrase: str, tokens: list[Token]) -> float:
    words = [w for w in re.split(r"[\s/()]+", phrase) if _norm(w)]
    if not words:
        return 1.0
    return sum(word_found(w, tokens) for w in words) / len(words)


def numbers_in(tokens: list[Token], min_conf: float = 0.0) -> list[tuple[float, Token]]:
    out = []
    for t in tokens:
        if t.conf < min_conf:
            continue
        s = t.text.replace(",", "").replace("−", "-").strip("()[]:;")
        if re.fullmatch(r"[-+]?\d+(?:\.\d+)?%?", s):
            out.append((float(s.rstrip("%")), t))
    return out
