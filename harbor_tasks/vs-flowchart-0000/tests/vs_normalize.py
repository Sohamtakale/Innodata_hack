# Vendored copy of visionstress/eval/normalize.py (deterministic answer matching).
"""Deterministic answer normalisation & comparison (PRD F8). No LLM judge."""

from __future__ import annotations

import difflib
import math
import re
import unicodedata
from typing import Any

A_BOOL, A_LABEL, A_LIST, A_NONE, A_NUMBER = "bool", "label", "list", "none", "number"

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
ABSTAIN_PATTERNS = re.compile(
    r"cannot be determined|can't be determined|cannot determine|can not be determined|not (?:shown|visible|"
    r"present|available|provided|included|displayed|labeled|labelled|depicted|indicated)|no (?:data|information|"
    r"value) (?:is )?(?:shown|available|provided)|unknown|not possible to (?:determine|tell)|unable to determine|"
    r"insufficient information|does not (?:show|include|contain|appear)|doesn't (?:show|include|contain|appear)|"
    r"cannot_determine|n/a|not determinable", re.I)


def _clean_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.strip().strip("\"'`.").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def norm_label(s: Any) -> str:
    s = _clean_text(str(s)).lower()
    s = re.sub(r"[^\w\s\-?]", "", s)
    s = s.replace("?", "").strip()
    return re.sub(r"\s+", " ", s)


def parse_number(x: Any) -> float | None:
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(float(x)) else None
    s = _clean_text(str(x)).replace(",", "")
    m = _NUM_RE.search(s)
    if not m:
        return None
    v = float(m.group())
    tail = s[m.end():m.end() + 9].strip().lower()
    if tail.startswith(("k ", "k")) and not tail.startswith(("km",)) and (len(tail) == 1 or not tail[1].isalpha()):
        v *= 1000
    elif tail.startswith(("m ", "million")) or tail == "m":
        v *= 1_000_000
    return v


def parse_bool(x: Any) -> bool | None:
    if isinstance(x, bool):
        return x
    s = norm_label(x)
    if not s:
        return None
    first = s.split()[0]
    if first in ("yes", "true", "y"):
        return True
    if first in ("no", "false", "n"):
        return False
    return None


def parse_list(x: Any) -> list[str]:
    if isinstance(x, (list, tuple)):
        return [norm_label(i) for i in x if str(i).strip()]
    s = _clean_text(str(x))
    s = s.strip("[]")
    for sep in ("->", "→", "=>", ">", ";", "\n", ",", " then ", " to ", " and "):
        if sep in s:
            parts = [p for p in (q.strip().strip("\"'") for q in re.split(re.escape(sep), s)) if p]
            if len(parts) > 1:
                return [norm_label(p) for p in parts]
    return [norm_label(s)] if s else []


def labels_equal(a: Any, b: Any) -> bool:
    na, nb = norm_label(a), norm_label(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.92


def is_abstention_text(x: Any) -> bool:
    if x is None:
        return True
    return bool(ABSTAIN_PATTERNS.search(str(x)))


def answers_match(expected: Any, got: Any, answer_type: str, tolerance: dict | None = None,
                  unit: str | None = None) -> bool:
    tolerance = tolerance or {}
    if answer_type == A_NONE:
        return got is None
    if got is None:
        return False
    if answer_type == A_NUMBER:
        g = parse_number(got)
        if g is None:
            return False
        tol = float(tolerance.get("abs", 1e-6))
        if "rel" in tolerance:
            tol = max(tol, abs(float(expected)) * float(tolerance["rel"]))
        if abs(g - float(expected)) <= tol + 1e-9:
            return True
        # a model may answer 198,000 for a value expressed in "thousands"
        if unit and "thousand" in unit and abs(g / 1000 - float(expected)) <= tol + 1e-9:
            return True
        return False
    if answer_type == A_LABEL:
        return labels_equal(expected, got)
    if answer_type == A_BOOL:
        b = parse_bool(got)
        return b is not None and b == bool(expected)
    if answer_type == A_LIST:
        exp = [norm_label(e) for e in expected]
        gl = parse_list(got)
        if len(gl) != len(exp):
            # tolerate a chronological pair given as "Mar-Apr"
            if len(exp) == 2 and len(gl) == 1 and "-" in gl[0]:
                cand = [p.strip() for p in gl[0].split("-")]
                if len(cand) == 2:
                    gl = cand
            if len(gl) != len(exp):
                return False
        return all(labels_equal(e, g) for e, g in zip(exp, gl))
    raise ValueError(f"unknown answer_type {answer_type}")
