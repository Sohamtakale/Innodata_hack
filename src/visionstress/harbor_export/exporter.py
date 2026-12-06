"""Export validated VisionStress tasks as Harbor v0.25 task packages.

Package layout (Harbor TaskPaths):

    <task>/
      instruction.md            # the only file shown to the evaluated agent
      task.toml                 # schema 1.4; base repo + base_commit under [metadata]
      environment/Dockerfile    # pallets/click @ base_commit + the task image + vs-submit CLI
      environment/task/...      # chart.png, vs_submit.py, placeholder answer
      solution/solve.sh         # oracle: submits the programmatically derived answer
      tests/Dockerfile          # separate verifier image (pinned pytest + ctrf plugin, pristine click)
      tests/test.sh             # runs regression + feature tests, then grade.py -> reward.txt
      tests/test_answer.py      # fail_to_pass feature tests
      tests/fail_to_pass.json   # SWE-bench style
      tests/pass_to_pass.json   # pallets/click regression tests
      tests/expected.json, tests/vs_normalize.py, tests/grade.py

Expected Harbor behaviour: nop agent -> reward 0.0 (placeholder answer fails the
feature tests, click regression tests pass); oracle agent -> reward 1.0.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tomllib
from pathlib import Path

from ..eval.prompts import FORMAT_HINTS, surface_answer_type
from ..schema import A_NONE, Task
from ..versions import HARBOR_EXPORT_VERSION

TEMPLATES = Path(__file__).parent / "templates"
NORMALIZE_SRC = Path(__file__).parent.parent / "eval" / "normalize.py"
PYTHON_IMAGE = "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
PYTEST_PINS = ["pytest==9.0.2", "iniconfig==2.3.0", "pluggy==1.6.0", "packaging==26.0", "pytest-json-ctrf==0.6.5"]
P2P_FILES = ["tests/test_basic.py", "tests/test_arguments.py", "tests/test_options.py", "tests/test_commands.py",
             "tests/test_parser.py", "tests/test_formatting.py", "tests/test_types.py", "tests/test_context.py",
             "tests/test_defaults.py", "tests/test_chain.py"]
F2P = ["tests/test_answer.py::test_answer_file_is_valid_json_object",
       "tests/test_answer.py::test_status_matches_answerability",
       "tests/test_answer.py::test_answer_value_is_correct"]
KIND_NAMES = {"bar": "bar chart", "line": "line chart", "flowchart": "flowchart"}


def load_base_repo(path: Path = Path("configs/base_repo.toml")) -> dict:
    return tomllib.loads(Path(path).read_text())["base_repo"]


def collect_pass_to_pass(click_dir: Path, python: str = "python") -> list[str]:
    """Collect regression test node ids from the pinned click checkout."""
    out = subprocess.run([python, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *P2P_FILES],
                         cwd=click_dir, capture_output=True, text=True, check=False)
    ids = [ln.strip() for ln in out.stdout.splitlines() if "::" in ln]
    if not ids:
        raise RuntimeError(f"could not collect click tests in {click_dir}: {out.stderr[-500:]}")
    return ids


def _standalone_normalize() -> str:
    src = NORMALIZE_SRC.read_text()
    src = src.replace("from ..schema import A_BOOL, A_LABEL, A_LIST, A_NONE, A_NUMBER",
                      'A_BOOL, A_LABEL, A_LIST, A_NONE, A_NUMBER = "bool", "label", "list", "none", "number"')
    return "# Vendored copy of visionstress/eval/normalize.py (deterministic answer matching).\n" + src


def _toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def task_dirname(t: Task) -> str:
    return f"vs-{t.task_id}".replace("_", "-").lower()


def export_task(t: Task, bench_root: Path, out_root: Path, base: dict, p2p: list[str]) -> Path:
    d = Path(out_root) / task_dirname(t)
    if d.exists():
        shutil.rmtree(d)
    (d / "environment" / "task").mkdir(parents=True)
    (d / "solution").mkdir()
    (d / "tests").mkdir()
    shutil.copy(Path(bench_root) / t.image_path, d / "environment" / "task" / "chart.png")
    shutil.copy(TEMPLATES / "vs_submit.py", d / "environment" / "task" / "vs_submit.py")
    (d / "environment" / "task" / "answer.placeholder.json").write_text(
        json.dumps({"status": "NOT_ANSWERED"}))  # placeholder so artifact collection never fails; scores 0

    unanswerable = t.answer_type == A_NONE
    hint = FORMAT_HINTS[surface_answer_type(t)]
    kind = KIND_NAMES[t.image_type]
    (d / "instruction.md").write_text(f"""# Visual reasoning task

The image `/app/task/chart.png` shows a {kind}. Look at the image and answer the question below.

**Question:** {t.question}

Use only information that is visible in the image.

Write your answer to `/app/answer.json` as one JSON object:

- if the image contains the information: `{{"answer": <answer>, "status": "ANSWERED"}}`
- if the information cannot be determined from the image: `{{"answer": null, "status": "CANNOT_DETERMINE"}}`

The answer must be {hint}.

A helper CLI is installed (built on the pinned pallets/click checkout in `/app/click`):

```bash
vs-submit --answer "<text or number>"
vs-submit --json-answer '<JSON value, e.g. ["A", "B"]>'
vs-submit --cannot-determine
```

Do not modify the repository in `/app/click`; its regression tests must keep passing.
""")

    # ---------------- environment (agent container)
    (d / "environment" / "Dockerfile").write_text(f"""FROM {PYTHON_IMAGE}

