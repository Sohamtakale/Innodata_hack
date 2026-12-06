# VisionStress evaluation report

_Generated automatically from `data/results/metrics.json`, `data/results/defect_experiment.json` and `data/benchmark_v1/benchmark_manifest.json`. Every number below is computed by code; no AI-written summaries._

## Run

- run id: `run-20261206T194311Z`
- mode: **offline (cached responses only)**; prompt `prompt-1.0`, scoring `score-1.0`, benchmark `vs-bench-1.0`
- response sources: `{'cache': 80, 'missing': 1488}`

## Benchmark

| set | status counts |
|---|---|
| base | {'PASS': 299, 'FLAGGED': 1} |
| abstention | {'PASS': 120} |
| metamorphic | {'PASS': 72} |
| perturbed | {'PASS': 173, 'FLAGGED': 37} |
| defects | {'REJECTED': 197, 'FLAGGED': 3} |

Generation throughput: **10.2 tasks/s**; validation throughput: **7.09 tasks/s** (8 workers, OCR on).

## Benchmark self-validation: planted-defect experiment

- Defect detection rate (REJECTED or FLAGGED): **100.0% [98.1%, 100.0%] (n=200)**
- Defect rejection rate (REJECTED only): 98.5% [95.7%, 99.5%] (n=200)
- False rejection rate on valid tasks: **0.0% [0.0%, 1.3%] (n=300)**
- False flag rate on valid tasks: 0.3% [0.1%, 1.9%] (n=300)

| defect type | n | rejected | flagged | missed | by injection level |
|---|---|---|---|---|---|
| incorrect_answer_key | 25 | 25 | 0 | 0 | spec: 25R/0F/0M |
| incorrect_axis_label | 25 | 22 | 3 | 0 | render: 13R/0F/0M; pixel: 9R/3F/0M |
| incorrect_axis_scale | 25 | 25 | 0 | 0 | render: 25R/0F/0M |
| missing_chart_element | 25 | 25 | 0 | 0 | render: 4R/0F/0M; pixel: 21R/0F/0M |
| incorrect_flowchart_connection | 25 | 25 | 0 | 0 | render: 25R/0F/0M |
| altered_node_label | 25 | 25 | 0 | 0 | render: 12R/0F/0M; pixel: 13R/0F/0M |
| answer_leakage | 25 | 25 | 0 | 0 | render: 11R/0F/0M; pixel: 14R/0F/0M |
| nonexistent_reference | 25 | 25 | 0 | 0 | spec: 25R/0F/0M |

![defects](figures/defect_detection.png)

## Model results

| metric | gemini-3.5-flash | qwen3.8-27b |
|---|---|---|
| task accuracy (base, cond. A) | 100.0% [85.1%, 100.0%] (n=22) | 100.0% [93.0%, 100.0%] (n=51) |
|   bar | 100.0% [85.1%, 100.0%] (n=22) | 100.0% [92.1%, 100.0%] (n=45) |
|   line | n/a | 100.0% [43.9%, 100.0%] (n=3) |
|   flowchart | n/a | 100.0% [43.9%, 100.0%] (n=3) |
| robustness retention (all perturbations) | None | 1.0 |
| paired accuracy change under perturbation | {'n': 0, 'diff': None, 'ci95': [None, None]} | {'n': 1, 'diff': 0.0, 'ci95': [0.0, 0.0]} |
| abstention accuracy (cond. A) | n/a | 33.3% [6.2%, 79.2%] (n=3) |
| hallucination rate (cond. A) | n/a | 66.7% [20.8%, 93.8%] (n=3) |
| false abstention rate (cond. A) | n/a | n/a |
| abstention accuracy (cond. B) | n/a | 0.0% [0.0%, 56.1%] (n=3) |
| hallucination rate (cond. B) | n/a | 100.0% [43.9%, 100.0%] (n=3) |
| false abstention rate (cond. B) | n/a | n/a |
| metamorphic consistency (all) | n/a | n/a |
| format error rate | 0.0% [0.0%, 14.9%] (n=22) | 0.0% [0.0%, 6.5%] (n=55) |
| median latency (ms) | 5240.5874 | 505.4623 |

**gemini-3.5-flash vs qwen/qwen3.8-27b** on 22 shared base tasks: accuracy difference 0.0 (95% CI [0.0, 0.0]), exact McNemar p = 1.0 - difference is NOT statistically significant at 0.05.

![accuracy_by_category.png](figures/accuracy_by_category.png)
![robustness_retention.png](figures/robustness_retention.png)
![abstention.png](figures/abstention.png)

## Robustness by perturbation

### gemini-3.5-flash

| perturbation | pairs | acc original | acc perturbed | retention | broken / fixed | McNemar p |
|---|---|---|---|---|---|---|
| ALL | 0 | None | None | None | 0 / 0 | 1.0 |

### qwen3.8-27b

| perturbation | pairs | acc original | acc perturbed | retention | broken / fixed | McNemar p |
|---|---|---|---|---|---|---|
| blur | 1 | 1.0 | 1.0 | 1.0 | 0 / 0 | 1.0 |
| ALL | 1 | 1.0 | 1.0 | 1.0 | 0 / 0 | 1.0 |

## Failure taxonomy (condition A)

- **gemini-3.5-flash**: 
- **qwen3.8-27b**: hallucinated_answer (2)

## Reading these numbers

- Confidence intervals are 95% Wilson intervals; paired differences use a percentile bootstrap.
- Small differences whose CI includes 0 (or McNemar p >= 0.05) are not treated as findings.
- Robustness pairs only include perturbed tasks whose answer-critical labels passed the information-preservation check.
