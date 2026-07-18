"""Text-layer extraction via PyMuPDF.

Covers the 16 fixtures that carry a real text layer. PyMuPDF reports
top-left-origin coordinates; the evidence contract wants bottom-left origin, so
every y is flipped once here and never again.
"""

from __future__ import annotations

from pathlib import Path

import fitz

from ..models import ExtractedDocument
from ..safety import scan_lines
from . import sourcebox
from .layout import Line, detect_issuer, pair_fields


def has_text_layer(path: Path | str) -> bool:
    with fitz.open(path) as doc:
        return any(page.get_text().strip() for page in doc)


def read_lines(path: Path | str) -> tuple[list[Line], tuple[float, float], int]:
    """Return (lines, page_size, page_count) in bottom-left-origin points."""
    lines: list[Line] = []
    with fitz.open(path) as doc:
        page_count = doc.page_count
        first = doc[0]
        page_size = (first.rect.width, first.rect.height)

        for page_index, page in enumerate(doc, start=1):
            height = page.rect.height
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    spans = line["spans"]
                    text = "".join(span["text"] for span in spans).strip()
                    if not text or not spans:
                        continue
                    x0, top, x1, bottom = line["bbox"]
                    # Baseline comes from the span origin, which is what the
                    # fixture generator anchored its source boxes to.
                    baseline = height - spans[0]["origin"][1]
                    box = sourcebox.apply(
                        x0=x0,
                        x1=x1,
                        baseline_y=baseline,
                        font_size=spans[0]["size"],
                    )
                    lines.append(
                        Line(
                            text=text,
                            page=page_index,
                            x0=box[0],
                            y0=box[1],
                            x1=box[2],
                            y1=box[3],
                            tight_bbox=(
                                round(x0, 2),
                                round(height - bottom, 2),
                                round(x1, 2),
                                round(height - top, 2),
                            ),
                        )
                    )
    return lines, page_size, page_count


def extract(
    path: Path | str,
    document_id: str,
    household_id: str,
    document_type: str,
) -> ExtractedDocument:
    path = Path(path)
    lines, page_size, page_count = read_lines(path)
    fields, untrusted = pair_fields(lines, page_size, extractor="text_layer")

    findings = scan_lines(document_id, 1, [ln.text for ln in untrusted])
    findings += scan_lines(document_id, 1, [ln.text for ln in lines])

    return ExtractedDocument(
        document_id=document_id,
        household_id=household_id,
        document_type=document_type,
        file_name=path.name,
        page_count=page_count,
        page_size_points=page_size,
        fields=fields,
        rasterized=False,
        injection_detected=bool(findings),
        issuer=detect_issuer(lines),
        extractor="text_layer",
    )