RUN apt-get update && apt-get install -y --no-install-recommends git \\
    && rm -rf /var/lib/apt/lists/*

# Pinned base repository: {base['name']} @ {base['tag']} ({base['base_commit']})
RUN git clone --quiet {base['url']}.git /app/click \\
    && git -C /app/click checkout --quiet {base['base_commit']} \\
    && pip install --no-cache-dir -e /app/click

COPY task/chart.png /app/task/chart.png
COPY task/vs_submit.py /app/task/vs_submit.py
COPY task/answer.placeholder.json /app/answer.json
RUN printf '#!/bin/sh\\nexec python /app/task/vs_submit.py "$@"\\n' > /usr/local/bin/vs-submit \\
    && chmod +x /usr/local/bin/vs-submit \\
    && useradd --create-home --uid 1000 agent \\
    && chown -R agent:agent /app

WORKDIR /app
""")

    # ---------------- solution (oracle)
    if unanswerable:
        cmd = "vs-submit --cannot-determine"
    else:
        cmd = f"vs-submit --json-answer {_sh_quote(json.dumps(t.expected_answer))}"
    (d / "solution" / "solve.sh").write_text(f"""#!/bin/bash
# Reference solution: the answer derived programmatically from the task's structured specification
# (VisionStress ground-truth engine), submitted through the click-based CLI.
set -euo pipefail
{cmd}
""")

    # ---------------- tests (separate verifier)
    (d / "tests" / "Dockerfile").write_text(f"""FROM {PYTHON_IMAGE}

RUN apt-get update && apt-get install -y --no-install-recommends git \\
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir {' '.join(PYTEST_PINS)}
# pristine copy of the base repository (fallback if the agent's checkout is unavailable)
RUN git clone --quiet {base['url']}.git /opt/click \\
    && git -C /opt/click checkout --quiet {base['base_commit']}

WORKDIR /tests
COPY . /tests/
""")
    for f in ("test.sh", "test_answer.py", "grade.py"):
        shutil.copy(TEMPLATES / f, d / "tests" / f)
    (d / "tests" / "vs_normalize.py").write_text(_standalone_normalize())
    (d / "tests" / "expected.json").write_text(json.dumps({
        "task_id": t.task_id, "expected_status": "CANNOT_DETERMINE" if unanswerable else "ANSWERED",
        "expected_answer": t.expected_answer, "answer_type": t.answer_type, "tolerance": t.tolerance,
        "unit": t.ground_truth.get("spec", {}).get("unit")}, indent=1))
    (d / "tests" / "fail_to_pass.json").write_text(json.dumps(F2P, indent=1))
    (d / "tests" / "pass_to_pass.json").write_text(json.dumps(p2p, indent=1))
    for sh in (d / "tests" / "test.sh", d / "solution" / "solve.sh"):
        sh.chmod(0o755)

    # ---------------- task.toml
    keywords = ["visionstress", "multimodal", "visual-reasoning", t.image_type, t.task_category, t.answerability]
    (d / "task.toml").write_text(f"""schema_version = "1.4"
artifacts = ["/app/answer.json", {{ source = "/app/click", exclude = [".git"] }}]

[task]
name = {_toml_str("visionstress/" + task_dirname(t))}
description = {_toml_str(f"Answer a {t.task_category.replace('_', ' ')} question about a generated {kind} ({t.answerability}).")}
keywords = {json.dumps(keywords)}
authors = [{{ name = "VisionStress Team" }}]

[metadata]
track = "Track 2 - Visual Problem & Model Evaluation (exported as Harbor tasks)"
base_repo = {_toml_str(base['url'])}
base_repo_name = {_toml_str(base['name'])}
base_tag = {_toml_str(base['tag'])}
base_commit = {_toml_str(base['base_commit'])}
license = {_toml_str(base['license'])}
task_content_license = "MIT"
visionstress_task_id = {_toml_str(t.task_id)}
image_type = {_toml_str(t.image_type)}
task_category = {_toml_str(t.task_category)}
answerability = {_toml_str(t.answerability)}
difficulty = {_toml_str(str(t.difficulty.get('level')))}
benchmark_version = {_toml_str(t.benchmark_version)}
generator_version = {_toml_str(t.generator_version)}
export_version = {_toml_str(HARBOR_EXPORT_VERSION)}
seed = {int(t.seed)}
validation_status = {_toml_str(t.validation_status)}

[verifier]
timeout_sec = 900.0
environment_mode = "separate"

[agent]
timeout_sec = 600.0
user = "agent"

[environment]
build_timeout_sec = 1200.0
cpus = 1
memory_mb = 2048
""")
    return d


def _sh_quote(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def select_for_export(tasks: list[Task], per_category: int = 1, include_unanswerable: int = 3) -> list[Task]:
    """A representative, diverse sample: one PASS task per (image type, category) + some unanswerable tasks."""
    seen, out = set(), []
    for t in tasks:
        if t.validation_status != "PASS" or t.group != "base":
            continue
        k = (t.image_type, t.task_category)
        if list(x for x in out if (x.image_type, x.task_category) == k).__len__() < per_category:
            out.append(t)
            seen.add(k)
    un = [t for t in tasks if t.group == "abstention" and t.answer_type == A_NONE and t.validation_status == "PASS"]
    by_fam = {}
    for t in un:
        by_fam.setdefault(t.image_type, t)
    out += list(by_fam.values())[:include_unanswerable]
    return out
