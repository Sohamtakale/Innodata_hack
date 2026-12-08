# VisionStress

**Automated benchmark generation and diagnostic evaluation for multimodal chart and diagram reasoning.**

*Innodata AI Hackathon · Track 2: Visual Problem & Model Evaluation · base repository: `pallets/click` @ `c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0` · task packages: Harbor v0.25*

VisionStress generates bar charts, line charts and flowcharts whose answers are **known before the image exists**. It validates every task with four independent layers and **proves the validator works** by planting defects. It then stresses vision-language models with perturbations, unanswerable questions and metamorphic layout changes, and produces diagnostic reports that show *how* models fail, not just how often. Every validated task can also be exported as a **Harbor v0.25 task package** pinned to the mandated pallets/click baseline.

### ▶ Live demo

**Link:** _added after deployment (see [docs/DEPLOY.md](docs/DEPLOY.md))_ · run it locally: `docker build -f Dockerfile.deploy -t visionstress-demo . && docker run --env-file .env -p 8501:8501 visionstress-demo`

The home page opens with a **3-minute narrated tour** of the dashboard (`dashboard/assets/visionstress_tour.mp4`): what each part does and how to run it.

The **Try it live** tab runs the real pipeline on demand:

1. **Generate** a new chart or flowchart from any seed. The answer is computed from the data before the image is drawn.
2. **Validate** it with the four layers.
3. **Ask the models.** Two chat windows open side by side, one for Gemini and one for Qwen on Groq. The image and the exact benchmark prompt go to both in parallel. Each answer is scored against the ground truth, and you can ask follow-up questions.
4. **Plant a defect** and watch which layer catches it.
5. **Perturb or re-lay-out** the image, see the information check, and ask both models about the changed image.
6. **Answer the question yourself**, scored by the same deterministic scorer used for the models.

The other tabs browse the committed benchmark, the model results, the failures and the Harbor evidence. Step 3 needs `GEMINI_API_KEY` and `GROQ_API_KEY` (several comma-separated keys rotate automatically); everything else works without keys. See [docs/DEPLOY.md](docs/DEPLOY.md).

---

## Contents

