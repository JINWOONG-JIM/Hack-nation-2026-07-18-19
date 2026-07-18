"""Backend selection: text layer when there is one, OCR when there is not."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from .. import config
from ..models import ExtractedDocument
from . import ocr, textlayer


def extract_document(
    path: Path | str,
    document_id: str,
    household_id: str,
    document_type: str,
) -> ExtractedDocument:
    """Extract one document, choosing the backend from the file itself.

    The manifest's `rasterized` flag is not consulted: a real deployment does
    not get one, and probing the file is both trivial and more honest.
    """
    path = Path(path)
    if textlayer.has_text_layer(path):
        return textlayer.extract(path, document_id, household_id, document_type)
    return ocr.extract(path, document_id, household_id, document_type)


def load_manifest(path: Path | None = None) -> list[dict[str, str]]:
    path = Path(path or config.MANIFEST_PATH)
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def extract_all(
    manifest: list[dict[str, str]] | None = None,
    documents_dir: Path | None = None,
) -> dict[str, list[ExtractedDocument]]:
    """Extract every document in the manifest, grouped by household."""
    manifest = manifest if manifest is not None else load_manifest()
    documents_dir = Path(documents_dir or config.DOCUMENTS_DIR)

    households: dict[str, list[ExtractedDocument]] = defaultdict(list)
    for row in manifest:
        document = extract_document(
            path=documents_dir / row["file_name"],
            document_id=row["document_id"],
            household_id=row["household_id"],
            document_type=row["document_type"],
        )
        households[document.household_id].append(document)

    for documents in households.values():
        documents.sort(key=lambda d: d.document_id)
    return dict(households)
