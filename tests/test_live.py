"""The dashboard's 'Try it live' flow: generate -> validate -> plant defect -> transform -> score a typed answer."""

from pathlib import Path

import pytest

from visionstress import live
from visionstress.schema import PASS

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    root = tmp_path_factory.mktemp("live")
    tasks = {}
    for fam in live.FAMILIES:
        t = live.generate_one(root, fam, "medium", 7)
        live.validate(t, root)
        tasks[fam] = t
    return root, tasks


def test_generation_is_deterministic(tmp_path):
    a = live.generate_one(tmp_path / "a", "bar", "hard", 99)
    b = live.generate_one(tmp_path / "b", "bar", "hard", 99)
    assert (a.question, a.expected_answer) == (b.question, b.expected_answer)
    assert (tmp_path / "a" / a.image_path).read_bytes() == (tmp_path / "b" / b.image_path).read_bytes()


def test_requested_category_is_honoured(tmp_path):
    for fam in live.FAMILIES:
        for cat in live.CATEGORIES[fam][:2]:
            assert live.generate_one(tmp_path, fam, "medium", 3, cat).task_category == cat


def test_unknown_category_is_refused(tmp_path):
    with pytest.raises(ValueError):
        live.generate_one(tmp_path, "bar", "easy", 1, "path_trace")


@pytest.mark.parametrize("fam", live.FAMILIES)
def test_fresh_task_passes_validation(fresh, fam):
    _, tasks = fresh
    t = tasks[fam]
    assert t.validation_status == PASS, t.validation_log
    assert [r["result"] for r in live.summarise_findings(t)] == ["passed"] * 4


@pytest.mark.parametrize("fam", live.FAMILIES)
def test_every_applicable_defect_is_caught(fresh, fam):
    root, tasks = fresh
    for d in live.applicable_defects(tasks[fam]):
        bad = live.plant(tasks[fam], root, d, 7)
        assert bad.validation_status != PASS, (fam, d, bad.defect_metadata)
        assert any(f["severity"] in ("reject", "flag") for f in bad.validation_log)


def test_perturbation_and_metamorphic_variants(fresh):
    root, tasks = fresh
    for fam, t in tasks.items():
        p = live.perturb(t, root, "blur", 7)
        assert (root / p.image_path).is_file() and p.expected_answer == t.expected_answer
        assert "information_check" in p.transformations[0]
        tr = live.TRANSFORMS[fam][0]
        m = live.metamorphic(t, root, tr, 7)
        assert (root / m.image_path).is_file() and m.metamorphic["relation"]


def test_typed_answers_are_scored_like_model_answers(fresh):
    _, tasks = fresh
    for t in tasks.values():
        exp = t.expected_answer
        right = ", ".join(map(str, exp)) if isinstance(exp, list) else str(exp)
        assert live.score_answer(t, right)["correct"], (t.task_id, right)
        r = live.score_answer(t, "CANNOT_DETERMINE")
        assert not r["correct"] and r["outcome"] == "false_abstention"
    bar = tasks["bar"]
    if isinstance(bar.expected_answer, (int, float)):
        r = live.score_answer(bar, str(bar.expected_answer * 10 + 1000))
        assert not r["correct"] and r["failure_category"]


def test_dashboard_pages_and_try_it_flow_run_without_errors():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(DASHBOARD), default_timeout=180).run()
    assert not at.exception  # landing page
    for page in ("views/results.py", "views/failures.py", "views/validation.py", "views/harbor.py"):
        at.switch_page(page).run()
        assert not at.exception, (page, at.exception)
    at.switch_page("views/try_it.py").run()
    for label in ("Generate task", "Run the 4-layer validator", "Inject this fault & re-validate",
                  "Run all", "Inject this change"):
        next(b for b in at.button if b.label.startswith(label)).click().run()
        assert not at.exception, (label, at.exception)
    assert any(s.value.startswith("PASS") for s in at.success)
    # chaos test on the benchmark: the injected fault is caught, and so is every fault in the campaign
    assert at.session_state["vs_bad"].validation_status in ("REJECTED", "FLAGGED")
    campaign = at.session_state["vs_campaign"]
    assert campaign and all(r["result"] in ("REJECTED", "FLAGGED") for r in campaign)
    assert at.session_state["vs_variant"] is not None
