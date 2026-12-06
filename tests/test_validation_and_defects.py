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


def test_metamorphic_variants_are_never_byte_identical_to_their_source(tmp_path):
    """A no-op transform would make the consistency metric trivially true."""
    from visionstress.generate import build_base_benchmark
    from visionstress.metamorphic import build_metamorphic

    base = build_base_benchmark(tmp_path, 5, {"bar": 4, "line": 4, "flowchart": 4},
                                {"easy": 0.5, "medium": 0.5, "hard": 0.0}, log=lambda *a: None)
    pairs = build_metamorphic(base, tmp_path, 5, per_family=4, transforms_per_task=2, log=lambda *a: None)
    by_id = {t.task_id: t for t in base}
    assert pairs
    for p in pairs:
        assert (tmp_path / p.image_path).read_bytes() != (tmp_path / by_id[p.parent_task_id].image_path).read_bytes()


def test_metamorphic_variants_render_every_element(tmp_path):
    """Regression: recolouring a 3-series line chart used to drop a series (zip over too few colours)."""
    from visionstress.generate import build_base_benchmark
    from visionstress.metamorphic import build_metamorphic
    from visionstress.validation.engine import validate_task

    base = build_base_benchmark(tmp_path, 3, {"bar": 0, "line": 12, "flowchart": 0},
                                {"easy": 0.0, "medium": 0.0, "hard": 1.0}, log=lambda *a: None)
    pairs = build_metamorphic(base, tmp_path, 3, per_family=12, transforms_per_task=4, log=lambda *a: None)
    assert any(len(p.ground_truth["spec"]["series"]) == 3 for p in pairs)
    for p in pairs:
        validate_task(p, tmp_path, use_ocr=False)
        assert p.validation_status == "PASS", (p.task_id, [e for e in p.validation_log if e.get("severity") == "reject"])
