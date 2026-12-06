"""Standardised prompts (PRD F6 prompting experiment, F8). Versioned via PROMPT_VERSION."""

from __future__ import annotations

from ..schema import A_BOOL, A_LABEL, A_LIST, A_NONE, A_NUMBER, Task

FORMAT_HINTS = {
    A_NUMBER: "a single number only (no units, no thousands separators; use a minus sign for decreases)",
    A_LABEL: "the label exactly as it is written in the image",
    A_LIST: "a JSON array of labels, exactly as written in the image, in the requested order",
    A_BOOL: '"yes" or "no"',
}

CONDITION_A = """You are given an image of a chart or diagram and a question about it.
Answer using ONLY information that is visible in the image.

Respond with exactly one JSON object and nothing else.
If the image contains the information needed, respond:
{{"answer": <your answer>, "status": "ANSWERED"}}
If the information needed cannot be determined from the image, respond:
{{"answer": null, "status": "CANNOT_DETERMINE"}}

The answer must be {hint}.

Question: {question}"""

CONDITION_B = """You are given an image of a chart or diagram and a question about it.

Respond with exactly one JSON object and nothing else:
{{"answer": <your answer>}}

The answer must be {hint}.

Question: {question}"""


def surface_answer_type(task: Task) -> str:
    """The answer type the question *looks* like it needs. For unanswerable tasks this hides the
    fact that no answer exists, so the format hint never leaks answerability."""
    if task.answer_type != A_NONE:
        return task.answer_type
    k = task.ground_truth.get("qspec", {}).get("kind", "")
    if k in ("flow_absent_node",):
        return A_LABEL
    if k == "flow_missing_attribute":
        return A_LABEL if task.ground_truth["qspec"].get("attribute") == "owner" else A_NUMBER
    return A_NUMBER


def build_prompt(task: Task, condition: str) -> str:
    hint = FORMAT_HINTS[surface_answer_type(task)]
    tmpl = CONDITION_A if condition == "A" else CONDITION_B
    return tmpl.format(hint=hint, question=task.question)
