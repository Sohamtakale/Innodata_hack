# VisionStress evaluation report

_Generated automatically from `data/results/metrics.json`, `data/results/defect_experiment.json` and `data/benchmark_v1/benchmark_manifest.json`. Every number below is computed by code; no AI-written summaries._

## Benchmark

| set | status counts |
|---|---|
| base | {'PASS': 299, 'FLAGGED': 1} |
| abstention | {'PASS': 120} |
| metamorphic | {'PASS': 71, 'FLAGGED': 1} |
| perturbed | {'PASS': 173, 'FLAGGED': 37} |
| defects | {'REJECTED': 197, 'FLAGGED': 3} |

Generation throughput: **10.42 tasks/s**; validation throughput: **7.31 tasks/s** (8 workers, OCR on).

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

## Reading these numbers

- Confidence intervals are 95% Wilson intervals; paired differences use a percentile bootstrap.
- Small differences whose CI includes 0 (or McNemar p >= 0.05) are not treated as findings.
- Robustness pairs only include perturbed tasks whose answer-critical labels passed the information-preservation check.
