"""Exported Harbor packages: structure, task.toml schema, and oracle/nop rewards via the package's own tests."""

import json
import tomllib
from pathlib import Path

import pytest

from visionstress.generate import build_base_benchmark
from visionstress.harbor_export.exporter import F2P, export_task, load_base_repo
from visionstress.harbor_export.mutation import _run_feature_tests

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def packages(tmp_path_factory):
    bench = tmp_path_factory.mktemp("bench")
    out = tmp_path_factory.mktemp("harbor")
    tasks = build_base_benchmark(bench, 9, {"bar": 2, "line": 2, "flowchart": 2},
                                 {"easy": 0.3, "medium": 0.45, "hard": 0.25}, log=lambda *a: None)
    base = load_base_repo(ROOT / "configs" / "base_repo.toml")
    p2p = ["tests/test_basic.py::test_basic_functionality"]
    return [export_task(t, bench, out, base, p2p) for t in tasks], base


def test_package_layout_and_task_toml(packages):
    pkgs, base = packages
    for d in pkgs:
        for rel in ("instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh", "tests/test.sh",
                    "tests/Dockerfile", "tests/fail_to_pass.json", "tests/pass_to_pass.json"):
            assert (d / rel).is_file(), rel
        cfg = tomllib.loads((d / "task.toml").read_text())
        assert cfg["schema_version"] == "1.4"
        assert cfg["metadata"]["base_commit"] == base["base_commit"] and len(base["base_commit"]) == 40
        assert cfg["verifier"]["environment_mode"] == "separate"
        assert cfg["agent"]["user"] == "agent"
        assert "/" in cfg["task"]["name"]
        assert json.loads((d / "tests" / "fail_to_pass.json").read_text()) == F2P
        # hidden grading files must never be copied into the agent image
        env = (d / "environment" / "Dockerfile").read_text()
        assert "solve.sh" not in env and "test_answer" not in env and "expected.json" not in env
        assert "@sha256:" in env


def test_oracle_scores_one_and_nop_scores_zero(packages, tmp_path):
    pkgs, _ = packages
    for d in pkgs:
        exp = json.loads((d / "tests" / "expected.json").read_text())
        oracle = {"answer": exp["expected_answer"], "status": exp["expected_status"]}
        assert _run_feature_tests(d, oracle, tmp_path) == 1.0
        assert _run_feature_tests(d, {"status": "NOT_ANSWERED"}, tmp_path) == 0.0


def test_mutation_harness_accepts_oracle_with_relative_paths(packages, tmp_path, monkeypatch):
    """Regression: the CLI passes package paths relative to the repo root; the harness must resolve them
    (a broken harness would make every mutant look 'killed' and the oracle look rejected)."""
    import os

    from visionstress.harbor_export.mutation import run_answer_mutation

    pkgs, _ = packages
    monkeypatch.chdir(pkgs[0].parent)
    res = run_answer_mutation([Path(os.path.relpath(pkgs[0]))], {}, log=lambda *a: None)
    assert res["accepted"] == res["equivalent_mutants_and_oracle"] > 0
    assert res["killed"] == res["non_equivalent_mutants"] > 0


def test_harbor_lint_if_installed(packages):
    lint = pytest.importorskip("harbor.lint.task")
    pkgs, _ = packages
    for d in pkgs:
        findings = lint.lint_task(d)
        assert not findings, [(f.rule, f.message) for f in findings]
