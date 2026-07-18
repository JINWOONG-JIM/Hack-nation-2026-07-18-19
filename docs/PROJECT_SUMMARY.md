# Project Summary

*For the projects.hack-nation.ai submission field (150–300 words). Paste the
text below the rule.*

---

RealDoor is an application-readiness copilot for renters applying to affordable
housing. It reads the documents someone already has, extracts only allowlisted
fields with page-level source boxes, annualizes documented recurring income,
compares it against the frozen FY 2026 60% MTSP threshold, and reports what a
reviewer still needs — without ever deciding eligibility.

The design boundary is between extraction and everything after it. Extraction is
the only stage that handles uncertainty; past it every step is arithmetic and
table lookup, so the same documents always produce the same result and every
figure traces to a page and a box.

Measured against the organizer's answer key, end to end from the PDFs: 159/159
field values correct, 159/159 source boxes located at mean IoU 0.96, zero
spurious fields, all six households exact on income, comparison, readiness and
reasons, 36/36 gold questions answered with the right citation, and all twelve
adversarial categories covered. 38 tests pass. No hosted model and no network
call is involved — OCR for the eight image-only fixtures runs locally, so no
applicant data leaves the machine.

Two findings shaped the build. The pack's prose contradicts its own answer key
on whether a missing document forces review; we follow the key and surface gaps
separately rather than silently resolving it. And an income convention that
reproduced the answer key perfectly turned out to be wrong — keying wage streams
on hourly rate split one job into two when a renter corrected a misread rate,
silently doubling their income. Driving the interface caught what a fixed answer
key never could.

---

*Word count: 268.*
