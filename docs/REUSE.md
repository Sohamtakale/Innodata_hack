# Reuse register and technical disclosure

This register follows PRD §14. A component is listed only if it was actually integrated.

## Third-party software

| Component | Version | Intended use | Licence | Modified? |
|---|---|---|---|---|
| pallets/click | 8.3.3 (`c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0`) | Mandatory base repository. Builds the `vstress` CLI and the in-task `vs-submit` CLI; installed in every Harbor task environment; its regression tests are the `pass_to_pass` set | BSD-3-Clause | No. Used at the pinned commit. Mutation testing edits *temporary copies* only |
| Harbor | 0.25.0 | Task-package format, `harbor lint`, nop/oracle validation runs | see the Harbor package | No |
| Matplotlib | 3.11.2 | Bar and line chart rendering; artist geometry for the render manifest | Matplotlib licence (PSF-based) | No |
| Graphviz (`dot`) | system package | Flowchart layout and rendering (PNG + SVG) | EPL-1.0 | No |
| NetworkX | 3.7 | Independent graph re-derivation of flowchart answers; structure checks | BSD-3-Clause | No |
| OpenCV (headless) | 5.1.0 | Pixel checks (bar heights, line points), image processing, re-alignment | Apache-2.0 | No |
| Tesseract OCR + pytesseract | 5.x / 0.3.13 | Region OCR, leakage OCR, legibility checks | Apache-2.0 | No |
| NumPy, Pillow, pandas, PyYAML, httpx, python-dotenv | see `requirements.lock` | Numerics, image editing (perturbations, pixel defects), tables, config, HTTP, env | BSD / HPND / MIT | No |
| Streamlit | 1.68.0 | Dashboard | Apache-2.0 | No |
| pytest, pytest-json-ctrf | 9.0.2 / 0.6.5 | Unit tests; CTRF reports inside Harbor verifiers | MIT | No |
| DejaVu Sans font (bundled with Matplotlib) | n/a | Chart text, pixel-level defect and clutter text | Bitstream Vera / public domain | No |

## External services

| Service | Use |
|---|---|
| Google Gemini API | Model under evaluation (`gemini-2.5-flash` by default) |
| Groq API | Model under evaluation (`meta-llama/llama-4-scout-17b-16e-instruct`) |

Responses are cached in `data/cache/responses.jsonl`, and they are subject to each provider's terms.

## Adapted patterns (no code copied)

| Pattern | Source of the idea | How it is used here |
|---|---|---|
| SWE-bench `fail_to_pass` / `pass_to_pass` test lists | SWE-bench task format, as required by the hackathon guidelines | Feature tests for the visual answer + click regression tests |
| CTRF test reports | Harbor's task template uses `pytest --ctrf` | `grade.py` computes the reward from CTRF JSON |
| Metamorphic testing | Software-testing literature | Presentation-only transforms with explicit answer relations |
| Mutation testing | Software-testing literature, recommended by the guidelines | Answer mutants + click source mutants |
| Wilson interval, exact McNemar, percentile bootstrap | Standard statistics | Implemented from first principles in `diagnostics/stats.py` |

"Chaos Auditor" components are mentioned in the PRD as *possible* reuse. They were **not** reused.

## Original contribution

All the code in `src/visionstress/` was written for this project:

- the integrated ground-truth-first generators for charts and flowcharts;
- the dual-implementation answer validation;
- the four-layer validator, including render-artifact-guided region OCR and position-aware leakage detection;
- the three-level planted-defect experiment;
- the information-preserving perturbation check;
- the paired abstention design (conditions A and B);
- the diagnostic metrics and the Harbor exporter, including mutation testing.

## AI assistance

Claude Code (Anthropic) was used as a coding assistant to write the code and documentation, under the team's direction and review. This is declared in line with the hackathon rule that all tools and models must be disclosed.
