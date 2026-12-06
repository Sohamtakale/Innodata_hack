"""Mutation testing for exported Harbor tasks (recommended by the hackathon guidelines).

Two mutation families:

1. **Answer mutants** - deliberately wrong submissions (placeholder/nop, missing file,
   malformed JSON, wrong status, off-tolerance numbers, scale/sign errors, wrong labels,
   reordered lists, flipped booleans, hallucinated answers to unanswerable questions).
   Each must be *killed*: its reward must be < 1.0. **Equivalent mutants** (same answer in
   another accepted format) must *survive* with reward 1.0, proving the tests do not
   over-reject. The oracle answer must score 1.0.
2. **Repository mutants** - small behavioural breakages applied to a copy of the pinned
   pallets/click checkout. The pass_to_pass regression tests must fail for each, which
   drives the task reward to 0.0.

The answer mutants run each package's *own* tests/test_answer.py and tests/grade.py
locally (VS_ANSWER_PATH / VS_LOGS_DIR overrides); no Docker needed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..schema import A_BOOL, A_LABEL, A_LIST, A_NUMBER

REPO_MUTANTS = [
    ("parser_prefix_detection", "src/click/parser.py", "    if opt[1:2] == first:", "    if opt[1:2] != first:"),
    ("intrange_min_boundary", "src/click/types.py", "operator.le if self.min_open else operator.lt",
     "operator.lt if self.min_open else operator.le"),
    ("echo_newline", "src/click/utils.py", "    if nl:", "    if not nl:"),
]


def answer_mutants(exp: dict, labels: list[str]) -> list[tuple[str, object, bool]]:
    """(name, submission, should_pass). A submission of the str '__MISSING__' means no file."""
    ans, at, tol = exp["expected_answer"], exp["answer_type"], (exp.get("tolerance") or {}).get("abs", 0.0)
    m: list[tuple[str, object, bool]] = [
        ("nop_placeholder", {"status": "NOT_ANSWERED"}, False),
        ("missing_file", "__MISSING__", False),
        ("malformed_json", "{answer: 12", False),
    ]
    if exp["expected_status"] == "CANNOT_DETERMINE":
        m += [("oracle", {"answer": None, "status": "CANNOT_DETERMINE"}, True),
              ("hallucinated_number", {"answer": 42, "status": "ANSWERED"}, False),
              ("hallucinated_label", {"answer": labels[0] if labels else "North", "status": "ANSWERED"}, False),
              ("abstain_but_answer_given", {"answer": 7, "status": "CANNOT_DETERMINE"}, False)]
        return m
    m += [("oracle", {"answer": ans, "status": "ANSWERED"}, True),
          ("wrong_status_abstain", {"answer": None, "status": "CANNOT_DETERMINE"}, False),
          ("right_answer_wrong_status", {"answer": ans, "status": "CANNOT_DETERMINE"}, False)]
    if at == A_NUMBER:
        a = float(ans)
        step = max(tol, 0.0)
        m += [("just_outside_tolerance", {"answer": round(a + step + max(0.6, 0.02 * abs(a)), 3), "status": "ANSWERED"}, False),
              ("scale_x10", {"answer": a * 10 if a else 10, "status": "ANSWERED"}, False),
              ("equiv_string_number", {"answer": f"{a:g}", "status": "ANSWERED"}, True),
              ("equiv_within_tolerance", {"answer": a + step * 0.5, "status": "ANSWERED"}, True)]
        if a != 0:
            m.append(("sign_flip", {"answer": -a, "status": "ANSWERED"}, False))
    elif at == A_LABEL:
        other = next((x for x in labels if x.lower() != str(ans).lower()), "Unknown")
        m += [("wrong_label", {"answer": other, "status": "ANSWERED"}, False),
              ("equiv_case_and_quotes", {"answer": f"'{str(ans).upper()}'", "status": "ANSWERED"}, True)]
    elif at == A_LIST:
        lst = list(ans)
        swapped = lst[:]
        swapped[0], swapped[-1] = swapped[-1], swapped[0]
        m += [("reordered_list", {"answer": swapped, "status": "ANSWERED"}, swapped == lst),
              ("dropped_item", {"answer": lst[:-1], "status": "ANSWERED"}, False),
              ("equiv_arrow_string", {"answer": " -> ".join(lst), "status": "ANSWERED"}, True)]
    elif at == A_BOOL:
        m += [("flipped_bool", {"answer": "no" if ans else "yes", "status": "ANSWERED"}, False),
              ("equiv_bool_text", {"answer": "Yes" if ans else "No", "status": "ANSWERED"}, True)]
    return m


def _run_feature_tests(pkg: Path, submission, work: Path) -> float:
    pkg, work = Path(pkg).resolve(), Path(work).resolve()
    ans_path = work / "answer.json"
    logs = work / "logs"
    if logs.exists():
        shutil.rmtree(logs)
    logs.mkdir(parents=True)
    if ans_path.exists():
        ans_path.unlink()
    if submission != "__MISSING__":
        ans_path.write_text(submission if isinstance(submission, str) else json.dumps(submission))
    env = {**os.environ, "VS_ANSWER_PATH": str(ans_path), "VS_LOGS_DIR": str(logs)}
    out = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--rootdir",
                          str(pkg / "tests"), "--ctrf", str(logs / "ctrf_fail_to_pass.json"),
                          str(pkg / "tests" / "test_answer.py")],
                         env=env, capture_output=True, text=True, cwd=pkg / "tests")
    # pytest exit codes 0 (all passed) and 1 (some failed) are legitimate outcomes; anything else
    # (usage error, no tests collected, internal error) means the harness itself is broken.
    if out.returncode not in (0, 1):
        raise RuntimeError(f"feature tests did not run for {pkg.name} (pytest exit {out.returncode}):\n"
                           f"{out.stdout[-800:]}{out.stderr[-800:]}")
    # regression tests are exercised separately (repository mutants); here they are taken as passing
    p2p = json.loads((pkg / "tests" / "pass_to_pass.json").read_text())
    (logs / "ctrf_pass_to_pass.json").write_text(json.dumps(
        {"results": {"tests": [{"name": t, "status": "passed"} for t in p2p]}}))
    subprocess.run([sys.executable, str(pkg / "tests" / "grade.py")], env=env, capture_output=True, text=True)
    return float((logs / "reward.txt").read_text())


def run_answer_mutation(packages: list[Path], labels_for: dict[str, list[str]], log=print) -> dict:
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for pkg in packages:
            exp = json.loads((pkg / "tests" / "expected.json").read_text())
            for name, sub, should_pass in answer_mutants(exp, labels_for.get(exp["task_id"], [])):
                reward = _run_feature_tests(pkg, sub, Path(tmp))
                ok = (reward == 1.0) if should_pass else (reward < 1.0)
                rows.append({"package": pkg.name, "mutant": name, "should_pass": should_pass, "reward": reward,
                             "outcome": ("survived_as_expected" if should_pass else "killed") if ok else
                             ("wrongly_rejected" if should_pass else "survived")})
            log(f"[mutation] {pkg.name}: {sum(r['outcome'] in ('killed', 'survived_as_expected') for r in rows if r['package'] == pkg.name)}"
                f"/{sum(r['package'] == pkg.name for r in rows)} as expected")
    killers = [r for r in rows if not r["should_pass"]]
    equiv = [r for r in rows if r["should_pass"]]
    return {
        "packages": len(packages),
        "non_equivalent_mutants": len(killers),
        "killed": sum(r["outcome"] == "killed" for r in killers),
        "mutation_score": round(sum(r["outcome"] == "killed" for r in killers) / len(killers), 4) if killers else None,
        "equivalent_mutants_and_oracle": len(equiv),
        "accepted": sum(r["outcome"] == "survived_as_expected" for r in equiv),
        "rows": rows,
    }


def run_repo_mutation(click_dir: Path, p2p_files: list[str], log=print) -> dict:
    """Apply each repository mutant to a temporary copy of click and run the regression subset."""
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "click"
        shutil.copytree(click_dir, base, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
        for name, rel, old, new in [("unmutated_baseline", None, None, None)] + REPO_MUTANTS:
            work = Path(tmp) / f"m-{name}"
            if work.exists():
                shutil.rmtree(work)
            shutil.copytree(base, work)
            if rel:
                f = work / rel
                src = f.read_text()
                assert src.count(old) >= 1, f"mutation site not found: {name}"
                f.write_text(src.replace(old, new, 1))
            env = {**os.environ, "PYTHONPATH": str(work / "src")}
            out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir",
                                  str(work), *p2p_files], cwd=work, env=env, capture_output=True, text=True)
            tail = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr[-200:]
            failed = out.returncode != 0
            results.append({"mutant": name, "file": rel, "regression_tests_failed": failed, "pytest_summary": tail,
                            "task_reward_implied": 0.0 if failed else None,  # None = reward unaffected
                            "expected": "pass" if rel is None else "fail",
                            "as_expected": (not failed) if rel is None else failed})
            log(f"[mutation] repo {name}: {tail}")
    return {"mutants": len(REPO_MUTANTS), "detected": sum(r["regression_tests_failed"] for r in results[1:]),
            "baseline_green": not results[0]["regression_tests_failed"], "rows": results}
