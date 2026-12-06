"""Shared benchmark schema (PRD §10).

Benchmark *definitions* (``Task``) are stored separately from model responses
and evaluation results (``EvalRecord``), so one benchmark can be reused across
models and runs.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

from .versions import BENCHMARK_VERSION, GENERATOR_VERSION

IMAGE_TYPES = ("bar", "line", "flowchart")
ANSWERABLE = "answerable"
UNANSWERABLE = "unanswerable"

# validation statuses
PASS = "PASS"
FLAGGED = "FLAGGED"
REJECTED = "REJECTED"
PENDING = "PENDING"

# task groups
G_BASE = "base"
G_PERTURBED = "perturbed"
G_ABSTENTION = "abstention"
G_METAMORPHIC = "metamorphic"
G_DEFECT = "defect"

# answer types
A_NUMBER = "number"
A_LABEL = "label"
A_LIST = "list"
A_BOOL = "bool"
A_NONE = "none"  # expected CANNOT_DETERMINE


@dataclass
class Task:
    task_id: str
    image_type: str
    task_category: str
    question: str
    expected_answer: Any
    answer_type: str
    ground_truth: dict
    answerability: str = ANSWERABLE
    image_path: str = ""  # relative to the benchmark root
    render_artifacts: dict = field(default_factory=dict)  # manifest / svg paths (relative)
    tolerance: dict = field(default_factory=dict)  # {"abs": x} or {"rel": y}
    difficulty: dict = field(default_factory=dict)
    transformations: list = field(default_factory=list)
    seed: int = 0
    group: str = G_BASE
    parent_task_id: str | None = None
    metamorphic: dict | None = None  # {"pair_id", "relation", "transform"}
    question_refs: list = field(default_factory=list)  # chart elements the question refers to
    validation_status: str = PENDING
    validation_log: list = field(default_factory=list)
    defect_metadata: dict | None = None
    benchmark_version: str = BENCHMARK_VERSION
    generator_version: str = GENERATOR_VERSION

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Task":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class EvalRecord:
    run_id: str
    task_id: str
    model_id: str
    provider: str
    condition: str  # "A" (explicit CANNOT_DETERMINE) or "B" (no abstention option)
    prompt_version: str
    scoring_version: str
    raw_response: str | None
    parsed_answer: Any
    parsed_status: str  # ANSWERED | CANNOT_DETERMINE | UNPARSEABLE | ERROR
    correct: bool | None
    outcome: str  # correct | wrong | correct_abstention | hallucination | false_abstention | error
    failure_category: str | None
    latency_ms: float | None
    source: str  # "live" | "cache" | "mock"
    error: str | None = None
    timestamp: str = ""
    model_config: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, default=_json_default) + "\n")
            n += 1
    return n


def append_jsonl(path: Path, row: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True, default=_json_default) + "\n")


def read_jsonl(path: Path) -> Iterator[dict]:
    path = Path(path)
    if not path.exists():
        return
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def load_tasks(path: Path) -> list[Task]:
    return [Task.from_dict(d) for d in read_jsonl(path)]


def save_tasks(path: Path, tasks: Iterable[Task]) -> int:
    return write_jsonl(path, (t.to_dict() for t in tasks))


def _json_default(o: Any):
    try:
        import numpy as np

        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
    except ImportError:  # pragma: no cover
        pass
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"not JSON serialisable: {type(o)}")
