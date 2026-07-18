"""Frozen MTSP threshold lookup.

The table is loaded from the pack rather than embedded, so a re-issued pack with
different figures flows through without a code change.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import config


@dataclass(frozen=True)
class Threshold:
    household_size: int
    amount: float
    fiscal_year: int
    effective_date: str
    hud_area: str
    source_url: str
    source_page: str

    @property
    def source_locator(self) -> str:
        return f"PDF page {self.source_page}"


@lru_cache(maxsize=4)
def load_table(path: Path | None = None) -> dict[int, Threshold]:
    path = Path(path or config.MTSP_PATH)
    table: dict[int, Threshold] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            size = int(row["household_size"])
            table[size] = Threshold(
                household_size=size,
                amount=float(row[config.THRESHOLD_COLUMN]),
                fiscal_year=int(row["fiscal_year"]),
                effective_date=row["effective_date"],
                hud_area=row["hud_area"],
                source_url=row["source_url"],
                source_page=row["source_pdf_page"],
            )
    if not table:
        raise ValueError(f"No MTSP rows loaded from {path}")
    return table


def lookup(household_size: int | None, path: Path | None = None) -> Threshold | None:
    """Return the frozen threshold, or None when the size is off-table.

    A household size outside the supplied 1-8 range is not an error and not a
    reason to guess: it yields `no_frozen_threshold` downstream (ADV-011).
    """
    if household_size is None:
        return None
    return load_table(path).get(int(household_size))


def compare(annual_income: float, threshold: Threshold | None) -> str:
    """Numeric comparison only. This is never an eligibility determination."""
    if threshold is None:
        return "no_frozen_threshold"
    if annual_income < 0:
        raise ValueError("Annualized income must be non-negative")
    # Boundary is inclusive: equal to the threshold is below_or_equal.
    return "below_or_equal" if annual_income <= threshold.amount else "above"
