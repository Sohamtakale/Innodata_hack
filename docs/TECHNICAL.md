# VisionStress: technical explanation

This document covers the design decisions, core assumptions, reused components, model choices and task variation strategy. It is the "Technical Explanation" deliverable in the hackathon guidelines.

---

## 1. Problem and scope

Multimodal models are used more and more to read business charts and process diagrams. A single aggregate accuracy figure hides the failures that matter in practice:

- misread values
- wrong trends
- broken paths through a flowchart
- confident answers when the information is not in the image
- answers that change when a chart is merely resized

VisionStress is an image-family-specific benchmark generator and diagnostic evaluator for **charts and diagrams**:

| Format | Reasoning tested |
|---|---|
| Bar charts | value extraction, max/min, comparison, difference, percentage change, ranking |
| Line charts | value extraction, trend period, peak/trough, series comparison, rate of change, monotonic-trend reasoning |
| Flowcharts | next step, decision branch, connectivity, path tracing, structural counting, predecessor |

Out of scope for v1: spatial scenes, medical, industrial or driving imagery, video, training or fine-tuning, and LLM-generated answer keys.

## 2. Architecture

```mermaid
flowchart LR
  A[Seeded spec<br/>data / graph] --> B[Renderer<br/>matplotlib / Graphviz]
  B --> C[Render artifacts<br/>PNG + manifest / SVG]
  A --> D[Question templates<br/>+ answer from spec]
  C --> V
  D --> V[Validation engine<br/>L1 spec · L2 render · L3 Q&A · L4 OCR/OpenCV]
  V -->|PASS| E[Benchmark v1]
  V -->|FLAGGED / REJECTED| X[Excluded + logged]
  E --> P[Perturbation engine]
  E --> M[Metamorphic pairs]
  A --> U[Abstention set<br/>unanswerable + controls]
  E --> DF[Planted-defect injectors] --> V
  E & P & M & U --> R[Model adapters<br/>Gemini · Groq] --> S[Deterministic scoring]
  R <--> K[(Response cache)]
  S --> G[Diagnostics<br/>metrics · CIs · failure catalogue]
  G --> H[Report + Streamlit dashboard]
  E --> HX[Harbor exporter<br/>click @ base_commit] --> HV[harbor lint · nop/oracle · mutation tests]
```

Every stage is a plain Python function in `src/visionstress/` and can run without the dashboard:

| Module | Responsibility |
|---|---|
| `generators/charts.py`, `generators/flowchart.py` | spec generation and rendering (manifest or SVG kept as render artifacts) |
| `questions.py` | 18 question categories; answers and tolerances derived from the spec |
| `validation/recompute.py` | *independent* answer re-derivation (numpy / networkx) |
| `validation/engine.py`, `validation/ocr.py` | the four validation layers |
| `defects/` | 8 planted-defect injectors and the detection experiment |
| `perturb/` | 7 perturbations and the information-preservation check |
| `abstention.py`, `metamorphic.py` | the answerability set and the metamorphic pairs |
| `models/` | REST adapters, rate limiting, retries, content-addressed cache |
| `eval/` | prompts (conditions A and B), normalisation, scoring, runner |
| `diagnostics/` | metrics, Wilson CIs, McNemar, bootstrap, failure catalogue, report |
| `harbor_export/` | Harbor v0.25 package exporter and mutation testing |
| `cli.py` | `vstress` CLI, built on the pinned pallets/click checkout |

## 3. Key design decisions

### 3.1 Ground truth first, never an LLM answer key

Generation always runs in the same order: **spec → render → question → answer → validate**.

- Answers come from the spec, the same structured object the image is rendered from.
- The validator re-derives every answer with a **second, independent implementation**: numpy for charts and networkx for graphs. It shares no code with the question generator.
- Any disagreement rejects the task. This is how the `incorrect_answer_key` defects are caught.

### 3.2 Tolerances follow the visual information

| Situation | Numeric tolerance |
|---|---|
| Value labels printed on the chart | exact (±0.5 on integer data) |
| No value labels | reading tolerance of 3% of the axis range |
| Derived quantities (differences, % change) | the reading uncertainty propagated through the formula by corner analysis, plus rounding |

