# Findings

Every number here comes from committed files: `data/results/*.json`, `data/benchmark_v1/benchmark_manifest.json`, `evidence/*`. The auto-generated tables are in [data/reports/report.md](../data/reports/report.md).

## 1. The benchmark validates itself, and the validator is measured

**Finding 1. Independent re-derivation plus pixel checks caught every planted defect without rejecting any clean task.**

- 200 defects of 8 types were injected into valid tasks: 50 at spec level, 90 at render level and 60 at pixel level.
- All 200 were detected: 197 REJECTED and 3 FLAGGED only. The 95% CI for detection is 98.1–100%.
- On the 300 clean base tasks, false rejections were 0/300 (CI 0–1.3%) and false flags were 1/300.

| Defect type | Layer that caught it (checks that fired) |
|---|---|
| incorrect answer key | L1 answer re-derivation (25/25) |
| incorrect axis label | L2 manifest (render level, 13/13) · L4 region OCR (pixel level, 12/12; 3 of them only FLAGGED) |
| incorrect axis scale | L2 tick-vs-scale (25/25) and L4 OCR (25/25), each sufficient on its own |
| missing chart element | L4 OpenCV bar and line-point recovery (pixel level 21/21) · L2 SVG nodes and edges (render level) |
| incorrect flowchart connection | L2 SVG edge set vs spec (25/25) |
| altered node label | L2 SVG labels (render) · L4 region OCR (pixel, 13/13) |
| answer leakage | L4 position-aware OCR + stray-text pass (21) · L2 manifest annotations (11) |
| nonexistent reference | L1 reference check (25/25) |

**Finding 2. Pixel-level detection does not rely on the generator's bookkeeping.**

- The 60 pixel-level defects were made by editing the PNG after rendering. The manifest and SVG were left saying the image was fine.
- All 60 were still detected (57 rejected, 3 flagged), entirely by OpenCV and OCR evidence read from the pixels.

**Finding 3. Weak evidence leads to a flag, never a silent pass or a wrong rejection.**

- The only flag on a clean task is Tesseract reading the y-tick "7.5" as "75" (`line-0067`). The validator treats a "digits-only" mismatch as unconfirmed (FLAGGED), not contradictory.
- In the perturbation set, 37/210 variants were FLAGGED `information_loss_suspected` and excluded from robustness scoring.
  - Most are heavy blur or low resolution on charts with many labels.
  - A manual check of some of them (`evidence/MANUAL_REVIEW.md`) found the labels still legible to a person. The check is therefore *conservative*: it gives up some sample size to keep unanswerable pairs out.

**Finding 4. Manual review found semantic issues that automated validation cannot see.** It is kept separate from the automated numbers.

- Some flowchart decisions had the remediation on the wrong branch.
- Some decisions were detached from the step that feeds them.
- Some question wording was ungrammatical.

All of these were internally consistent, so no validator layer could flag them. They were fixed in the generator and v1 was regenerated (details in `evidence/MANUAL_REVIEW.md`).

## 2. Harbor packaging on the mandated base repository

**Finding 5. The packages pass Harbor's full linter, and their tests separate right from wrong answers.**

- `harbor lint --select ALL` reports 0 findings on all 21 packages.
- Answer mutants:
  - 143/143 wrong submissions are killed: off-tolerance values, ×10 scale, sign flips, wrong labels, reordered or dropped list items, flipped booleans, wrong status, hallucinated answers to unanswerable questions, malformed or missing answers.
  - 46/46 equivalent submissions and oracles are accepted: number as a string, a value inside the tolerance, case or quote variants, "A -> B" path strings, and Yes/No text.
- click source mutants: all 3 make the `pass_to_pass` click regression set fail, with 573, 6 and 482 failing tests. That forces the task reward to 0, as the guideline reward rule requires. The unmutated baseline is green: 959 passed, 1 skipped, 1 xfailed.
- The mutation harness had a bug that made all oracles look rejected and all mutants look killed. It was caught because equivalent mutants *must pass*. That is the reason this check exists, and a regression test now covers it.

## 3. Model behaviour

<!-- MODEL-FINDINGS:START -->
*Pending the live evaluation run.* The live run needs `GEMINI_API_KEY` and `GROQ_API_KEY` in `.env`: `vstress eval --online && vstress report`. This section will be written from `data/results/metrics.json` and the failure catalogue, covering:

- accuracy by format and category with Wilson CIs;
- the paired Gemini vs Llama-4-Scout comparison (McNemar);
- robustness retention per perturbation on matched pairs;
- hallucination rate on unanswerable tasks, condition A vs condition B;
- metamorphic consistency, consistent-and-correct vs consistent-but-wrong;
- the dominant failure categories with concrete examples.
<!-- MODEL-FINDINGS:END -->

## 4. Threats to validity

- **Synthetic styling.** Every chart uses one matplotlib or Graphviz style. Model accuracy here is likely an *upper bound* for messier real-world charts.
- **OCR conservatism.** Flagged tasks and pairs are excluded, so slightly easier images may be over-represented in the robustness set.
- **Sample sizes.** Some category × perturbation cells are small (about 10 tasks). Confidence intervals are always reported, and cells under 10 are not interpreted.
- **Single sample at temperature 0.** Provider-side non-determinism is not measured.
