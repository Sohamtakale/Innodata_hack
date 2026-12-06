"""Ground truth: generated answers equal the independent re-derivation, and generation is deterministic."""

import json

import pytest

from visionstress.generate import SPEC_FNS
from visionstress.questions import QUESTION_FNS, pct_change, propagated_tol
from visionstress.seeding import rng_for
from visionstress.validation.recompute import UNDETERMINABLE, InvalidReference, recompute


@pytest.mark.parametrize("family", ["bar", "line", "flowchart"])
@pytest.mark.parametrize("seed", range(15))
def test_every_question_answer_matches_independent_recompute(family, seed):
    rng = rng_for(seed, family)
    spec = SPEC_FNS[family](rng, ["easy", "medium", "hard"][seed % 3])
    qs = QUESTION_FNS[family](spec, rng_for(seed, "q", family))
    n = 0
    for cat, items in qs.items():
        for qa in items:
            got = recompute(spec, qa["qspec"])
            exp = qa["expected_answer"]
            if isinstance(exp, float) or isinstance(got, float):
                assert abs(float(got) - float(exp)) < 1e-9, (cat, qa)
            else:
                assert got == exp, (cat, qa)
            n += 1
    assert n >= 3  # value extraction, rate of change and at least one more category are always possible


@pytest.mark.parametrize("family", ["bar", "line", "flowchart"])
def test_generation_is_deterministic(family):
    a = SPEC_FNS[family](rng_for(42, "x"), "medium")
    b = SPEC_FNS[family](rng_for(42, "x"), "medium")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_flowchart_structure_is_valid_dag():
    import networkx as nx

    for s in range(30):
        spec = SPEC_FNS["flowchart"](rng_for(s, "f"), "hard")
        g = nx.DiGraph([(e["src"], e["dst"]) for e in spec["edges"]])
        assert nx.is_directed_acyclic_graph(g)
        assert all(nx.has_path(g, spec["start"], n["id"]) for n in spec["nodes"] if n["id"] != spec["start"])
        for n in spec["nodes"]:
            if n["kind"] == "decision":
                labels = sorted(e["label"] for e in spec["edges"] if e["src"] == n["id"])
                assert labels == ["No", "Yes"]


def test_unknown_reference_raises():
    spec = SPEC_FNS["bar"](rng_for(1, "b"), "easy")
    with pytest.raises(InvalidReference):
        recompute(spec, {"kind": "bar_value", "category": "DefinitelyNotThere"})
    assert recompute(spec, {"kind": "bar_value_absent", "category": "DefinitelyNotThere"}) is UNDETERMINABLE


def test_pct_change_and_tolerance_propagation():
    assert pct_change(200, 150) == -25.0
    tol = propagated_tol(lambda x, y: y - x, [100, 120], 3.0)
    assert tol == 6.0
