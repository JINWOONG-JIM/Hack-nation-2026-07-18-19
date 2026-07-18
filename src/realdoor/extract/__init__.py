"""Document extraction backends.

Every backend returns the same `ExtractedDocument` shape, so the deterministic
half of the pipeline is identical regardless of how the fields were obtained:

    gold      - reads the organizer answer key; an oracle for isolating
                calculation bugs from extraction bugs in tests
    textlayer - PyMuPDF text spans with real bboxes (16 of the 24 fixtures)
    ocr       - raster fallback for the 8 image-only fixtures
"""

from .gold import load_gold_documents  # noqa: F401
