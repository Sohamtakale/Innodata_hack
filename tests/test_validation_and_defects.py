"""End-to-end validator behaviour on a tiny generated benchmark: clean tasks pass, every defect type is caught."""

import pytest

from visionstress.defects.injectors import DEFECT_TYPES, applicable, inject
from visionstress.generate import build_base_benchmark
from visionstress.schema import PASS, REJECTED
from visionstress.seeding import rng_for
from visionstress.validation import ocr
from visionstress.validation.engine import validate_task


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    root = tmp_path_factory.mktemp("bench")
    tasks = build_base_benchmark(root, 123, {"bar": 4, "line": 4, "flowchart": 4},
                                 {"easy": 0.3, "medium": 0.45, "hard": 0.25}, log=lambda *a: None)
    for t in tasks:
        validate_task(t, root, use_ocr=ocr.available())
    return root, tasks


def test_clean_tasks_are_not_rejected(bench):
    _, tasks = bench
    assert all(t.validation_status != REJECTED for t in tasks), [
        (t.task_id, t.validation_log) for t in tasks if t.validation_status == REJECTED]
    assert sum(t.validation_status == PASS for t in tasks) >= 10


@pytest.mark.parametrize("defect", DEFECT_TYPES)
def test_each_defect_type_is_detected(bench, defect):
    root, tasks = bench
    src = next(t for t in tasks if t.validation_status == PASS and applicable(defect, t))
    bad = inject(defect, src, root, rng_for(5, defect), 0)
    validate_task(bad, root, use_ocr=ocr.available())
    assert bad.validation_status != PASS, (defect, bad.defect_metadata)