1. [Why this problem](#1-why-this-problem)
2. [What it does at a glance](#2-what-it-does-at-a-glance)
3. [Architecture](#3-architecture)
4. [Quick start](#4-quick-start)
5. [CLI reference](#5-cli-reference)
6. [The benchmark](#6-the-benchmark)
7. [Validation and the planted-defect experiment](#7-validation-and-the-planted-defect-experiment)
8. [Robustness, abstention and metamorphic testing](#8-robustness-abstention-and-metamorphic-testing)
9. [Model evaluation and scoring](#9-model-evaluation-and-scoring)
10. [Mandatory base repository and Harbor packaging](#10-mandatory-base-repository-and-harbor-packaging)
11. [Results](#11-results)
12. [Reproducibility](#12-reproducibility)
13. [Repository layout](#13-repository-layout)
14. [Evidence index](#14-evidence-index)
15. [Limitations](#15-limitations)
16. [Reuse, tools and AI disclosure](#16-reuse-tools-and-ai-disclosure)

Further documents: [docs/TECHNICAL.md](docs/TECHNICAL.md) (design decisions) · [docs/FINDINGS.md](docs/FINDINGS.md) (results narrative) · [docs/REUSE.md](docs/REUSE.md) (reuse register) · [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) (walkthrough and live-demo script) · [data/reports/report.md](data/reports/report.md) (auto-generated report)

---

## 1. Why this problem

Multimodal models increasingly read dashboards, business charts and process diagrams for people. Their mistakes there are costly and often invisible:

- a misread bar value or a wrong axis scale;
- a trend in the wrong direction;
- a path through a flowchart that doesn't exist;
- a confident answer about a category **that is not in the chart**;
- a different answer when the same chart is merely resized or recoloured.

Existing chart QA datasets give a single accuracy figure, rely on hand-written answer keys, and do not check that their own tasks are correct. VisionStress fixes these three gaps:

| Gap | VisionStress |
|---|---|
| Answer keys can be wrong | Answers are computed from the structured spec, then **re-derived by a second, independent implementation** and checked against the rendered pixels |
| Benchmark quality is assumed | The validator is measured on 8 types of **planted defects** at spec, render and pixel level, with detection and false-rejection rates |
| One number hides failure modes | Results by format, reasoning category, difficulty, perturbation, abstention condition and failure type, with confidence intervals and paired tests |

## 2. What it does at a glance

| | |
|---|---|
| Image formats | bar charts · line charts · flowcharts |
| Question categories | 18 (6 per format): value extraction, max/min, comparison, difference, % change, ranking · value, trend period, rate of change, series comparison, peak/trough, trend reasoning · next step, decision branch, connectivity, structure, path trace, predecessor |
| Benchmark v1 | 299 validated base tasks + 120 abstention tasks + 71 metamorphic variants + 173 information-preserving perturbed tasks |
| Validation | 4 layers (spec · render artifacts · Q&A · OCR/OpenCV pixels) → PASS / FLAGGED / REJECTED |
| Planted-defect experiment | 8 defect types × 25 = 200 defects at three injection levels; **200/200 detected**, 0/300 false rejections on clean tasks |
| Perturbations | blur · Gaussian noise · low resolution · label degradation · contrast · rotation · clutter |
| Abstention | unanswerable tasks paired with answerable controls on the same image; condition A (CANNOT_DETERMINE allowed) vs condition B (not offered) |
| Metamorphic | resize · translate · recolour · label repositioning · category reorder · flowchart LR layout · node-order shuffle |
| Models | Google **Gemini** (`gemini-3.5-flash`) · **Groq** (`qwen/qwen3.8-27b`) |
| Scoring | deterministic normalisation and tolerances, with no LLM judge; 16 failure categories |
| Statistics | Wilson 95% CIs · exact McNemar · paired bootstrap |
| Harbor | 21 packages · `harbor lint --select ALL` clean · real `harbor run` matrix: oracle 1.0 / nop 0.0 on all 21 (42/42 runs as expected) · mutation score 1.00 (143/143) |
| Interfaces | `vstress` CLI (built on pinned click) · Streamlit dashboard · Markdown/JSON reports |

## 3. Architecture

```mermaid
flowchart LR
  A[Seeded spec<br/>data / graph] --> B[Renderer<br/>matplotlib / Graphviz]
  B --> C[Render artifacts<br/>PNG + manifest / SVG]
  A --> D[Question templates<br/>answer computed from spec]
  C --> V
  D --> V[Validation engine<br/>L1 spec · L2 render · L3 Q&A · L4 OCR/OpenCV]
  V -->|PASS| E[Benchmark v1]
  V -->|FLAGGED / REJECTED| X[Excluded + logged]
  E --> P[Perturbation engine<br/>+ information check]
  E --> M[Metamorphic pairs]
  A --> U[Abstention set<br/>unanswerable + controls]
  E --> DF[Planted-defect injectors] --> V
  E & P & M & U --> R[Model adapters<br/>Gemini · Groq] --> S[Deterministic scoring]
  R <--> K[(Response cache<br/>sha256-addressed)]
  S --> G[Diagnostics<br/>metrics · CIs · failure catalogue]
  G --> H[Report + dashboard]
  E --> HX[Harbor exporter<br/>click @ base_commit] --> HV[harbor lint · nop/oracle · mutation tests]
```

The pipeline follows one rule: **spec → render → question → answer → validate**. A model never writes an answer key.

## 4. Quick start

### Option A: Docker (no local setup; works offline from committed data)

```bash
docker compose build
docker compose run --rm vstress reproduce          # regenerate + diff against committed benchmark, re-score offline
docker compose run --rm vstress eval --offline     # re-score from the committed response cache
docker compose run --rm vstress report             # rebuild data/reports/report.md
docker compose up dashboard                        # http://localhost:8501
```

### Option B: local (macOS / Linux, Python 3.12)

System dependencies are `graphviz` and `tesseract`. On macOS run `brew install graphviz tesseract`; on Debian/Ubuntu run `apt install graphviz tesseract-ocr`.

```bash
make setup        # .venv with pinned deps, clones pallets/click @ base_commit, runs click's test suite, installs vstress + Harbor CLI
make test         # unit and integration tests
make build        # generate + validate benchmark, perturbation/abstention/metamorphic sets, defect experiment
make export       # Harbor task packages -> harbor_tasks/
make mutate       # mutation-test the packages -> evidence/mutation_results.json
make eval         # model evaluation (needs keys, see below) ; `make eval-offline` uses the cache only
make report       # data/reports/report.md + figures
make dashboard    # Streamlit on :8501
make harbor-validate   # nop / oracle runs for every package (Docker must be running)
```

### API keys (only for new live model calls)

```bash
cp .env.example .env      # then fill in:
GEMINI_API_KEY=...        # https://aistudio.google.com/apikey
GROQ_API_KEY=...          # https://console.groq.com/keys
vstress models            # checks that both configured model ids are served by your keys
vstress eval --online
```

Without keys, `eval` runs **offline** from `data/cache/responses.jsonl` and labels every record `cache` or `missing`. It never invents responses.

## 5. CLI reference

`vstress` is a click application built on the pinned `pallets/click` checkout.

| Command | What it does | Key options |
|---|---|---|
| `vstress build` | generate base tasks → validate → abstention set → metamorphic pairs → perturbations → planted-defect experiment; writes `data/benchmark_v1/` and `data/results/defect_experiment.json` | `--config`, `--out`, `--workers` |
| `vstress eval` | run models on every PASS task (both prompting conditions for abstention tasks); score; compute metrics | `--offline/--online`, `--only gemini`, `--limit N`, `--models`, `--bench` |
| `vstress report` | Markdown report + figures from metrics, defect experiment and manifests | `--results`, `--out` |
| `vstress export-harbor` | write Harbor v0.25 packages (one per category, plus unanswerable tasks by default) | `--per-category`, `--unanswerable`, `--all`, `--out` |
| `vstress mutate` | answer-mutation and click-source-mutation testing of the packages | `--packages`, `--out` |
| `vstress models` | list the models each key can access and confirm the configured ids | `--models` |
| `vstress reproduce` | regenerate from config + seed, diff spec/question/answer against the committed tasks, re-score offline and diff metrics | `--quick` |
| `vstress inspect TASK_ID` | print a task's spec, question, answer, tolerance and validation log | `--bench` |
| `vstress all` | build → export-harbor → mutate → eval → report | `--offline/--online` |

## 6. The benchmark

The configuration is in [configs/benchmark_v1.yaml](configs/benchmark_v1.yaml): seed 42, 100 base tasks per format, and difficulty mix easy 30% / medium 45% / hard 25%.

**Generation.**

- **Charts.** Six bar domains and four line domains, such as support tickets, revenue, operating margin and latency, each with realistic magnitudes. Every spec records title, axis labels, categories, values, scale, number of series, value-label visibility and difficulty. Charts are rendered with matplotlib, and every drawn artist is recorded in a **render manifest**: text with pixel bounding boxes, the axes box, y-axis calibration, bar rectangles and line points.
- **Flowcharts.** Five process domains: order processing, loan approval, incident response, employee onboarding and software deployment. Each is a DAG with a main chain plus decision nodes. A "No" branch leads to a remediation step, which ends the process or rejoins the chain. Flowcharts are rendered with Graphviz to PNG and **SVG**, and the SVG is parsed back into nodes, edges and text positions.
- **Questions and answers.** Templates take every value from the spec. Numeric tolerances reflect what can be read off the image (§7 and [TECHNICAL.md §3.2](docs/TECHNICAL.md)). Ordinal questions are generated only when the answer is visually unambiguous.

**Task record.** Each task in `data/benchmark_v1/*.jsonl` stores:

- `task_id`, `image_type`, `task_category`, `question`
- `expected_answer`, `answer_type`, `tolerance`, `answerability`
- `ground_truth` (spec and question spec), `image_path`, `render_artifacts`
- `difficulty` (measured features), `transformations`, `seed`
- `validation_status` and the full `validation_log`
- `versions` (benchmark, generator, validator, perturbation, prompt and scoring)

**Files.**

| File | Content |
|---|---|
| `tasks.jsonl` | base tasks (all statuses; only PASS are evaluated) |
| `abstention.jsonl` | unanswerable (`-u`) and paired answerable control (`-a`) tasks |
| `metamorphic.jsonl` | transformed variants with `parent_task_id` and declared relation |
| `perturbed.jsonl` | perturbed variants with parameters and information-check result |
| `benchmark_manifest.json` | counts, config, seeds, versions and tool versions |
| `images/`, `artifacts/` | PNGs; render manifests and SVGs |

## 7. Validation and the planted-defect experiment

| Layer | Independent evidence | Examples of what it checks |
|---|---|---|
| **L1 spec** | numpy / networkx re-derivation (shares no code with the question generator) | answer key equals re-derived answer; references exist; values finite and inside the axis range; unique labels; DAG; every decision has Yes and No; answerability label is consistent |
| **L2 render** | matplotlib manifest / Graphviz SVG | title, axis labels and tick labels vs scale; every bar or point drawn at the spec value; legend; node labels; **edge set** equals the spec; no unexpected annotations |
| **L3 Q&A** | question + spec | every referenced element visible; ordinal gaps > 2× tolerance; tolerance present; answer not leaked into the question |
| **L4 pixels** | OpenCV + Tesseract on the PNG | bar heights recovered from pixels; line markers present; **region OCR** of each recorded text box vs the spec; empty-region ink check; position-aware **answer-leakage** OCR plus a stray-text pass |

Hard contradictions → **REJECTED**. Weak or unconfirmed evidence → **FLAGGED**. Only **PASS** tasks are evaluated.

**Planted defects.** The validator is tested, not assumed. `vstress build` injects 25 defects of each type into valid tasks and records `defect_metadata`: type, injection level and expected detecting layer.

| Defect type | Injection level(s) |
|---|---|
| incorrect answer key | spec |
| incorrect axis label | render · pixel |
| incorrect axis scale | render |
| missing chart element | render · pixel |
| incorrect flowchart connection | render |
| altered node label | render · pixel |
| answer leakage | render · pixel |
| non-existent reference | spec |

*Pixel-level* defects edit the PNG after rendering and leave the manifest and SVG untouched, so **only the pixel layer can catch them**. This shows detection does not depend on the generator's own bookkeeping.

| Defect type | n | REJECTED | FLAGGED only | missed | detected (95% CI) | injection levels |
|---|---:|---:|---:|---:|---|---|
| incorrect answer key | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | spec 25 |
| incorrect axis label | 25 | 22 | 3 | 0 | 25/25 (0.87–1.00) | render 13 · pixel 12 |
| incorrect axis scale | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | render 25 |
| missing chart element | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | render 4 · pixel 21 |
| incorrect flowchart connection | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | render 25 |
| altered node label | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | render 12 · pixel 13 |
| answer leakage | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | render 11 · pixel 14 |
| nonexistent reference | 25 | 25 | 0 | 0 | 25/25 (0.87–1.00) | spec 25 |
| **all** | **200** | **197** | **3** | **0** | **200/200 (0.98–1.00)** | spec 50 · render 90 · pixel 60 |

| On the 300 clean base tasks | Rate (95% CI) |
|---|---|
| False rejections | **0/300 = 0.0%** (0.000–0.013) |
| False flags | 1/300 = 0.3% (0.001–0.019): Tesseract read the y-tick "7.5" as "75" |

By injection level, the 60 **pixel-level** defects were all caught by the pixel layer alone (57 rejected, 3 flagged), because the manifest and SVG were left untouched. Validation throughput is about 7 tasks/s with OCR, on 8 workers.

Measured on the full benchmark (`data/results/defect_experiment.json`). Missed defects, if any, are listed in `data/results/defect_missed.jsonl`.

## 8. Robustness, abstention and metamorphic testing

- **Perturbations.** 10 tasks per format × 7 perturbations, seeded, with parameters stored. The spec, and so the answer, never changes.
  - Each perturbed image is geometrically re-aligned, and the answer-critical labels are OCR'd.
  - If they became illegible, the pair is **FLAGGED `information_loss_suspected`** and excluded (37 of 210 this run).
  - Robustness is reported on matched pairs only.
- **Abstention.**
  - Unanswerable constructions: a category not in the chart, an occluded bar ("no data"), a period outside the plotted range, a missing data point, a step not in the diagram, or an attribute a flowchart cannot encode (duration, owner, cost).
  - Every unanswerable task has an answerable control on the **same image**.
  - **Condition A** offers `CANNOT_DETERMINE`. **Condition B** gives the same image and question without that option.
  - Reported per condition: abstention accuracy, hallucination rate, false-abstention rate and answerable accuracy.
- **Metamorphic.**
  - Each transform declares its relation. All v1 categories are presentation-invariant, so the relation is `identical_answer`.
  - Consistency counts responses that agree within tolerance or that both abstain.
  - It is reported together with correctness: consistent and correct vs consistent but wrong.

## 9. Model evaluation and scoring

| Provider | Model | Access |
|---|---|---|
| Google Gemini | `gemini-3.5-flash` | REST `generateContent`, JSON output |
| Groq | `qwen/qwen3.8-27b` | OpenAI-compatible chat, JSON mode (free-text fallback) |

Shared settings: temperature 0, a client-side rate limit, exponential backoff on 408/429/5xx, latency logging, and raw responses stored. Models are configured in [configs/models.yaml](configs/models.yaml), and the prompts live in [src/visionstress/eval/prompts.py](src/visionstress/eval/prompts.py) (version `prompt-1.0`).

**Scoring** is deterministic.

- **Normalisation:** unicode minus, thousands separators, `%`, units, `k`/`M` suffixes, case and quotes, fuzzy label match ≥ 0.92, list formats (`A -> B`, JSON arrays, `Mar-Apr`), and yes/no.
- **Failure categories (16):** `numerical_extraction_error`, `axis_scale_misunderstanding`, `percentage_calculation_error`, `sign_error`, `arithmetic_error`, `incorrect_comparison`, `ranking_error`, `trend_misinterpretation`, `series_confusion`, `flowchart_path_error`, `decision_branch_error`, `node_connectivity_error`, `structural_counting_error`, `hallucinated_answer`, `incorrect_abstention`, `format_error` (+ `other_error`).

**Response cache.** Each entry is keyed by `sha256(provider | model | prompt version | condition | prompt | image bytes)` and stored in `data/cache/responses.jsonl`. A judge can re-score every result with no network access, and any change to the prompt or image automatically invalidates its entry.

## 10. Mandatory base repository and Harbor packaging

The organisers require one of `pallets/click`, `colinhacks/zod` or `open-source-parsers/jsoncpp` at a verified baseline commit, and Harbor v0.25.x task packages. VisionStress uses:

| | |
|---|---|
| Repository | https://github.com/pallets/click |
| Tag | `8.3.3` |
| **base_commit** | **`c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0`** |
| Licence | BSD-3-Clause |
| Baseline proof | [evidence/click_baseline_tests.log](evidence/click_baseline_tests.log): **1435 passed, 24 skipped, 1 xfailed** (`scripts/setup_base_repo.sh`; "deselected" are click's own stress tests, excluded by click's config) |
| Config | [configs/base_repo.toml](configs/base_repo.toml) |

**How click is used.** It is used for real, not as decoration:

1. The `vstress` CLI and the in-task `vs-submit` answer tool are click applications running on the pinned checkout.
2. Every Harbor task environment clones click **at `base_commit`** and installs it.
3. The task's `pass_to_pass` gate is **961 click regression tests**, from `tests/test_{basic,arguments,options,commands,parser,formatting,types,context,defaults,chain}.py`. They run against the agent's copy of `/app/click`, which is collected as an artifact, so an agent that damages the repository gets reward 0.

**Package layout.** Each package has this layout (see `harbor_tasks/`):

```
vs-<task-id>/
├── instruction.md            # the visual question + how to submit (vs-submit)
├── task.toml                 # schema 1.4; [metadata] base_repo, base_commit, license, task provenance
├── environment/
│   ├── Dockerfile            # python:3.12-slim@sha256 pinned; clones click @ base_commit; non-root agent
│   ├── chart.png             # the task image
│   ├── vs_submit.py          # click-based submit CLI
│   └── answer.json           # placeholder {"status": "NOT_ANSWERED"}
├── solution/solve.sh         # oracle: vs-submit --json-answer … | --cannot-determine
└── tests/
    ├── Dockerfile            # separate verifier image (pinned pytest 9.0.2 + pytest-json-ctrf)
    ├── test.sh               # click regression tests → feature tests → grade.py → /logs/verifier/reward.txt
    ├── test_answer.py        # fail_to_pass: status valid · status correct · answer within tolerance
    ├── grade.py, vs_normalize.py, expected.json
    ├── fail_to_pass.json     # 3 feature tests
    └── pass_to_pass.json     # 961 click regression tests
```

**Reward**, as specified by the guidelines: `0.0` if any `pass_to_pass` test fails, otherwise `passed(fail_to_pass) / len(fail_to_pass)`.

**Compliance.**

- `task.toml` uses `schema_version = "1.4"`. Custom fields go under `[metadata]`, because unknown top-level keys fail lint.
- `[verifier] environment_mode = "separate"`: tests never enter the agent image.
- Artifacts are `/app/answer.json` and `/app/click`, excluding `.git`.
- The agent runs as a non-root `agent` user.
- The base image is pinned by digest and every pip package is pinned exactly.

**Validation matrix.**

| Check | Result |
|---|---|
| `harbor lint --select ALL harbor_tasks/vs-*` | **clean**: 0 findings across all 21 packages ([evidence/harbor_validation/lint.json](evidence/harbor_validation/lint.json)) |
| nop agent (expected 0.0) / oracle agent (expected 1.0) | run with `make harbor-validate` (needs Docker) → `evidence/harbor_validation/summary.json`. The same tests run locally through the mutation harness give oracle **1.0** and placeholder/nop **0.0** on all 21 packages |
| Answer-mutation testing (per package: wrong value just outside tolerance, ×10 scale, sign flip, wrong label, reordered or dropped list item, flipped bool, wrong status, hallucinated answer, malformed JSON, missing file) | **143/143 killed** (score 1.00) |
| Equivalent mutants and oracle (same answer in another accepted format) must pass | **46/46 accepted** |
| click source mutants (option-prefix parsing, IntRange boundary, echo newline) must fail `pass_to_pass` | **3/3 detected** (573, 6 and 482 failing tests; the unmutated baseline is green) |

Commands: `make harbor-lint`, `make harbor-validate` (Docker), `vstress mutate`. Results are in `evidence/mutation_results.json` and `evidence/harbor_validation/`.

## 11. Results

> Every number in this section is produced by code from committed files. Full tables: [data/reports/report.md](data/reports/report.md). Narrative: [docs/FINDINGS.md](docs/FINDINGS.md).

### 11.1 Benchmark quality (measured)

| | Count |
|---|---|
| Base tasks generated → PASS / FLAGGED / REJECTED | 300 → **299** / 1 / 0 (bar 100/100 · line 99/100 · flowchart 100/100 PASS) |
| Abstention tasks (60 unanswerable + 60 answerable controls) | 120 → **120** PASS |
| Metamorphic variants | 72 → **71** PASS / 1 FLAGGED (OCR could not confirm x-ticks on a resized chart) |
| Perturbed variants | 210 → **173** PASS / 37 FLAGGED `information_loss_suspected` (excluded from robustness scoring) |
| Planted defects detected | **200/200**, 197 REJECTED + 3 FLAGGED; false rejections **0/300** |
| `vstress reproduce --quick` | regenerated tasks identical to the committed ones (0 spec/question/answer mismatches) |

### 11.2 Harbor packaging (measured)

| | Result |
|---|---|
| Packages exported | 21 (one per reasoning category across all three formats + 3 unanswerable) |
| `harbor lint --select ALL` | **0 findings** |
| Answer mutants killed | **143/143** (mutation score 1.00) |
| Equivalent mutants + oracle accepted | **46/46** |
| click source mutants caught by `pass_to_pass` | **3/3** (573 / 6 / 482 failing regression tests; unmutated baseline 959 passed) |
| nop / oracle `harbor run` | requires Docker: `make harbor-validate` → `evidence/harbor_validation/summary.json` |

### 11.3 Model evaluation

<!-- MODEL-RESULTS:START -->
**Preliminary results (partial run).** The evaluation is designed for 784 prompts per model: 299 base, 120 abstention tasks under conditions A and B, 71 metamorphic and 173 perturbed. The live run was stopped early by the free-tier daily quotas on both API keys, so the numbers below come from the **80 real responses collected so far** (Qwen 58, Gemini 22). They are committed in the response cache and can be re-scored offline.

| Model | Answerable accuracy | Unanswerable (A / B) |
|---|---|---|
| Gemini `gemini-3.5-flash` | 22/22 bar tasks (CI 85–100%) | not yet sampled |
| Qwen `qwen/qwen3.8-27b` | 51/51 (bar 45, line 3, flowchart 3; CI 93–100%) | hallucinated 2/3 with CANNOT_DETERMINE offered, 3/3 without |

The early signal is that answerable chart reading looks strong, while Qwen tends to invent a plausible value or node label when the answer is not in the image. The samples are small, so see [docs/FINDINGS.md](docs/FINDINGS.md) for the caveats. To complete the run: `vstress eval --online && vstress report`. Cached responses are reused and only the missing prompts are sent.
<!-- MODEL-RESULTS:END -->

## 12. Reproducibility

- **Seeds.** A single master seed, and every random decision uses `rng_for(seed, *keys)`, so any task can be regenerated on its own.
- **Versions.** `vs-bench-1.0`, `gen-1.0`, `val-1.0`, `pert-1.0`, `prompt-1.0`, `score-1.0` and `harbor-export-1.0` are stamped on every task, record and manifest.
- **Pinned environment.** Dependencies are pinned in `requirements.lock`. The Docker base image is pinned by digest, and click is pinned by commit.
- **Response cache.** Committed and content-addressed, so `eval --offline` reproduces all metrics without keys.
- **`vstress reproduce`.** Regenerates the benchmark from config and seed, diffs spec, question and answer against the committed tasks, re-scores offline, and diffs the metrics.
- **Known limit.** Rasterised pixels can vary slightly between Graphviz and FreeType builds on different operating systems, while the structured content is identical. That is why the committed images are what gets evaluated.

## 13. Repository layout

```
configs/            benchmark_v1.yaml · smoke.yaml · models.yaml · base_repo.toml
src/visionstress/
  generators/       charts.py (bar/line + render manifest) · flowchart.py (Graphviz + SVG parse) · domains.py
  questions.py      18 question categories, tolerances, ambiguity gating
  generate.py       base benchmark construction
  validation/       recompute.py (independent answers) · engine.py (L1–L4) · ocr.py
  defects/          injectors.py (8 types, 3 levels) · experiment.py
  perturb/          ops.py (7 perturbations) · engine.py (information check)
  abstention.py     unanswerable + control tasks
  metamorphic.py    transforms + explicit relations
  models/           base.py (rate limit, retry) · providers.py (Gemini, Groq, test mock) · cache.py
  eval/             prompts.py · normalize.py · scoring.py · runner.py
  diagnostics/      metrics.py · stats.py · report.py
  harbor_export/    exporter.py · mutation.py · templates/
  live.py           single-task pipeline behind the dashboard's Try it live tab
  live_models.py    live Gemini + Groq calls for the demo's Ask the models panels (caps, cache)
  pipeline.py, cli.py, schema.py, seeding.py, versions.py
dashboard/          app.py (Streamlit router: Home · Try it live · Results · Failure explorer · Validation · Harbor tasks) · views/ · tryit.py · askmodels.py (Gemini/Qwen chat panels) · style.py
tests/              ground truth · normalisation and scoring · validation and defects · Harbor export · live flow + dashboard · key rotation · live model calls (no network)
scripts/            setup_base_repo.sh · harbor_validate.sh · summarize_harbor.py
data/               benchmark_v1/ · results/ · cache/ · reports/
harbor_tasks/       exported Harbor v0.25 packages
evidence/           click baseline · Harbor lint/validation · mutation · manual review
docs/               TECHNICAL.md · FINDINGS.md · REUSE.md · DEMO_SCRIPT.md · DEPLOY.md
Dockerfile.deploy   public demo image (dashboard, keyless) · render.yaml (Render Blueprint)
```

`third_party/click/` is created by `scripts/setup_base_repo.sh` and is not committed.

## 14. Evidence index

| Claim | Evidence |
|---|---|
| click baseline is green at `base_commit` | `evidence/click_baseline_tests.log` |
| Validator catches planted defects; low false rejection | `data/results/defect_experiment.json`, `data/results/defect_missed.jsonl` |
| Per-task validation decisions | `data/benchmark_v1/*.jsonl` (`validation_log`), `data/results/validation_log.jsonl` |
| Benchmark composition, seeds, versions, tool versions | `data/benchmark_v1/benchmark_manifest.json` |
| Model responses (raw) | `data/cache/responses.jsonl`, `data/results/eval_records.jsonl` |
| Metrics and failure catalogue | `data/results/metrics.json`, `data/results/failures.jsonl`, `data/reports/report.md` |
| Harbor lint clean | `evidence/harbor_validation/lint.json` |
| Harbor nop/oracle matrix | `evidence/harbor_validation/summary.json` (42/42 runs as expected) |
| Mutation testing | `evidence/mutation_results.json` |
| Manual visual review (kept separate from automated detection) | `evidence/MANUAL_REVIEW.md` |
| Unit/integration tests | `tests/` (`make test`) |

## 15. Limitations

- **Synthetic, consistent styling.** The charts are matplotlib and the flowcharts are Graphviz. Findings describe model behaviour on clean business-style charts, and real dashboards are more varied.
- **OCR is a conservative safeguard, not an oracle.** Tesseract flags some clean tasks (the false-flag rate is reported), and the perturbation information check excludes doubtful pairs rather than scoring them.
- **Flowcharts are DAGs.** Loops are left out because they make path questions ill-posed without extra rules.
- **Two models, one sample each at temperature 0.** Small per-category cells have wide CIs, and those intervals are always shown.
- **Information preservation under perturbation is checked automatically.** It is not checked by human raters.
- **Harbor runs need Docker.** The nop/oracle matrix is produced by `make harbor-validate`, while lint and mutation testing run without Docker.

## 16. Reuse, tools and AI disclosure

- The full reuse register (versions, licences, purpose and modifications) is in [docs/REUSE.md](docs/REUSE.md).
- Main components: pallets/click (mandated base repository, BSD-3), Harbor 0.25, matplotlib, Graphviz, NetworkX, OpenCV, Tesseract/pytesseract, NumPy, Pillow, pandas, Streamlit and pytest.
- **Models evaluated:** Google Gemini (`gemini-3.5-flash`) and Groq-hosted Qwen3.8-27B, through their public APIs.
- **AI assistance:** Claude Code (Anthropic) was used as a coding assistant for code and documentation, under the team's direction and review.
- **Original contribution:**
  - ground-truth-first chart and flowchart generators;
  - dual-implementation answer validation;
  - a four-layer validator guided by render artifacts;
  - the three-level planted-defect experiment;
  - the information-preserving perturbation check;
  - the paired abstention design;
  - diagnostic metrics;
  - the Harbor exporter with mutation testing.

## License

VisionStress code: MIT (see `LICENSE`). pallets/click is BSD-3-Clause and is used unmodified at the pinned commit.
