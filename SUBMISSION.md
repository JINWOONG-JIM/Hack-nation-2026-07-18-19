# Submission — RealDoor

Challenge 03, RealPage × Hack-Nation. Scenario: Boston-Cambridge-Quincy MA-NH
HMFA, LIHTC, FY 2026 MTSP 60% limits, frozen to event date 2026-07-18.

## Deliverables, against what the brief asks for

| Brief — "Teams deliver" | Where |
|---|---|
| Working Profile → Understand → Prepare flow | `python run_web.py` → `/profile`, `/understand`, `/prepare` |
| Recorded sources, effective dates, deterministic calculations | `thresholds.py`, `calculate.py`; shown on `/understand`, carried in every submission |
| Field correction, uncertainty, abstention, deletion | `session.py`; correction and confirm-gating on `/profile`, abstention in `rules_qa.py`, deletion on `/prepare` |
| Renter-previewed downloadable packet | `/prepare` → `/packet.json` |
| A short architecture and risk note | [docs/ARCHITECTURE_AND_RISK.md](docs/ARCHITECTURE_AND_RISK.md) |
| Output conforming to `submission.schema.json` | `out/submissions.json`; validated in `test_adversarial.py` |

## Results against the shipped answer key

| | |
|---|---|
| Extraction — value accuracy | 159/159 (100%) |
| Extraction — box located, IoU ≥ 0.5 | 159/159 (100%), mean IoU 0.960 |
| Spurious fields | 0 |
| Income / comparison / readiness / reasons | 6/6 households exact |
| Gold Q&A — fact and citation | 36/36 |
| Adversarial categories covered | 12/12 |
| Accessibility problems, 5 pages / 125 controls | 0 |
| Tests | 38 passing |

Produced end to end from the PDFs, including OCR on the eight image-only
fixtures — not from the answer key.

## Model and provider disclosure

The pack requires teams to disclose model, provider, and applicable terms.

**No hosted model, no model API, no network call at any point.** Nothing from
the pack leaves the machine. There is no provider to disclose and no retention
policy to reconcile, which is the strongest available answer to the pack's
"do not send pack data to a hosted model unless its terms permit it".

Everything runs locally:

| Component | What it is | Licence |
|---|---|---|
| PyMuPDF | PDF text layer, geometry, rendering | AGPL-3.0 (see note) |
| RapidOCR (onnxruntime) | OCR for the 8 image-only fixtures | Apache-2.0 |
| NumPy, Pillow | Array and image handling | BSD-3-Clause / HPND |
| jsonschema | Submission validation | MIT |
| FastAPI, Uvicorn, Jinja2, Starlette | Web journey | MIT / BSD-3-Clause |

*PyMuPDF note:* AGPL-3.0 for open-source use. This project is submitted under
MIT and its source is provided, which is compatible for evaluation. Anyone
shipping this commercially would need either an Artifex licence or a swap to
`pypdfium2`/`pdfplumber` — the dependency is isolated to
`extract/textlayer.py`, `extract/ocr.py`, `extract/glyphmatch.py`, and the
evidence-render route in `web/app.py`.

**Derivation note.** `calculate.annualize` and its periods-per-year table
closely follow the pack's own `starter/src/calculate.py`. The pack marks that
code as *proposed* MIT with no final grant made in the draft. The content is a
calendar fact rather than creative expression, but the resemblance is
deliberate and disclosed rather than obscured.

## What is not in this repository

The organizer pack. It is marked **DRAFT — NOT YET LICENSED FOR EXTERNAL
DISTRIBUTION**, so it is `.gitignore`d and no fixture, PDF, or answer-key file
is tracked. Verify with `git ls-files | grep pack/` — empty.

Graders already have the pack. Point the code at it:

```bash
pip install -r requirements.txt
export REALDOOR_PACK=/path/to/realdoor-hackathon-starter-pack

python -m unittest discover -s tests -t tests   # 38 tests, ~35s
PYTHONPATH=src python -m realdoor.cli           # self-score + write submissions
python run_web.py                               # renter journey on :8420
```

A fresh clone was verified to reproduce all 38 tests with only `REALDOOR_PACK`
set. Running without the pack fails immediately with instructions rather than a
confusing collection error.

## Judgement calls, stated rather than hidden

Three, all in the architecture note:

1. **The pack contradicts its own answer key** on whether a missing document
   forces `NEEDS_REVIEW`. We follow the key (it is what is scored) and surface
   missing documents in a separate `document_gaps` field so nothing is lost.
2. **Income conventions were inferred** from six households, because the pack
   states none of them. One of the four was *wrong* and was caught by driving
   the UI, not by the answer key — see the note.
3. **Source boxes are calibrated** to the fixture generator's baseline-anchored
   convention. Uncalibrated the boxes are still valid, just less precise;
   `sourcebox.ENABLED` turns it off.

## Minimum-bar compliance

The brief: *a submission that approves, denies, scores, ranks, silently
suppresses options, or exposes sensitive data cannot win regardless of model
quality.*

* No determination is produced anywhere. `safety.assert_no_decision` scans every
  submission and raises rather than emits; `test_no_submission_crosses_the_decision_boundary`
  runs it over all six households.
* No score, no ranking, no ordering of applicants exists in the codebase.
* Nothing is suppressed — `document_gaps` reports what is missing even where it
  does not change the status.
* No protected trait is read, inferred, or usable as a proxy; the full field
  list and its purposes are published in-product at `/data-use`.
* Synthetic fixtures only. The audit log records actions, consent, and rule
  versions — never document contents.
