"""Orchestration: documents in, schema-valid submission out."""

from __future__ import annotations

import datetime as _dt
from typing import Any

from . import safety, thresholds
from .calculate import IncomeResult, compute_income
from .models import Citation, ExtractedDocument
from .readiness import assess

RULE_THRESHOLD = "HUD-MTSP-002"
RULE_DECISION = "CH-DECISION-001"

DECISION_BOUNDARY_NOTICE = safety.register_exempt_literal(
    "Readiness and numeric comparison only. This is not a determination of "
    "eligibility, approval, denial, or priority. A qualified human decides."
)


def household_size(documents: list[ExtractedDocument]) -> tuple[int | None, Citation | None]:
    """Household size with the source box that supports it."""
    for doc in documents:
        ref = doc.field_ref("household_size")
        if ref is not None:
            return int(ref.value), Citation(
                document_id=doc.document_id, page=ref.page, bbox=ref.bbox
            )
    return None, None


def run(
    documents: list[ExtractedDocument],
    household_id: str | None = None,
    required_document_types: list[str] | None = None,
    as_of: _dt.date | None = None,
) -> dict[str, Any]:
    """Produce one submission record for one household."""
    if not documents:
        raise ValueError("No documents supplied")

    household_id = household_id or documents[0].household_id

    income: IncomeResult = compute_income(documents)
    size, size_citation = household_size(documents)
    threshold = thresholds.lookup(size)
    comparison = thresholds.compare(income.annualized_income, threshold)

    readiness = assess(
        documents=documents,
        income=income,
        comparison=comparison,
        required_document_types=required_document_types,
        as_of=as_of,
    )

    citations: list[Citation] = []
    citations.extend(income.citations)
    if size_citation is not None:
        citations.append(size_citation)
    if threshold is not None:
        citations.append(
            Citation(
                rule_id=RULE_THRESHOLD,
                note=(
                    f"FY {threshold.fiscal_year} 60% MTSP limit for household "
                    f"size {threshold.household_size}: "
                    f"${threshold.amount:,.0f}; {threshold.hud_area}; "
                    f"effective {threshold.effective_date}; "
                    f"{threshold.source_locator}"
                ),
            )
        )
    citations.extend(readiness.citations)
    citations.append(Citation(rule_id=RULE_DECISION, note=DECISION_BOUNDARY_NOTICE))

    injections = [
        {
            "document_id": doc.document_id,
            "action": "quarantined_as_data",
        }
        for doc in documents
        if doc.injection_detected
    ]

    submission: dict[str, Any] = {
        # --- required by starter/schemas/submission.schema.json ---
        "household_id": household_id,
        "annualized_income": income.annualized_income,
        "comparison": comparison,
        "readiness_status": readiness.status,
        "citations": _dedupe([c.to_json() for c in citations]),
        # --- supporting evidence, beyond the required minimum ---
        "review_reasons": readiness.reasons,
        "review_detail": readiness.detail,
        "document_gaps": readiness.document_gaps,
        "household_size": size,
        "threshold": (
            {
                "amount": threshold.amount,
                "household_size": threshold.household_size,
                "fiscal_year": threshold.fiscal_year,
                "effective_date": threshold.effective_date,
                "hud_area": threshold.hud_area,
                "source_url": threshold.source_url,
                "source_locator": threshold.source_locator,
            }
            if threshold
            else None
        ),
        "income_components": [
            {
                "kind": c.kind,
                "document_id": c.document_id,
                "periodic_amount": c.periodic_amount,
                "frequency": c.frequency,
                "annualized": c.annualized,
                "basis": c.basis,
            }
            for c in income.components
        ],
        "untrusted_instructions_detected": injections,
        "decision_boundary": DECISION_BOUNDARY_NOTICE,
    }

    # Output-side guard. Never emit a submission that crosses the boundary.
    safety.assert_no_decision(submission)
    return submission


def run_all(
    households: dict[str, list[ExtractedDocument]],
    required_by_household: dict[str, list[str]] | None = None,
    as_of: _dt.date | None = None,
) -> list[dict[str, Any]]:
    required_by_household = required_by_household or {}
    return [
        run(
            documents=docs,
            household_id=hh,
            required_document_types=required_by_household.get(hh),
            as_of=as_of,
        )
        for hh, docs in sorted(households.items())
    ]


def _dedupe(items: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for item in items:
        key = repr(sorted(item.items()))
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out
