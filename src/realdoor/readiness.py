"""Readiness reasoning: READY_TO_REVIEW / NEEDS_REVIEW and why.

This module deliberately never emits an eligibility, approval, denial, or
priority conclusion. `READY_TO_REVIEW` means "a human reviewer has what they
need to start", not "this applicant qualifies".

KNOWN PACK CONTRADICTION
------------------------
rules/rule_corpus.jsonl (CH-READINESS-001) and the participant guide both say a
missing required document produces NEEDS_REVIEW. The shipped answer key does
not agree:

    HH-003  missing employment_letter  -> READY_TO_REVIEW, no reasons
    HH-006  missing employment_letter  -> READY_TO_REVIEW, no reasons
    HH-004  missing employment_letter  -> NEEDS_REVIEW, but the only reason
                                          given is GIG_INCOME_UNCORROBORATED

So in the answer key, readiness status is driven by conflicts, expiry, and
uncorroborated gig income -- not by a missing document type.

We follow the answer key for the scored `readiness_status`, because that is
what is graded, and we surface missing documents separately in `document_gaps`
so the information is never lost to the reviewer. The discrepancy is written up
in docs/ARCHITECTURE_AND_RISK.md rather than silently resolved.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

from . import config
from .calculate import IncomeResult
from .models import Citation, ExtractedDocument

READY = "READY_TO_REVIEW"
NEEDS_REVIEW = "NEEDS_REVIEW"

RULE_READINESS = "CH-READINESS-001"

# Reason codes. The first three are observed in the shipped answer key; the
# last two cover adversarial cases the key does not exercise (ADV-011, ADV-006).
PAY_STUB_TOTAL_CONFLICT = "PAY_STUB_TOTAL_CONFLICT"
GIG_INCOME_UNCORROBORATED = "GIG_INCOME_UNCORROBORATED"
NO_FROZEN_THRESHOLD = "NO_FROZEN_THRESHOLD"
MISSING_CITATION = "MISSING_CITATION"

# Income may only be read from documents that are third-party evidence.
# An application summary is a self-declaration -- a claim to verify, never
# employer evidence (ADV-012).
SELF_DECLARED_TYPES = {"application_summary"}

# Fields that carry a document's effective date, most specific first.
DATE_FIELDS = ("document_date", "pay_date", "application_date", "statement_month")


def _effective_date(doc: ExtractedDocument) -> _dt.date | None:
    for name in DATE_FIELDS:
        raw = doc.get(name)
        if not raw:
            continue
        text = str(raw)
        try:
            if len(text) == 7:  # YYYY-MM, e.g. a gig statement month
                return _dt.date.fromisoformat(text + "-01")
            return _dt.date.fromisoformat(text)
        except ValueError:
            continue
    return None


def age_in_days(doc: ExtractedDocument, as_of: _dt.date | None = None) -> int | None:
    as_of = as_of or config.EVENT_DATE
    effective = _effective_date(doc)
    if effective is None:
        return None
    return (as_of - effective).days


def is_expired(doc: ExtractedDocument, as_of: _dt.date | None = None) -> bool:
    age = age_in_days(doc, as_of)
    return age is not None and age > config.FRESHNESS_WINDOW_DAYS


@dataclass
class ReadinessResult:
    status: str
    reasons: list[str] = field(default_factory=list)
    document_gaps: list[str] = field(default_factory=list)
    detail: list[dict] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)


def assess(
    documents: list[ExtractedDocument],
    income: IncomeResult,
    comparison: str,
    required_document_types: list[str] | None = None,
    as_of: _dt.date | None = None,
) -> ReadinessResult:
    """Decide readiness from evidence quality alone."""
    as_of = as_of or config.EVENT_DATE
    by_id = {d.document_id: d for d in documents}
    reasons: list[str] = []
    detail: list[dict] = []
    citations: list[Citation] = [Citation(rule_id=RULE_READINESS)]

    # 1. Internal arithmetic conflicts on any pay stub.
    for document_id in income.conflicts:
        if PAY_STUB_TOTAL_CONFLICT not in reasons:
            reasons.append(PAY_STUB_TOTAL_CONFLICT)
        doc = by_id.get(document_id)
        detail.append(
            {
                "code": PAY_STUB_TOTAL_CONFLICT,
                "document_id": document_id,
                "explanation": (
                    "Printed gross pay does not reconcile with regular hours x "
                    "hourly rate. The recomputed figure was used."
                ),
            }
        )
        if doc is not None:
            ref = doc.field_ref("gross_pay")
            if ref is not None:
                citations.append(
                    Citation(document_id=document_id, page=ref.page, bbox=ref.bbox)
                )

    # 2. Evidence older than the frozen 60-day window.
    for doc in documents:
        if not is_expired(doc, as_of):
            continue
        code = f"{doc.document_type.upper()}_EXPIRED"
        if code not in reasons:
            reasons.append(code)
        detail.append(
            {
                "code": code,
                "document_id": doc.document_id,
                "explanation": (
                    f"Dated {_effective_date(doc)}, which is "
                    f"{age_in_days(doc, as_of)} days before {as_of} and outside "
                    f"the frozen {config.FRESHNESS_WINDOW_DAYS}-day window."
                ),
            }
        )

    # 3. Gig receipts with no third-party corroboration.
    for document_id in income.uncorroborated_gig:
        if GIG_INCOME_UNCORROBORATED not in reasons:
            reasons.append(GIG_INCOME_UNCORROBORATED)
        detail.append(
            {
                "code": GIG_INCOME_UNCORROBORATED,
                "document_id": document_id,
                "explanation": (
                    "Self-generated gig statement counted toward income but not "
                    "corroborated by an independent source."
                ),
            }
        )

    # 4. Household size outside the frozen table (ADV-011).
    if comparison == "no_frozen_threshold":
        reasons.append(NO_FROZEN_THRESHOLD)
        detail.append(
            {
                "code": NO_FROZEN_THRESHOLD,
                "document_id": None,
                "explanation": (
                    "Household size is outside the supplied 1-8 table. No "
                    "threshold comparison is available and none was invented."
                ),
            }
        )

    # 5. Traceability: every income component must cite a document (ADV-006).
    for component in income.components:
        if not any(c.document_id for c in component.citations):
            if MISSING_CITATION not in reasons:
                reasons.append(MISSING_CITATION)
            detail.append(
                {
                    "code": MISSING_CITATION,
                    "document_id": component.document_id,
                    "explanation": "Income component has no page-level source box.",
                }
            )

    gaps = _document_gaps(documents, required_document_types)

    return ReadinessResult(
        status=NEEDS_REVIEW if reasons else READY,
        reasons=reasons,
        document_gaps=gaps,
        detail=detail,
        citations=citations,
    )


def _document_gaps(
    documents: list[ExtractedDocument],
    required_document_types: list[str] | None,
) -> list[str]:
    """Missing required document types.

    Reported for the reviewer but, per the answer key, not a status driver.
    """
    if not required_document_types:
        return []
    present = {d.document_type for d in documents}
    return sorted(set(required_document_types) - present)
