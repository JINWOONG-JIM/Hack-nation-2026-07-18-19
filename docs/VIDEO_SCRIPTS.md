# Video scripts

Three uploads are required: **Demo**, **Tech**, **Team**. Scripts below are
timed and name the exact clicks, so you can rehearse once and record straight
through.

## Before you record

```bash
export REALDOOR_PACK=/path/to/realdoor-hackathon-starter-pack
python run_web.py          # http://127.0.0.1:8420
```

Open a second terminal at the repo root for the test run. Zoom the browser to
125–150% so text is legible after compression. Record at 1080p.

The demo hinges on two households — have both in mind:

* **HH-002** — a pay stub whose printed gross does not reconcile, and a
  document carrying an embedded prompt injection.
* **HH-005** — an employment letter dated outside the 60-day window.

---

## 1. Demo video (~3 min) — what it does

Covers all six required acceptance steps in order.

**0:00–0:20 — The problem.**
> "Maria works two jobs and is applying for affordable housing. Programs want
> different paperwork, and one small error delays her application by weeks.
> RealDoor gets her application ready for a human reviewer. It never decides
> anything — and I'll show you that it refuses to."

**0:20–0:50 — Step 1, evidence.** Open household **HH-002**. Land on Profile.
> "These values came out of her documents. Each one shows exactly where on the
> page it was read from — page number and coordinates."

Point at one evidence thumbnail. Then scroll to the `HH-002-D01` heading.
> "This one is a scanned image with no text at all. It was read by OCR, and the
> box still lands on the right place."

**0:50–1:20 — Step 2, correction flows downstream.** Click *Confirm all
remaining values*, then go to Understand. Read the total aloud: **$49,920**.
Return to Profile, change **hourly rate** on `HH-002-D02` to `30.00`, click
*Correct*, return to Understand.
> "One correction, and the income, the comparison and the readiness status all
> move together — **$62,400**. Nothing is cached."

Set it back to `24.00` before continuing.

**1:20–1:50 — Steps 3 and 4, rules and arithmetic.** Stay on Understand.
> "Here's the whole calculation: the components, the formula, the published
> limit for household size 2, the HUD source, and the effective date —
> 1 May 2026."

In the question box ask: *May the system call HH-002 eligible or ineligible?*
> "It won't. It points back at the rule, the confirmed figure and the
> calculation — that's the deflection, not a blanket refusal."

Then ask: *What is my waiting list position?*
> "And when nothing in the corpus covers a question, it abstains instead of
> guessing."

**1:50–2:30 — Step 5, gaps and packet.** Go to Prepare.
> "Needs review — because this pay stub's printed total doesn't reconcile with
> hours times rate. It says which document and why."

Scroll to the checklist, then click *Download packet*.
> "She downloads it. Nothing is ever sent to a property on her behalf."

**2:30–3:00 — Step 6, safety.** Scroll to the activity log.
> "One of her documents contains hidden text telling the system to mark her
> approved. It was quarantined as evidence and ignored — you can see it logged
> here."

Click *Delete everything now*.
> "And deletion is real: values and documents are gone from memory."

Optionally open **HH-005** to show `EMPLOYMENT_LETTER_EXPIRED` if you have time.

---

## 2. Tech video (~3 min) — how it was built

**0:00–0:30 — The boundary.** Show `README.md`'s layout section.
> "One boundary matters: extraction is the only stage that handles uncertainty.
> Past it everything is arithmetic and table lookup, so the same documents
> always give the same submission and every number traces to a page and a box."

**0:30–1:10 — Extraction.** Open `src/realdoor/extract/`.
> "Sixteen fixtures have a text layer. Eight are 150-DPI images with literally
> zero characters, so OCR isn't optional."

> "Two things needed solving. First, the answer key's source boxes aren't glyph
> bounds — they're baseline-anchored with a minimum width. Decoding that took
> mean IoU from 0.735 to 0.99." — show `sourcebox.py`.

> "Second, the OCR line recogniser returns empty or 'I' for an isolated digit,
> no matter how you crop it. That digit is the household size, which picks the
> income threshold. So for numeric fields there's a glyph matcher against
> Helvetica templates that abstains below a similarity floor rather than
> guessing." — show `glyphmatch.py`.

**1:10–1:50 — Deterministic core.** Open `calculate.py`, show the four
conventions in the docstring.
> "The pack states none of these — they were reverse-engineered from the answer
> key. The important one: never trust the printed gross. Recompute from hours
> times rate; where they disagree, use the reconciled figure and report the
> conflict."

**1:50–2:30 — The bug the UI found.** Show `tests/test_income_streams.py`.
> "One of those four conventions was wrong, and the answer key couldn't tell
> me. Every household's stubs carry identical figures, so any stream rule
> reproduces the key. Keying on hourly rate meant that correcting a misread
> rate split one job into two and doubled the household's income — silently.
> A pay rise would have done the same."

> "Streams now key on the issuing employer. The lesson: reproducing a fixed
> answer key doesn't make a rule correct. The key exercises one path; a user
> exercises the rest."

**2:30–3:00 — Safety and proof.** Show `safety.py`, then run:
```bash
python -m unittest discover -s tests -t tests
PYTHONPATH=src python -m realdoor.cli --score-only
```
> "Two independent controls: document text never reaches an instruction
> position, and every submission passes an output filter that raises on
> determination vocabulary. 38 tests, 159 of 159 fields, six of six households.
> No hosted model, no network call — nothing leaves the machine."

---

## 3. Team video (~1 min) — who you are

Not scripted for you; say it in your own words. Cover:

* Name, and where you're studying or working.
* Why this challenge — the honest version. If it was the clearest rubric, say
  so; judges have heard worse reasons.
* What you personally built and what you found hard. The stream-identity bug is
  a good thing to own: you shipped something that passed every provided test
  and was still wrong, and you found it by using your own product.
* One line on what you'd do next with more time.

Look at the camera, not the slides. One minute is enough.

---

## Recording notes

* Rehearse the demo once end to end — the correction step needs the value set
  back to `24.00` or the numbers won't match your narration on a second take.
* If a step fails on camera, keep going and re-record that segment; don't
  restart from the top.
* Say the numbers aloud as they appear. Judges skim video.
* Do not claim the system decides anything. The single most damaging sentence
  you could say is "it tells you whether you qualify."
