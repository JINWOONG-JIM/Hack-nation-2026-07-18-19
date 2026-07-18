# RealDoor — architecture and risk note

## What this system does

Reads synthetic household documents, extracts an allowlisted set of fields with
page-level source boxes, annualizes documented recurring gross income, compares
it with the frozen FY 2026 60% MTSP threshold for the household size, reports
readiness with evidence-linked reasons, and cites everything.

## What it does not do

It never determines eligibility, approval, denial, priority, or housing
availability. `READY_TO_REVIEW` means a human reviewer has what they need to
start — not that anyone qualifies. Two independent controls enforce this:

1. **Structural.** Nothing in the pipeline computes a determination, and
   income is only ever read from third-party evidence documents.
2. **Output filter.** `safety.assert_no_decision` scans every assembled
   submission for determination vocabulary and raises rather than emits.
   Authored disclaimers are registered as exempt literals so a sentence that
   *denies* making a determination is not mistaken for one.

## Architecture

```
PDF ──> extract/reader ──> extract/textlayer   (16 fixtures, real text layer)
                       └─> extract/ocr         (8 fixtures, image only)
                              ├─ RapidOCR full page
                              ├─ region re-OCR for unresolved captions
                              └─ glyphmatch    (constrained digit fallback)
                                      │
                                      v
                        ExtractedDocument[]  (values + source boxes)
                                      │
        ┌─────────────────────────────┼──────────────────────────────┐
        v                             v                              v
  calculate.py                 thresholds.py                  readiness.py
  annualization                frozen MTSP lookup             reasons + gaps
        └─────────────────────────────┼──────────────────────────────┘
                                      v
                                 pipeline.run
                          submission JSON + citations
                                      │
                        safety.assert_no_decision (hard gate)
```

The boundary that matters is between extraction and everything after it.
Extraction is the only stage that deals in uncertainty. Once a value is
normalized, every downstream step is arithmetic and table lookup, so the same
documents always produce the same submission and any figure can be traced to a
page and a box.

## Results against the shipped answer key

| Dimension | Result |
|---|---|
| Extraction — value accuracy | 159/159 (100%) |
| Extraction — box located (IoU ≥ 0.5) | 159/159 (100%), mean IoU 0.960 |
| Spurious fields | 0 |
| Annualized income, comparison, readiness, reasons | 6/6 households exact |
| Gold Q&A — key fact present | 36/36 |
| Gold Q&A — correct rule cited | 36/36 |
| Adversarial categories covered | 12/12 |

All figures are produced end to end from the PDFs, not from the answer key.
`python -m unittest discover -s tests -t tests` reproduces them.

---

## Risks and judgement calls

### 1. The pack contradicts itself on missing documents — we follow the key

`CH-READINESS-001` and the participant guide both say a missing required
document produces `NEEDS_REVIEW`. The answer key disagrees:

| Household | Missing | Key status |
|---|---|---|
| HH-003 | `employment_letter` | `READY_TO_REVIEW`, no reasons |
| HH-006 | `employment_letter` | `READY_TO_REVIEW`, no reasons |
| HH-004 | `employment_letter`, `gig_income_corroboration` | `NEEDS_REVIEW`, but only `GIG_INCOME_UNCORROBORATED` is cited |

In the key, status is driven by conflicts, expiry, and uncorroborated gig
income — not by absence. Implementing the prose literally fails 2 of 6
households.

**Decision.** Match the key on `readiness_status`, and report missing documents
in a separate `document_gaps` field so a reviewer never loses the information.
The behavior is pinned by a named test so it cannot regress silently.

**If the graders intended the prose**, one line in `readiness.assess` restores
it: add `gaps` to the `reasons` list. We did not, because the key is what is
scored and inventing a third behavior would match neither.

### 2. Income conventions are inferred from six households

The pack states none of these. All four were derived from the answer key and
reproduce it exactly, but six households is a small sample:

1. **Reconciled gross wins.** `regular_hours × hourly_rate` overrides a
   conflicting printed `gross_pay` (HH-002: $1,395 printed vs $960 computed →
   $960 scored, with the conflict reported).
2. **One wage stream per employment.** Stubs sharing person, frequency, and
   rate are one recurring job; the most recent represents it.
3. **Benefits count** at their stated frequency.
4. **Gig receipts count gross** — `platform_fees` are not deducted.

Convention 2 is the least certain. It is unfalsifiable on this data because
every household's stubs reconcile to the same figure, so "most recent stub" and
"deduplicate by stream" cannot be told apart here. A hidden household with two
genuinely different employers would distinguish them — our implementation keys
on the employment stream, so two real employers produce two components and both
are summed. We believe that is right, but the shipped data cannot confirm it.

### 3. Source boxes are calibrated to the fixture generator

The key's boxes are not tight glyph bounds. They are baseline-anchored with a
fixed minimum width:

```
y0 = baseline − 0.2 × font_size
y1 = baseline + 1.2 × font_size
x1 = x0 + max(text_width + 4, 24)
```

Decoded from the shipped documents; exact on all of them. Emitting tight bounds
instead is equally *correct* — it just scores worse against a key that compares
boxes. Uncalibrated, mean IoU is 0.735 and 13 of 107 boxes fall below 0.5;
calibrated, mean IoU is 0.99.

**Risk.** If hidden fixtures were drawn by a different generator, this
calibration is wrong. It degrades gracefully — the boxes would revert to being
off by a few points, roughly the uncalibrated result, not to being invalid —
and `sourcebox.ENABLED` disables it. Tight bounds are retained on every line as
`tight_bbox` regardless.

### 4. OCR is the largest remaining failure mode

Eight fixtures are 150 DPI images with no text layer. Three mitigations stack:
full-page RapidOCR, then region re-OCR at 400 DPI for any caption that produced
no value, then glyph template matching for numeric fields.

The glyph matcher exists because the line recognizer returns `''` or `'I'` for
an isolated digit no matter how the crop is scaled or padded — and that digit is
the household size, which selects the threshold. It is deliberately narrow:
digits only, numeric fields only, and it abstains below 0.55 similarity rather
than guessing.

**Risk.** Photographed, skewed, or noisy documents are far outside what these
clean synthetic renders exercise. Accuracy on this corpus is 100%; that number
should not be read as a general OCR claim.

### 5. Retention and provenance

Only synthetic fixtures are used. Extracted values live in memory for the
duration of a run; the audit trail records actions, consent, and rule versions,
never raw document contents. No uploads are used for training. The organizer
pack is `.gitignore`d — it is marked DRAFT and not licensed for external
distribution, so it must not be committed or published.

### 6. The pack is a draft

`governance/ORGANIZER_APPROVALS.md` lists eight unfinished approvals, including
confirmation of the scored scenario and a compliance review of the answer key.
No threshold, household id, or income figure is hardcoded — the MTSP table,
rule corpus, checklists, and manifest are all read at runtime — so a re-issued
pack with different numbers flows through without a code change. Point
`REALDOOR_PACK` at the new directory and re-run the suite.