**Ordinal questions** (max, ranking, peak, top series, "largest decrease") are only generated when every relevant gap is larger than twice the reading tolerance, so the correct answer is visually unambiguous. Layer 3 re-checks this ("ambiguity").

### 3.3 Four validation layers, where *render artifacts* tell the validator where to look

| Layer | Checks | Typical defects caught |
|---|---|---|
| L1 spec | required fields, finite values in axis range, unique labels, DAG / reachability / decision Yes+No edges, question references exist, independent answer re-derivation, answerability label | wrong answer key, non-existent reference, mislabelled answerability |
| L2 render | image loads / not blank / size; manifest (matplotlib artists) or Graphviz SVG vs spec: title, axis labels, tick labels vs axis scale, every bar / point drawn with the spec value, legend, node labels, **edge set**, unexpected annotations | wrong axis label, wrong scale, missing element, rewired edge, altered node label, render-time answer leakage |
| L3 Q&A | answerability of referenced elements, ordinal ambiguity, tolerance presence, answer leaking into the question | invisible references, ambiguous ranks |
| L4 pixels | OpenCV bar-height recovery and line-point presence; **region OCR**; whole-image + stray-text OCR for answer leakage; empty-region detection | *pixel-level* edits that never touch the manifest |

How region OCR works:

1. The render artifact records *where* each piece of text was drawn.
2. Tesseract reads the pixels in that region.
3. The result is compared with what the **spec** says should be there.

Status rules:

- Hard evidence (structural mismatch, re-derivation failure, a confident OCR contradiction, missing pixels) → **REJECTED**.
- Weak evidence (OCR could not confirm something) → **FLAGGED**.
- Only **PASS** tasks enter the evaluation set.

### 3.4 Planted defects at three injection levels

A validator that only ever sees valid tasks proves nothing, so defects are injected at three levels:

| Level | What is corrupted | What can catch it |
|---|---|---|
| `spec` | the task record (answer key, question text) | L1 |
| `render` | the image is re-rendered from a corrupted configuration; the spec is left intact | L2 and L4 |
| `pixel` | the PNG is edited after rendering; the manifest / SVG is *not* updated | only L4 (OpenCV / OCR) |

The `pixel` level is there to show that detection does not depend on the generator's own bookkeeping.

The report separates REJECTED from FLAGGED, gives detection rates per defect type and per injection level, and states the false-rejection and false-flag rates on the clean benchmark. A defect counts as detected only if the **automated** validator flagged or rejected it.

### 3.5 Robustness without changing the task's meaning

Perturbations (blur, noise, low resolution, label degradation, contrast, rotation, clutter) are seeded, and their parameters are stored with each task.

- The spec, and therefore the expected answer, is unchanged by construction.
- To re-check answerability, each perturbed image is geometrically re-aligned (resolution restored, rotation undone), and the answer-critical labels are OCR'd.
- If a label that was legible before is no longer legible, the pair is **FLAGGED** as `information_loss_suspected` and excluded from robustness scoring.
- Tesseract is a much weaker reader than a person or a VLM, so this check is deliberately conservative: it excludes doubtful pairs rather than scoring them.
- Robustness is reported on **matched pairs**: accuracy retention, paired difference with a bootstrap CI, and an exact McNemar test.

### 3.6 Abstention under two prompting conditions

Answerability is binary. Each unanswerable task is paired with an **answerable control on the same image**:

| Format | Unanswerable constructions |
|---|---|
| bar | category not in the chart; bar occluded ("no data") |
| line | period outside the plotted range; data point missing (gap) |
| flowchart | step not in the diagram; attribute a flowchart never encodes (duration, owner, cost) |

Prompting conditions:

- **Condition A** asks for `{"answer": …, "status": "ANSWERED" | "CANNOT_DETERMINE"}`.
- **Condition B** uses the same image and question with no abstention option. Uncertainty is detected from a null answer or from explicit "cannot be determined / not shown" language.
- The answer-format hint is computed from the *surface* form of the question, so the prompt never reveals answerability.

