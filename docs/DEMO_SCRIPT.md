# Demo script

There are two formats:

- **(A)** a recorded walkthrough of 5–7 minutes for the submission;
- **(B)** the live presentation on 20 December.

Both follow the same story:

> *"A single accuracy number hides how vision models fail on charts and diagrams. VisionStress generates tasks whose answers are known before the image exists, proves its own validator catches bad tasks, and then shows exactly where Gemini and Qwen break."*

## Before you record

```bash
docker compose build              # or: make setup  (local venv + click baseline)
docker compose up dashboard       # http://localhost:8501
```

Open the following in tabs:

- the dashboard
- `data/reports/report.md`
- one image each from `data/benchmark_v1/images/`
- `harbor_tasks/` in the editor
- `evidence/`

---

## (A) Recorded walkthrough, about 6 minutes

| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | README hero section | The problem: models read business charts and process diagrams, and one accuracy number hides misread values, broken paths, hallucinated answers and layout sensitivity. VisionStress covers bar charts, line charts and flowcharts. |
| 0:30–1:15 | Terminal: `vstress inspect bar-0003` (spec JSON, question, answer, validation log) | **Ground truth first.** Seeded spec, then render, then question, then the answer computed from the spec. A second implementation (numpy / networkx) re-derives every answer. No LLM is involved in the answer key. |
| 1:15–2:15 (alt.) | Dashboard → **▶ Try it live**: generate a bar chart (seed 42), *Run the 4-layer validator* (all layers pass), *Plant defect* "Missing chart element" (bar erased at pixel level, caught by `L4 pixel_bars_present`), then *Apply* blur (information preserved) | The same story, live. Nothing is pre-recorded; every click runs the pipeline. Use this when presenting from the deployed link. |
| 1:15–2:15 | Dashboard → *Validation explorer*: a PASS task and its four-layer log; then a planted defect such as `answer_leakage` at pixel level or `incorrect_flowchart_connection` | **The validator is tested, not assumed.** 8 defect types injected at spec, render and pixel level. Pixel defects never touch the generator's records, so only OCR/OpenCV can catch them. Read out the detection rate, the false-rejection rate and the per-level table. |
| 2:15–3:30 | Dashboard → *Model comparison* | Accuracy by format and category with 95% CIs. Paired model comparison (McNemar). Robustness under the 7 perturbations on matched pairs only, with information-loss pairs excluded. |
| 3:30–4:30 | Dashboard → *Failure explorer*: filter `hallucinated_answer`, then `axis_scale_misunderstanding` | **Abstention.** Same image and question; condition A allows CANNOT_DETERMINE, condition B does not. Show the hallucination rate jumping in B. Click two concrete failures and show the image, question, expected answer, raw model response and failure category. |
| 4:30–5:30 | `harbor_tasks/vs-…/` tree, `task.toml` `[metadata] base_commit`, `evidence/harbor_validation/summary.json`, `evidence/mutation/` | **Mandatory Harbor packaging.** Every exported task builds pallets/click at `c06d2d0…`. 961 click regression tests make up `pass_to_pass` and the visual answer tests make up `fail_to_pass`. `harbor lint` is clean, nop scores 0.0, oracle scores 1.0, and the mutation score is shown. |
| 5:30–6:00 | `vstress reproduce --quick` output | Reproducible offline from the committed cache. Close with limitations: synthetic style, Tesseract conservatism, two models. |

## (B) Live presentation, 20 December (8–10 minutes plus Q&A)

1. **Hook (30 s).** Show one bar chart. Ask the room: "What's the percentage change from Q2 to Q4?" Then reveal what each model answered.
2. **Architecture (1 min).** Show the mermaid diagram from the README. Make one point: generation and validation are *independent implementations*.
3. **Live generation (1.5 min).** From the deployed link: the **▶ Try it live** tab. Let a judge pick the seed, then walk through generate → validate → plant defect → perturb → "you be the model". Terminal fallback:
   ```bash
   vstress build --config configs/smoke.yaml
   vstress inspect <id>
   ```
   Show a freshly generated task passing validation, then one planted defect being rejected and the reason why.
4. **Results (3 min).** Use the dashboard's Model comparison and Failure explorer, as in walkthrough segments 2:15–4:30.
5. **Harbor (1.5 min).**
   - Run `harbor lint harbor_tasks/vs-*`, which comes back clean.
   - Show `evidence/harbor_validation/summary.json` with the nop/oracle matrix.
   - If Docker is warm, run `harbor run -p harbor_tasks/<one task> -a oracle` live. It takes about 1–2 minutes the first time because of the image build, so build it beforehand.
6. **Limitations and next steps (1 min).** More chart styles and real-world chart sources, loops in flowcharts, more models, and human-rated ambiguity.

### Questions to rehearse

- **"How do you know your answer keys are right?"**
  - Two independent implementations must agree. The four-layer validator reads the actual pixels.
  - Planted defects measure how many bad tasks the validator catches. The clean set measures how often it wrongly rejects.
- **"Why is OCR flagging some clean tasks?"**
  - Tesseract is weaker than a VLM. Flags are excluded from evaluation and never counted as errors.
  - The false-flag rate is reported.
- **"Are perturbed tasks still answerable?"**
  - Answer-critical labels are OCR'd after the image is re-aligned. If they become illegible, the pair is excluded as information-loss.
- **"Why click?"**
  - It is the mandated base repository.
  - The CLIs are built on it.
  - Every Harbor task compiles it at the pinned commit, and its regression suite gates the reward.
- **"Is it reproducible?"**
  - Fixed seeds and versions are stamped everywhere.
  - The content-addressed response cache is committed.
  - `vstress reproduce` diffs a regenerated benchmark against the committed one.

## Backup plan

If there is no network or Docker during the live demo:

- Everything except the live model calls and the `harbor run` runs offline from the committed cache: `vstress eval --offline`, the dashboard and the report.
- Keep the screen recording from (A) open as a fallback.
