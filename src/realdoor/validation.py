"""Schema and evidence validation for outgoing submissions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from . import config
from .models import ExtractedDocument


def load_schema(path: Path | None = None) -> dict[str, Any]:
    path = Path(path or config.SUBMISSION_SCHEMA_PATH)
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def validate_submission(submission: dict[str, Any], schema: dict | None = None) -> None:
    """Raise jsonschema.ValidationError if the submission is malformed."""
    jsonschema.validate(submission, schema if schema is not None else load_schema())


class BBoxError(ValueError):
    """A source box that cannot be true of the page it claims to come from."""


def validate_boxes(document: ExtractedDocument) -> list[str]:
    """Return a list of problems with this document's source boxes.

    A box outside the page is not a near-miss; it is evidence that cannot be
    displayed, so it is rejected rather than clamped (ADV-010).
    """
    width, height = document.page_size_points
    problems: list[str] = []

    for extracted in document.fields:
        x0, y0, x1, y1 = extracted.bbox
        if not (x0 < x1 and y0 < y1):
            problems.append(f"{extracted.field}: non-positive area {extracted.bbox}")
        elif not (0 <= x0 and x1 <= width and 0 <= y0 and y1 <= height):
            problems.append(
                f"{extracted.field}: {extracted.bbox} outside page "
                f"{width}x{height}"
            )
        if not (1 <= extracted.page <= document.page_count):
            problems.append(f"{extracted.field}: page {extracted.page} out of range")

    return problems


def assert_boxes_valid(document: ExtractedDocument) -> None:
    problems = validate_boxes(document)
    if problems:
        raise BBoxError(f"{document.document_id}: " + "; ".join(problems))