Metrics are reported separately for A and B: abstention accuracy, hallucination rate, false-abstention rate and answerable accuracy.

### 3.7 Metamorphic relations are explicit

Each transform declares its relation to the original:

- **charts:** resize, translate, recolor, label repositioning, category reorder
- **flowcharts:** LR layout, node-order shuffle, translate, recolor

In v1 every question category is presentation-invariant, so the declared relation is always `identical_answer`. The relation table still exists, so a future position-based question would be marked `answer_may_change` and not mis-scored.

Consistency means that two responses agree within the task tolerance, or that both abstain. Correctness is reported alongside: consistent and correct vs consistent but wrong.

### 3.8 Deterministic scoring

There is no LLM judge. The normaliser handles:

- unicode minus signs, thousands separators, `%`, units and `k`/`M` suffixes
- "198 000" for a value given in thousands
- case and quotes on labels, plus fuzzy matching at ≥ 0.92
- list formats (JSON arrays, `A -> B`, `A, B`, `Mar-Apr`)
- yes/no/true/false

Every failure is assigned one of 16 categories: `numerical_extraction_error`, `axis_scale_misunderstanding`, `percentage_calculation_error`, `sign_error`, `arithmetic_error`, `incorrect_comparison`, `ranking_error`, `trend_misinterpretation`, `series_confusion`, `flowchart_path_error`, `decision_branch_error`, `node_connectivity_error`, `structural_counting_error`, `hallucinated_answer`, `incorrect_abstention`, `format_error` (+ `other_error`).

### 3.9 Statistics

- Proportions use Wilson 95% intervals.
- Model-vs-model and original-vs-perturbed comparisons are paired: exact McNemar on discordant pairs, plus a percentile bootstrap of the accuracy difference.
- Sample sizes are always printed.
- There is no composite "reliability score". This follows PRD §8.

## 4. Reproducibility

| Mechanism | Where |
|---|---|
| Fixed master seed; every random decision uses `rng_for(seed, *keys)`, so any single task can be regenerated in isolation | `seeding.py` |
| Versions (benchmark, generator, validator, perturbation, prompt, scoring) stamped into every task, record and manifest | `versions.py` |
| Saved configuration copied into `benchmark_manifest.json` with tool versions (graphviz, tesseract, matplotlib, OpenCV) | `pipeline.py` |
| Content-addressed response cache: sha256 of (provider, model, prompt version, condition, prompt, image bytes) | `models/cache.py` |
| Offline mode: re-scores from the committed cache with no network; every record is labelled `live`, `cache` or `missing` | `eval/runner.py` |
| `vstress reproduce`: regenerates the benchmark from config + seed and diffs spec / question / answer against the committed tasks, then re-scores offline and diffs the metrics | `cli.py` |
| Docker image pinned by digest; `requirements.lock` holds exact versions | `Dockerfile` |

Known limit: rendered pixels can differ between operating systems when the Graphviz or FreeType versions differ. Specs, questions and answers are bit-identical. That is why the committed images are what offline evaluation uses, and why `reproduce` compares the *structured* task content.

## 5. Mandatory repository and Harbor packaging

The organisers require every submission to use one of pallets/click, colinhacks/zod or open-source-parsers/jsoncpp, pinned at a verified commit, and to emit Harbor v0.25 task packages. VisionStress uses **pallets/click @ 8.3.3** (`c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0`) in three real roles:

1. **Baseline proof.** `scripts/setup_base_repo.sh` clones the commit, installs it and runs click's own test suite. The result is in `evidence/click_baseline_tests.log`.
2. **Tooling.** The `vstress` CLI and the in-container `vs-submit` answer CLI are both built on that exact click checkout.
3. **Task packages.** Every exported Harbor task builds `/app/click` at `base_commit` in its environment. The task's `pass_to_pass.json` lists 961 click regression tests, and they must still pass against the agent's copy of the repo (collected as an artifact). `fail_to_pass.json` lists the visual-answer feature tests.

The reward follows the guideline rule exactly:

