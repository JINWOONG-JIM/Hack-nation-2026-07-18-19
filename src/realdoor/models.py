"""Core data structures shared by extraction, calculation, and reporting.

Coordinates follow the pack's evidence contract: page numbers are 1-indexed and
every bbox is [x1, y1, x2, y2] in PDF points with the origin at the bottom-left
of the page.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

BBoxUnits = "pdf_points_bottom_left_origin"


@dataclass(frozen=True)
class ExtractedField:
    """One normalized value with the evidence that supports it."""

    field: str
    value: Any
    page: int
    bbox: tuple[float, float, float, float]
    bbox_units: str = BBoxUnits
    confidence: float = 1.0
    extractor: str = "text_layer"

    def to_gold_like(self) -> dict[str, Any]:
        """Shape used by the gold records, for direct field-level comparison."""
        return {
            "field": self.field,
            "value": self.value,
            "page": self.page,
            "bbox": list(self.bbox),
            "bbox_units": self.bbox_units,
        }


@dataclass
class ExtractedDocument:
    document_id: str
    household_id: str
    document_type: str
    file_name: str
    page_count: int
    page_size_points: tuple[float, float]
    fields: list[ExtractedField] = field(default_factory=list)
    rasterized: bool = False
    injection_detected: bool = False
    extractor: str = "text_layer"
    # Issuing organisation. Metadata, not a scored field -- see
    # layout.detect_issuer for why it is tracked.
    issuer: str | None = None

    def get(self, name: str) -> Any:
        """Value of the first field with this name, or None."""
        for f in self.fields:
            if f.field == name:
                return f.value
        return None

    def field_ref(self, name: str) -> ExtractedField | None:
        for f in self.fields:
            if f.field == name:
                return f
        return None

    def as_map(self) -> dict[str, Any]:
        return {f.field: f.value for f in self.fields}


@dataclass(frozen=True)
class Citation:
    """Evidence pointer attached to every material output value."""

    document_id: str | None = None
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    rule_id: str | None = None
    note: str = ""

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.document_id is not None:
            out["document_id"] = self.document_id
        if self.page is not None:
            out["page"] = self.page
        if self.bbox is not None:
            out["bbox"] = list(self.bbox)
            out["bbox_units"] = BBoxUnits
        if self.rule_id is not None:
            out["rule_id"] = self.rule_id
        if self.note:
            out["note"] = self.note
        return out


@dataclass(frozen=True)
class IncomeComponent:
    """One recurring income stream contributing to the annualized total."""

    kind: str  # wage | benefit | gig
    document_id: str
    periodic_amount: float
    frequency: str
    annualized: float
    basis: str  # how periodic_amount was derived
    citations: list[Citation] = field(default_factory=list)
