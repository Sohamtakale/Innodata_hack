# Manual visual review (benchmark v1)

This is a human spot-check of rendered images against their questions and stored answers. It is **kept separate from the automated validation numbers**. Nothing here is counted as an automated detection in `data/results/defect_experiment.json`.

Date: 2026-12-06 · Benchmark `vs-bench-1.0`, seed 42.

| Task | Status | Question (short) | Stored answer | Read from image | Verdict |
|---|---|---|---|---|---|
| bar-0021 | PASS | highest − lowest tickets (no value labels) | 59 (±6) | Mobile ≈ 88, Data ≈ 29 → ≈ 59 | correct |
| line-0033 | PASS | Retail margin change Q4-23 → Q2-24 | −2 (±2.4) | 23 → 21 | correct |
| flowchart-0041 | PASS | step immediately before "Order Complete" | Pack Items | Pack Items → Order Complete | correct |
| flowchart-0077 | PASS | step immediately before "Fraud check clear?" | Screen for Fraud | Screen for Fraud → Fraud check clear? | correct |
| bar-abst-001-u | PASS | exact revenue for West | null (unanswerable) | West bar hidden by hatched "no data" box | correctly unanswerable |
| flowchart-abst-001-u | PASS | team member responsible for "Sign Contract" | null (unanswerable) | flowchart has no owner information | correctly unanswerable |
| bar-0074__p-rotation | PASS | how much higher is Design than Sales | 8 (±1) | value labels 54 and 46 are legible after rotation | correct, information preserved |
| flowchart-0053__m-node_reorder | PASS | step immediately before "Documents complete?" | Collect Documents | same structure, different layout | correct, relation holds |

## Issues found during manual review and fixed before freezing v1

1. **Inverted decision semantics.** Nine decisions put the remediation on the wrong branch, for example "Vulnerabilities found? → No → Patch Dependency". They were reworded so "No" is always the exception path ("Security scan clean? → No → Patch Dependency").
2. **Decisions detached from their context.** For example, "Tag Release → Staging healthy?". Every decision now has an anchor step and is placed directly after it ("Run Smoke Tests → Staging healthy?").
3. **Ungrammatical chart questions.** For example, "What is the tickets for Payments?". Questions now use a measure phrase per domain ("the number of support tickets").

All three were fixed in the generator, and the benchmark was regenerated from scratch with the same seed. The automated validator could not have caught them: they are semantically odd but internally consistent, which is exactly what manual review is for.

## Known cosmetic limitations (not fixed in v1)

- When a decision's "No" branch ends the process, the alternative end state is picked at random from the domain's end states. This can produce combinations such as "Backorder Item → Order Cancelled", where "Order On Hold" would read more naturally. The answer keys are unaffected.
- Rotation perturbations tilt the gridlines, so bar heights must be read from the value labels, not by eye against the grid. The information check confirms the answer-critical labels are still legible.
- Tesseract flags some human-legible text as unconfirmed. Examples: the blurred labels in `bar-0018__p-blur`, and "7.5" read as "75" on `line-0067`. Those tasks are FLAGGED and excluded from scoring, not mis-scored.