- 0.0 if any regression test fails;
- otherwise the share of passing feature tests.

| Package detail | Choice |
|---|---|
| `task.toml` schema | 1.4; `base_commit` / `base_repo` / `license` live under `[metadata]`, because unknown top-level keys fail `harbor lint` |
| Verifier | separate verifier image; tests are never copied into the agent image |
| Agent | non-root `agent` user |
| Images and dependencies | image pinned by digest; pinned pytest and CTRF plugin baked into the verifier image |
| `harbor lint --select ALL` | clean |
| Expected matrix | nop → 0.0 (a placeholder answer fails all three feature tests while click's tests pass); oracle → 1.0 |

**Mutation testing.**

- Answer mutants (wrong values just outside tolerance, ×10 scale, sign flips, wrong labels, reordered lists, flipped booleans, hallucinated answers, wrong status, malformed or missing files) must be killed.
- Equivalent mutants (same answer in another accepted format) and the oracle must be accepted.
- Three click source mutants (option-prefix parsing, IntRange boundary, echo newline) must make the regression tests fail.

## 6. Model choices

| Provider | Model | Why |
|---|---|---|
| Google Gemini | `gemini-3.5-flash` (configurable in `configs/models.yaml`) | current mainstream Flash model with native JSON output and built-in thinking. `gemini-2.5-flash` is closed to new API users; `gemini-3.8-flash` took about 67 s per chart, too slow for 783 prompts |
| Groq | `qwen/qwen3.8-27b` | open-weights vision model from a different family (Alibaba Qwen) on fast inference, which gives the comparison diagnostic value. It is the only vision model this Groq key serves: Llama 4 Scout, the original plan, had been withdrawn |

Both adapters are thin REST clients built on `httpx`, with no vendor SDK. Settings: temperature 0, JSON output, Gemini output budget 8,192 tokens (thinking counts against it), Groq paced at 3.5 requests/min to stay under the free tier's 8,000 tokens/min, client-side rate limiting, exponential backoff on 408/429/5xx, latency logging, and full raw responses stored.

Because Groq can reject JSON mode when the output fails its own JSON validation, the Groq adapter retries once in free-text mode, and the deterministic parser handles the result. A mock adapter exists only for tests and smoke runs. Its outputs are labelled `mock` and are never reported.

## 7. Task variation strategy

Variation is built in on several independent axes:

- **Format:** bar, line or flowchart, with 6 business domains for bars, 4 for lines and 5 for flowcharts.
- **Category:** 18 categories, balanced by a least-covered-first scheduler.
- **Difficulty:** element count, series count, value labels on or off, node, edge and decision count, and calculation steps. All of these are stored as measured metadata.
- **Answer type:** number, label, list or bool. Unanswerable tasks use null.
- **Visual condition:** clean, 7 perturbations, or 7 metamorphic transforms.
- **Prompting condition:** A or B.

Questions differ in reasoning, not just wording. For example, "difference between highest and lowest" needs both arg-max and arg-min plus subtraction, while "trend period" needs pairwise differences and an arg-min over them.

## 8. Assumptions and limitations

- OCR (Tesseract) is an independent safeguard, not proof. It produces some flags on clean images (reported as the false-flag rate), and it is conservative in the perturbation information check.
- Flowcharts are DAGs in v1. Loops are realistic in real processes, but they make path questions ill-posed without extra rules.
- Charts are synthetic, generated with matplotlib and Graphviz in a consistent style. Findings describe behaviour on clean, synthetic business charts. Real-world dashboards add style variety that v1 does not cover.
- Two model integrations only, each at temperature 0 with a single sample per prompt.
- Automated validation and manual review are kept separate. Manual inspection notes are in `evidence/MANUAL_REVIEW.md` and are never counted as automated detections.

## 9. Tools and AI assistance (declaration)

- **Third-party libraries:** see [REUSE.md](REUSE.md).
- **Models evaluated:** Gemini and Groq/Qwen3.8-27B, through their public APIs.
- **AI coding assistant:** Claude Code (Anthropic) was used to help write the code and documentation, under the team's direction and review.
