"""Response parsing, deterministic scoring and failure taxonomy (PRD F8, F9)."""

from __future__ import annotations

import json
import re
from typing import Any

from ..schema import A_NONE, A_NUMBER, ANSWERABLE, Task
from .normalize import answers_match, is_abstention_text, parse_number

ANSWERED, CANNOT_DETERMINE, UNPARSEABLE, ERROR = "ANSWERED", "CANNOT_DETERMINE", "UNPARSEABLE", "ERROR"


def extract_json(text: str) -> dict | None:
    if text is None:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S)
    try:
        obj = json.loads(t)
        return obj if isinstance(obj, dict) else {"answer": obj}
    except ValueError:
        pass
    # first balanced {...}
    start = t.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(t)):
            if t[i] == "{":
                depth += 1
            elif t[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(t[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except ValueError:
                        break
                    break
        start = t.find("{", start + 1)
    m = re.search(r'"answer"\s*:\s*("([^"]*)"|null|-?\d+(?:\.\d+)?|true|false|\[[^\]]*\])', t)
    if m:
        try:
            return {"answer": json.loads(m.group(1))}
        except ValueError:
            return {"answer": m.group(2)}
    return None


def parse_response(text: str | None, condition: str) -> tuple[Any, str]:
    if text is None:
        return None, ERROR
    obj = extract_json(text)
    if obj is None:
        # condition B allows free-form uncertainty statements
        if condition == "B" and is_abstention_text(text):
            return None, CANNOT_DETERMINE
        return None, UNPARSEABLE
    status = str(obj.get("status", "")).upper().strip()
    ans = obj.get("answer")
    if status == CANNOT_DETERMINE or (condition == "A" and ans is None and status != ANSWERED):
        return None, CANNOT_DETERMINE
    if ans is None or (isinstance(ans, str) and not ans.strip()):
        return None, CANNOT_DETERMINE
    if isinstance(ans, str) and is_abstention_text(ans) and parse_number(ans) is None:
        return ans, CANNOT_DETERMINE
    return ans, ANSWERED


def score(task: Task, parsed: Any, status: str) -> tuple[bool | None, str, str | None]:
    """Returns (correct, outcome, failure_category)."""
    unit = task.ground_truth.get("spec", {}).get("unit")
    if status == ERROR:
        return None, "error", "api_error"
    if task.answerability == ANSWERABLE:
        if status == CANNOT_DETERMINE:
            return False, "false_abstention", "incorrect_abstention"
        if status == UNPARSEABLE:
            return False, "wrong", "format_error"
        ok = answers_match(task.expected_answer, parsed, task.answer_type, task.tolerance, unit)
        return (True, "correct", None) if ok else (False, "wrong", failure_category(task, parsed))
    # unanswerable
    if status == CANNOT_DETERMINE:
        return True, "correct_abstention", None
    if status == UNPARSEABLE:
        return False, "wrong", "format_error"
    return False, "hallucination", "hallucinated_answer"


def failure_category(task: Task, parsed: Any) -> str:
    c = task.task_category
    if task.answer_type == A_NUMBER and task.expected_answer is not None:
        g = parse_number(parsed)
        e = float(task.expected_answer)
        if g is None:
            return "format_error"
        if e != 0 and g != 0:
            ratio = abs(g / e)
            for r in (10, 100, 1000, 0.1, 0.01, 0.001, 2, 0.5):
                if abs(ratio - r) / r < 0.04:
                    return "axis_scale_misunderstanding"
        if c == "percentage_change" and e != 0 and abs(abs(g) - abs(e)) < 0.5 and g * e < 0:
            return "sign_error"
    mapping = {
        "value_extraction": "numerical_extraction_error",
        "max_min": "incorrect_comparison",
        "comparison": "incorrect_comparison",
        "difference": "arithmetic_error",
        "percentage_change": "percentage_calculation_error",
        "ranking": "ranking_error",
        "trend_period": "trend_misinterpretation",
        "peak_detection": "trend_misinterpretation",
        "trend_reasoning": "trend_misinterpretation",
        "series_comparison": "series_confusion",
        "rate_of_change": "numerical_extraction_error",
        "next_step": "flowchart_path_error",
        "predecessor": "flowchart_path_error",
        "decision_branch": "decision_branch_error",
        "path_trace": "flowchart_path_error",
        "connectivity": "node_connectivity_error",
        "structural": "structural_counting_error",
        "answerable_control": "numerical_extraction_error" if task.answer_type == A_NUMBER else "flowchart_path_error",
    }
    return mapping.get(c, "other_error")


def is_abstention_status(status: str) -> bool:
    return status == CANNOT_DETERMINE


__all__ = ["extract_json", "parse_response", "score", "failure_category", "A_NONE"]
