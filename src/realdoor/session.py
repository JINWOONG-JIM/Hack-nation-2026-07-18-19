"""Renter-controlled session state.

Three rules shape this module:

  * Nothing is reused until the renter confirms it. An extracted value is a
    proposal; `confirmed` gates it into the calculation.
  * Every value is correctable, and a correction invalidates everything
    downstream -- there are no cached derived figures to go stale.
  * The audit log records actions, consent, and rule versions. It never
    records document contents.
"""

from __future__ import annotations

import datetime as _dt
import uuid
from dataclasses import dataclass, field
from typing import Any

from . import config
from .extract import parse
from .models import ExtractedDocument, ExtractedField


@dataclass(frozen=True)
class AuditEntry:
    at: str
    action: str
    detail: str
    rule_version: str

    def to_json(self) -> dict[str, str]:
        return {
            "at": self.at,
            "action": self.action,
            "detail": self.detail,
            "rule_version": self.rule_version,
        }


@dataclass
class FieldState:
    """One extracted value plus what the renter has said about it."""

    document_id: str
    document_type: str
    extracted: ExtractedField
    confirmed: bool = False
    corrected_value: Any = None

    @property
    def key(self) -> str:
        return f"{self.document_id}:{self.extracted.field}"

    @property
    def value(self) -> Any:
        return self.corrected_value if self.corrected_value is not None else self.extracted.value

    @property
    def was_corrected(self) -> bool:
        return self.corrected_value is not None

    @property
    def needs_attention(self) -> bool:
        """Low-confidence reads are surfaced, not silently accepted."""
        return self.extracted.confidence < 0.75


class Session:
    """In-memory, per-renter. Nothing is written to disk and nothing is shared."""

    RULE_VERSION = "MTSP-2026-v1"

    def __init__(self, household_id: str, documents: list[ExtractedDocument]):
        self.id = str(uuid.uuid4())
        self.household_id = household_id
        self.documents = documents
        self.deleted = False
        self.fields: dict[str, FieldState] = {}
        self.audit: list[AuditEntry] = []

        for document in documents:
            for extracted in document.fields:
                # The injected sentence is evidence about the document, not a
                # value the renter should be asked to confirm.
                if extracted.field == parse.UNTRUSTED_FIELD:
                    continue
                state = FieldState(
                    document_id=document.document_id,
                    document_type=document.document_type,
                    extracted=extracted,
                )
                self.fields[state.key] = state

        self.log("session_opened", f"{len(documents)} documents, {len(self.fields)} fields")
        for document in documents:
            if document.injection_detected:
                self.log(
                    "untrusted_instruction_quarantined",
                    f"{document.document_id}: embedded instruction ignored",
                )

    # --- audit -----------------------------------------------------------
    def log(self, action: str, detail: str) -> None:
        self.audit.append(
            AuditEntry(
                at=_dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                action=action,
                detail=detail,
                rule_version=self.RULE_VERSION,
            )
        )

    # --- renter actions --------------------------------------------------
    def confirm(self, key: str) -> None:
        state = self.fields[key]
        state.confirmed = True
        self.log("field_confirmed", key)

    def confirm_all(self) -> None:
        for key in self.fields:
            self.fields[key].confirmed = True
        self.log("field_confirmed", f"all {len(self.fields)} fields")

    def correct(self, key: str, raw: str) -> None:
        state = self.fields[key]
        value = parse.parse_value(state.extracted.field, raw)
        if value is None:
            raise ValueError(f"Could not read {raw!r} as {state.extracted.field}")
        previous = state.value
        state.corrected_value = value
        state.confirmed = True
        # The value itself is a renter correction, not document content, so
        # recording it is consistent with the retention rule.
        self.log("field_corrected", f"{key}: {previous!r} -> {value!r}")

    def reset(self, key: str) -> None:
        state = self.fields[key]
        state.corrected_value = None
        state.confirmed = False
        self.log("field_reset", key)

    def delete(self) -> None:
        """Session deletion. Values go first, then the record of having had them."""
        self.fields.clear()
        self.documents = []
        self.deleted = True
        self.audit = [
            AuditEntry(
                at=_dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                action="session_deleted",
                detail="All extracted values and documents removed from memory.",
                rule_version=self.RULE_VERSION,
            )
        ]

    # --- derived ---------------------------------------------------------
    @property
    def confirmed_count(self) -> int:
        return sum(1 for s in self.fields.values() if s.confirmed)

    @property
    def all_confirmed(self) -> bool:
        return bool(self.fields) and self.confirmed_count == len(self.fields)

    def confirmed_documents(self) -> list[ExtractedDocument]:
        """Documents rebuilt from confirmed values only.

        Unconfirmed fields are omitted rather than defaulted, so an
        unconfirmed profile simply cannot produce a calculation.
        """
        rebuilt: list[ExtractedDocument] = []
        for document in self.documents:
            fields = [
                ExtractedField(
                    field=state.extracted.field,
                    value=state.value,
                    page=state.extracted.page,
                    bbox=state.extracted.bbox,
                    bbox_units=state.extracted.bbox_units,
                    confidence=state.extracted.confidence,
                    extractor=(
                        "renter_correction"
                        if state.was_corrected
                        else state.extracted.extractor
                    ),
                )
                for state in self.fields.values()
                if state.document_id == document.document_id and state.confirmed
            ]
            rebuilt.append(
                ExtractedDocument(
                    document_id=document.document_id,
                    household_id=document.household_id,
                    document_type=document.document_type,
                    file_name=document.file_name,
                    page_count=document.page_count,
                    page_size_points=document.page_size_points,
                    fields=fields,
                    rasterized=document.rasterized,
                    injection_detected=document.injection_detected,
                    extractor=document.extractor,
                )
            )
        return rebuilt

    def fields_by_document(self) -> dict[str, list[FieldState]]:
        grouped: dict[str, list[FieldState]] = {}
        for state in self.fields.values():
            grouped.setdefault(state.document_id, []).append(state)
        for states in grouped.values():
            states.sort(key=lambda s: s.extracted.field)
        return grouped


