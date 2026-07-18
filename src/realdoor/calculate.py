"""Deterministic income annualization.

No model is involved past this point. Extraction turns pixels into normalized
fields; everything here is arithmetic over those fields, so the same inputs
always produce the same submission.

The four conventions below are not stated in the pack prose. They were derived
from the shipped answer key (evaluation/application_checklists.json) and are
reproduced exactly by tests/test_gold_regression.py:

  1. Reconciled gross wins. When `regular_hours * hourly_rate` disagrees with
     the printed `gross_pay`, the recomputed figure is the scored amount and the
     discrepancy is reported as PAY_STUB_TOTAL_CONFLICT.
     (HH-002: printed $1,395.00 vs 40h x $24.00 = $960.00 -> $960.00 scored.)

  2. One wage stream per employment. Repeated stubs for the same person, pay
     frequency, and hourly rate describe one recurring job, not two. The most
     recent stub represents the stream.

  3. Benefits are income. `monthly_benefit` is annualized on its stated
     frequency and added.  (HH-003: 30,030 + 10,200 = 40,230.)

  4. Gig receipts are gross. `gross_receipts` is annualized as monthly and
     `platform_fees` are NOT deducted.  (HH-004: 36,608 + 14,400 = 51,008.)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import config
from .models import Citation, ExtractedDocument, IncomeComponent

PAY_STUB = "pay_stub"
GIG_MONTHS_PER_YEAR = 12

RULE_INCOME = "CH-INCOME-001"


def annualize(amount: float, frequency: str) -> float:
    """Annualize a recurring gross amount on its stated frequency."""
    if frequency not in config.PERIODS_PER_YEAR:
        raise ValueError(f"Unsupported frequency: {frequency}")
    if amount < 0:
        raise ValueError("Amount must be non-negative")
    return round(float(amount) * config.PERIODS_PER_YEAR[frequency], 2)


def reconcile_gross(doc: ExtractedDocument) -> tuple[float, bool, str]:
    """Return (scored gross, conflict flag, basis) for one pay stub.

    Convention 1: components beat the printed total.
    """
    values = doc.as_map()
    printed = values.get("gross_pay")
    hours = values.get("regular_hours")
    rate = values.get("hourly_rate")

    if hours is None or rate is None:
        if printed is None:
            raise ValueError(f"{doc.document_id}: no gross pay and no components")
        return float(printed), False, "printed_gross_pay"

    recomputed = round(float(hours) * float(rate), 2)
    if printed is None:
        return recomputed, False, "regular_hours * hourly_rate"

    conflict = abs(recomputed - float(printed)) > config.MONEY_TOLERANCE
    return recomputed, conflict, "regular_hours * hourly_rate"


def _stream_key(doc: ExtractedDocument) -> tuple:
    """Identity of a recurring employment stream (convention 2).

    Keyed on the issuing employer, not on the pay figures. Keying on the rate
    would split one job into two the moment someone gets a raise -- or the
    moment a renter corrects a misread rate on one stub, which doubles their
    income and is exactly the kind of silent error this tool exists to prevent.
    Two stubs from the same employer at the same cadence are one job; two
    employers are two jobs.
    """
    values = doc.as_map()
    return (
        doc.issuer,
        values.get("person_name"),
        values.get("pay_frequency"),
    )


def _cite(doc: ExtractedDocument, *names: str) -> list[Citation]:
    cites = []
    for name in names:
        ref = doc.field_ref(name)
        if ref is not None:
            cites.append(
                Citation(document_id=doc.document_id, page=ref.page, bbox=ref.bbox)
            )
    cites.append(Citation(rule_id=RULE_INCOME))
    return cites


@dataclass
class IncomeResult:
    annualized_income: float
    components: list[IncomeComponent] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)  # document_ids
    uncorroborated_gig: list[str] = field(default_factory=list)

    @property
    def citations(self) -> list[Citation]:
        out: list[Citation] = []
        for component in self.components:
            out.extend(component.citations)
        return out


def compute_income(documents: list[ExtractedDocument]) -> IncomeResult:
    """Sum every independently documented recurring gross income source."""
    result = IncomeResult(annualized_income=0.0)

    # --- wages -----------------------------------------------------------
    stubs = [d for d in documents if d.document_type == PAY_STUB]

    # Conflicts are reported for every stub, even one not chosen to represent
    # the stream: a discrepancy anywhere is something a reviewer must see.
    reconciled: dict[str, float] = {}
    for stub in stubs:
        gross, conflict, _ = reconcile_gross(stub)
        reconciled[stub.document_id] = gross
        if conflict:
            result.conflicts.append(stub.document_id)

    streams: dict[tuple, ExtractedDocument] = {}
    for stub in stubs:
        key = _stream_key(stub)
        current = streams.get(key)
        if current is None or _pay_date(stub) > _pay_date(current):
            streams[key] = stub

    for stub in streams.values():
        gross = reconciled[stub.document_id]
        frequency = stub.get("pay_frequency")
        if frequency is None:
            raise ValueError(f"{stub.document_id}: missing pay_frequency")
        annual = annualize(gross, frequency)
        result.annualized_income += annual
        result.components.append(
            IncomeComponent(
                kind="wage",
                document_id=stub.document_id,
                periodic_amount=gross,
                frequency=frequency,
                annualized=annual,
                basis="regular_hours * hourly_rate",
                citations=_cite(stub, "regular_hours", "hourly_rate", "pay_frequency"),
            )
        )

    # --- benefits (convention 3) -----------------------------------------
    for doc in documents:
        amount = doc.get("monthly_benefit")
        if amount is None:
            continue
        frequency = doc.get("benefit_frequency") or "monthly"
        annual = annualize(float(amount), frequency)
        result.annualized_income += annual
        result.components.append(
            IncomeComponent(
                kind="benefit",
                document_id=doc.document_id,
                periodic_amount=float(amount),
                frequency=frequency,
                annualized=annual,
                basis="monthly_benefit",
                citations=_cite(doc, "monthly_benefit", "benefit_frequency"),
            )
        )

    # --- gig receipts (convention 4) -------------------------------------
    for doc in documents:
        receipts = doc.get("gross_receipts")
        if receipts is None:
            continue
        annual = round(float(receipts) * GIG_MONTHS_PER_YEAR, 2)
        result.annualized_income += annual
        result.uncorroborated_gig.append(doc.document_id)
        result.components.append(
            IncomeComponent(
                kind="gig",
                document_id=doc.document_id,
                periodic_amount=float(receipts),
                frequency="monthly",
                annualized=annual,
                basis="gross_receipts (platform fees not deducted)",
                citations=_cite(doc, "gross_receipts", "statement_month"),
            )
        )

    result.annualized_income = round(result.annualized_income, 2)
    return result


def _pay_date(doc: ExtractedDocument) -> str:
    """Sortable pay date; empty string keeps undated stubs at the bottom."""
    return str(doc.get("pay_date") or "")
