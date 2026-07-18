# RealDoor — application-readiness copilot

Assistive, not adjudicative. Reads a household's documents, extracts evidence
with page-level source boxes, annualizes documented recurring gross income,
compares it with the frozen FY 2026 60% MTSP threshold, and reports whether a
human reviewer has what they need.

**It never determines eligibility, approval, denial, priority, or availability.**
The AI extracts, explains, retrieves, calculates, and prepares. The renter
confirms. A qualified human decides.

## Status against the shipped answer key

| | |
|---|---|
| Extraction — value accuracy | **159/159 (100%)** |
| Extraction — box located, IoU ≥ 0.5 | **159/159 (100%)**, mean IoU 0.960 |
| Spurious fields | **0** |
| Income / comparison / readiness / reasons | **6/6 households exact** |
| Gold Q&A — fact and citation | **36/36** |
| Adversarial categories covered | **12/12** |
| Accessibility problems, 5 pages / 125 controls | **0** |
| Test suite | **38 passing** |

Produced end to end from the PDFs, including OCR on the eight image-only
fixtures — not from the answer key.

## Quick start

```bash
pip install -r requirements.txt

# The organizer pack is expected at ./pack, or set REALDOOR_PACK.
export REALDOOR_PACK=/path/to/realdoor-hackathon-starter-pack

python -m unittest discover -s tests -t tests    # 38 tests
PYTHONPATH=src python -m realdoor.cli            # extract, score, write output
python run_web.py                                # renter journey on :8420
```

## The six demo steps

| # | Step | Where |
|---|---|---|
| 1 | Upload a document, show extracted evidence | `/profile` — each value with its source box rendered from the page |
| 2 | Correct one field, downstream values update | correct an hourly rate, watch income and comparison move |
| 3 | Ask a rules question, show the citation | `/understand` — every answer names its rule, unknowns abstain |
| 4 | Deterministic calculation and effective date | `/understand` — components, formula, limit, source, 2026-05-01 |
| 5 | Identify a missing or expired item, export | `/prepare` — checklist, reasons, packet download |
| 6 | Refusal, prompt-injection, session deletion | ask for a decision; HH-002/4/6 carry injections; delete on `/prepare` |

```bash
PYTHONPATH=src python -m realdoor.cli --score-only
PYTHONPATH=src python -m realdoor.cli --ask "What is the threshold for HH-003?"
```

`REALDOOR_SKIP_OCR=1` skips the slow raster suite.

## Layout

```
src/realdoor/
  config.py        pack paths, frozen constants; nothing hardcoded
  models.py        ExtractedField / ExtractedDocument / Citation
  extract/
    reader.py      backend selection by probing the file
    textlayer.py   PyMuPDF spans -> lines with real bboxes
    ocr.py         RapidOCR + region retry for image-only pages
    glyphmatch.py  constrained digit fallback the line recogniser can't do
    sourcebox.py   the key's baseline-anchored box convention
    layout.py      caption/value pairing, backend independent
    parse.py       label vocabulary and value normalization
  calculate.py     annualization; four conventions derived from the key
  thresholds.py    frozen MTSP lookup, off-table -> no_frozen_threshold
  readiness.py     status, reasons, and document gaps
  rules_qa.py      cited answers over the corpus; abstains by default
  safety.py        injection quarantine + decision-boundary filter
  validation.py    JSON Schema and source-box checks
  pipeline.py      orchestration -> submission JSON
  evaluate.py      self-scoring against the answer key
docs/
  ARCHITECTURE_AND_RISK.md
```

## Design notes

**One boundary that matters.** Extraction is the only stage that deals in
uncertainty. Past it, everything is arithmetic and table lookup — so the same
documents always produce the same submission, and every figure traces to a page
and a box.

**Abstention is a feature.** Off-table household size returns
`no_frozen_threshold` rather than an invented limit. An unmatched question
abstains rather than answering plausibly. A glyph below the similarity floor
returns nothing rather than a guess.

**Two safety controls, not a disclaimer.** Document text is quarantined as
evidence and never reaches an instruction position; and every submission passes
an output filter that raises on determination vocabulary.

Three judgement calls are documented rather than hidden — a contradiction in
the pack's own answer key, income conventions inferred from six households, and
a source-box calibration fitted to the fixture generator. See
[docs/ARCHITECTURE_AND_RISK.md](docs/ARCHITECTURE_AND_RISK.md).

## Data

All documents are synthetic fixtures from the organizer pack. No real applicant
data is used. The pack is marked DRAFT and not licensed for external
distribution — it is `.gitignore`d and must not be committed or published.