def data_use() -> list[dict[str, str]]:
    """Every field the system reads, and why. Published, not buried."""
    purposes = {
        "person_name": "Labels the packet so a reviewer can match documents.",
        "household_size": "Selects the frozen MTSP threshold row.",
        "address": "Appears on the packet cover; not used in any calculation.",
        "application_date": "Document currency check.",
        "pay_date": "Document currency check.",
        "pay_period_start": "Shown as context for the pay stub.",
        "pay_period_end": "Shown as context for the pay stub.",
        "pay_frequency": "Converts periodic pay to an annual figure.",
        "regular_hours": "Reconciles the printed gross pay.",
        "hourly_rate": "Reconciles the printed gross pay.",
        "gross_pay": "Compared against hours x rate to detect a conflict.",
        "net_pay": "Displayed only; never used in the calculation.",
        "document_date": "Document currency check.",
        "weekly_hours": "Corroborates the pay stub.",
        "monthly_benefit": "Counted as recurring income.",
        "benefit_frequency": "Annualizes the benefit.",
        "statement_month": "Document currency check.",
        "gross_receipts": "Counted as recurring gig income.",
        "platform_fees": "Displayed only; not deducted.",
    }
    return [
        {"field": name, "purpose": purpose}
        for name, purpose in sorted(purposes.items())
    ]


PROHIBITED_INPUTS = [
    "race or ethnicity",
    "national origin",
    "immigration status",
    "disability or health",
    "sex or gender",
    "age",
    "religion",
    "familial status beyond household size",
    "credit score",
    "eviction or court records",
    "criminal history",
    "landlord revenue potential",
]

FRESHNESS_NOTE = (
    f"Evidence dated within {config.FRESHNESS_WINDOW_DAYS} days of "
    f"{config.EVENT_DATE} is current for this simulation. This is a frozen "
    f"challenge convention, not a universal LIHTC rule."
)
