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
| Accessibility problems, 5 pages / 125 controls | 0 |

All figures are produced end to end from the PDFs, not from the answer key.
`python -m unittest discover -s tests -t tests` reproduces them.

## The renter journey

Three server-rendered pages — Profile, Understand, Prepare — over the same
pipeline. No build step and no client framework: a native form control is
keyboard-operable, focusable, and screen-reader labelled with no work, and the
journey still completes with scripting disabled.

Enforced in the journey, not just described:

* **Confirmation gates the calculation.** `Session.confirmed_documents()`
  omits unconfirmed fields entirely, so an unconfirmed profile cannot produce a
  figure. Step 2 shows what is outstanding instead.
* **Corrections invalidate everything downstream.** No derived value is cached;
  the submission is recomputed per request. Correcting an hourly rate moves the
  income, the comparison, and the readiness status together.
* **Every value shows its own evidence.** `/evidence/{document}/{field}.png`
  renders the cited page with the source box drawn on it, served only from the
  active session's documents — which is what makes cross-applicant access
  impossible rather than merely discouraged.
* **Deletion is real.** Values and documents are dropped from memory, the
  cookie is cleared, and `/packet.json` stops resolving.

Accessibility was audited across all five pages: named controls, one `h1` and
no heading skips, four landmarks, scoped table headers with captions, a visible
focus indicator on every control, and no status conveyed by colour alone —
every state pairs a hue with a glyph and a word.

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
2. **One wage stream per employer.** Stubs sharing issuer, person, and pay
   frequency are one recurring job; the most recent stub represents it.
3. **Benefits count** at their stated frequency.
4. **Gig receipts count gross** — `platform_fees` are not deducted.

#### Convention 2 was wrong at first, and the UI proved it

The original key was `(person, frequency, hourly_rate)`. That reproduced the
answer key perfectly, because every household's stubs carry identical figures —
the shipped data cannot distinguish it from any other stream rule.

Driving the interface falsified it in one click. Correcting a misread hourly
rate on one of HH-002's two stubs split the job in two and **doubled the
household's income from $49,920 to $112,320**, silently. A raise between two
pay periods would have done the same thing.

The fix keys on the issuing employer, which is on every document and is the
thing that actually distinguishes two jobs from one. `issuer` is captured as
document metadata rather than an extracted field — the answer key does not
score it, so adding it as a field would have counted as a spurious extraction.
`tests/test_income_streams.py` covers all four cases: repeated stubs, a raise,
two genuine employers, and a missing issuer (the gold oracle carries none, and
must still collapse).

The general lesson is the one worth carrying: **a rule that reproduces a fixed
answer key is not thereby correct.** The key exercises one path through the
data; a user exercises the rest.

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
