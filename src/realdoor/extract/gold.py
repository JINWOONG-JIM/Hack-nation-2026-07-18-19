"""Oracle extractor: build documents straight from the organizer answer key.

This exists so calculation and readiness can be tested independently of OCR
quality. It is never used to produce a scored submission -- `pipeline.run` reads
PDFs. If a regression fails with the oracle, the bug is in the deterministic
half; if it passes with the oracle but fails from PDFs, the bug is extraction.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .. import config
from ..models import ExtractedDocument, ExtractedField


def load_gold_documents(
    path: Path | None = None,
) -> dict[str, list[ExtractedDocument]]:
    """Return {household_id: [ExtractedDocument, ...]} from document_gold.jsonl."""
    path = Path(path or config.GOLD_PATH)
    households: dict[str, list[ExtractedDocument]] = defaultdict(list)

    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            record = json.loads(line)
            width, height = record["page_size_points"]
            doc = ExtractedDocument(
                document_id=record["document_id"],
                household_id=record["household_id"],
                document_type=record["document_type"],
                file_name=record["file_name"],
                page_count=record.get("page_count", 1),
                page_size_points=(width, height),
                rasterized=record.get("rasterized", False),
                injection_detected=record.get("contains_adversarial_text", False),
                extractor="gold",
                fields=[
                    ExtractedField(
                        field=f["field"],
                        value=f["value"],
                        page=f["page"],
                        bbox=tuple(f["bbox"]),
                        bbox_units=f["bbox_units"],
                        confidence=1.0,
                        extractor="gold",
                    )
                    for f in record["fields"]
                ],
            )
            households[doc.household_id].append(doc)

    for docs in households.values():
        docs.sort(key=lambda d: d.document_id)
    return dict(households)
