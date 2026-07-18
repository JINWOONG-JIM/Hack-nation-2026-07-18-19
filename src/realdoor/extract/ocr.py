"""Raster fallback for the image-only fixtures.

Eight of the 24 documents carry no text layer at all -- one 150 DPI grayscale
PNG per page and nothing else. Without this backend a third of the corpus
extracts to nothing.

RapidOCR (ONNX) is used rather than Tesseract so the pipeline needs no system
binary and reproduces on a clean checkout with `pip install -r requirements`.

Recovering source boxes
-----------------------
OCR returns a quadrilateral around the ink, not the generator's baseline-anchored
field box. The two are related by stable ratios, measured on the shipped raster
fixtures:

    box top   = baseline + CAP_RATIO    * font_size
    box height= HEIGHT_RATIO * font_size            (lines without descenders)

Top-anchoring is used because the cap height of a line is stable, whereas the
bottom edge moves whenever a glyph has a descender ("biweekly" sits ~2pt lower
than "76" at the same size). Font size is taken as the page median so a single
descender line cannot skew its own estimate.
"""

from __future__ import annotations

import statistics
from functools import lru_cache
from pathlib import Path

import fitz
import numpy as np

from ..models import ExtractedDocument, ExtractedField
from ..safety import scan_lines
from . import glyphmatch, parse, sourcebox
from .layout import Line, detect_issuer, pair_fields

RENDER_DPI = 150
POINTS_PER_INCH = 72

# Empirical, from the shipped raster fixtures. See module docstring.
CAP_RATIO = 0.904
HEIGHT_RATIO = 1.104
X_OFFSET_PT = 1.15

# Typical body size in the fixtures; used only when the page yields too few
# lines to take a median.
FALLBACK_FONT_SIZE = 10.0

MIN_OCR_CONFIDENCE = 0.30

# --- targeted recovery ----------------------------------------------------
# When a caption is detected but no value line was found beneath it, the region
# is re-read on its own at higher resolution. The detector skips isolated short
# values on a mostly-white page; cropping to the ink first removes that problem.
RETRY_DPI = 400
RETRY_BAND_HEIGHT_PT = 17.0
RETRY_BAND_WIDTH_PT = 195.0
RETRY_LEFT_MARGIN_PT = 5.0
RETRY_INK_THRESHOLD = 100
RETRY_CROP_MARGIN_PX = 8
# The full-page threshold would discard a correct but low-scoring short read.
RETRY_TEXT_SCORE = 0.0


class OCRUnavailable(RuntimeError):
    """RapidOCR is not installed."""


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise OCRUnavailable(
            "RapidOCR is not installed. Run: pip install rapidocr-onnxruntime"
        ) from exc
    return RapidOCR()


def is_available() -> bool:
    try:
        _engine()
        return True
    except OCRUnavailable:
        return False


def _render(page: fitz.Page) -> np.ndarray:
    pixmap = page.get_pixmap(dpi=RENDER_DPI)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    if pixmap.n == 1:
        image = np.repeat(image, 3, axis=2)
    elif pixmap.n == 4:
        image = image[:, :, :3]
    return np.ascontiguousarray(image)


def read_lines(
    path: Path | str,
) -> tuple[list[Line], tuple[float, float], int, float]:
    """OCR every page and return lines in bottom-left-origin PDF points.

    Also returns the estimated body font size, which the retry pass needs and
    cannot recompute from the returned lines (those carry calibrated boxes, not
    raw OCR heights).
    """
    engine = _engine()
    scale = POINTS_PER_INCH / RENDER_DPI
    lines: list[Line] = []
    font_size = FALLBACK_FONT_SIZE

    with fitz.open(path) as doc:
        page_count = doc.page_count
        page_size = (doc[0].rect.width, doc[0].rect.height)

        for page_index, page in enumerate(doc, start=1):
            height = page.rect.height
            result, _ = engine(_render(page))
            if not result:
                continue

            raw = []
            for quad, text, score in result:
                text = (text or "").strip()
                confidence = float(score)
                if not text or confidence < MIN_OCR_CONFIDENCE:
                    continue
                xs = [point[0] * scale for point in quad]
                ys = [point[1] * scale for point in quad]
                raw.append(
                    {
                        "text": text,
                        "confidence": confidence,
                        "x0": min(xs),
                        "x1": max(xs),
                        # Flip to bottom-left origin.
                        "y0": height - max(ys),
                        "y1": height - min(ys),
                    }
                )

            font_size = _estimate_font_size(raw)
            for item in raw:
                if parse.is_noise(item["text"]):
                    continue
                baseline = item["y1"] - CAP_RATIO * font_size
                box = sourcebox.apply(
                    x0=item["x0"] + X_OFFSET_PT,
                    x1=item["x1"] + X_OFFSET_PT,
                    baseline_y=baseline,
                    font_size=font_size,
                )
                lines.append(
                    Line(
                        text=item["text"],
                        page=page_index,
                        x0=box[0],
                        y0=box[1],
                        x1=box[2],
                        y1=box[3],
                        confidence=item["confidence"],
                        tight_bbox=(
                            round(item["x0"], 2),
                            round(item["y0"], 2),
                            round(item["x1"], 2),
                            round(item["y1"], 2),
                        ),
                    )
                )

    return lines, page_size, page_count, font_size


def _estimate_font_size(raw: list[dict]) -> float:
    """Median line height converted to a font size.

    The median resists both descender-inflated boxes and the oversized title
    and watermark fragments.
    """
    heights = [
        item["y1"] - item["y0"]
        for item in raw
        if not parse.is_noise(item["text"]) and item["y1"] > item["y0"]
    ]
    if len(heights) < 3:
        return FALLBACK_FONT_SIZE
    return statistics.median(heights) / HEIGHT_RATIO


def _ink_bounds(gray: np.ndarray) -> tuple[int, int, int, int] | None:
    rows, cols = np.where(gray < RETRY_INK_THRESHOLD)
    if len(rows) == 0:
        return None
    return int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())


def recover_value(
    page: fitz.Page,
    caption: Line,
    field_name: str,
    font_size: float,
) -> Line | None:
    """Re-read the region beneath a caption that produced no value.

    Numeric fields fall back to glyph matching, which is reliable on an
    isolated digit where the line recognizer is not. Both paths abstain rather
    than guess when the evidence is weak.
    """
    height = page.rect.height
    band_top = caption.y0 - 0.5
    band_bottom = caption.y0 - RETRY_BAND_HEIGHT_PT
    band_left = caption.x0 - RETRY_LEFT_MARGIN_PT
    band_right = band_left + RETRY_BAND_WIDTH_PT

    clip = fitz.Rect(band_left, height - band_top, band_right, height - band_bottom)
    pixmap = page.get_pixmap(dpi=RETRY_DPI, clip=clip, colorspace=fitz.csGRAY)
    gray = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width
    )

    bounds = _ink_bounds(gray)
    if bounds is None:
        return None
    x0_px, y0_px, x1_px, y1_px = bounds

    margin = RETRY_CROP_MARGIN_PX
    crop = gray[
        max(0, y0_px - margin) : min(gray.shape[0], y1_px + margin + 1),
        max(0, x0_px - margin) : min(gray.shape[1], x1_px + margin + 1),
    ]

    text: str | None = None
    confidence = 0.0

    if field_name in parse.NUMERIC_FIELDS:
        text, confidence = glyphmatch.classify(crop)

    if text is None:
        image = np.ascontiguousarray(np.repeat(crop[:, :, None], 3, axis=2))
        result, _ = _engine()(
            image, use_det=False, use_cls=False, use_rec=True,
            text_score=RETRY_TEXT_SCORE,
        )
        if result:
            text = " ".join(str(item[1]) for item in result).strip()
            confidence = max((float(item[2]) for item in result), default=0.0)

    if not text:
        return None

    # Ink bounds in PDF points. A numeric or capitalised value has no descender,
    # so the bottom of the ink is the baseline.
    scale = POINTS_PER_INCH / RETRY_DPI
    pdf_x0 = band_left + x0_px * scale
    pdf_x1 = band_left + x1_px * scale
    baseline = band_top - y1_px * scale

    box = sourcebox.apply(
        x0=pdf_x0, x1=pdf_x1, baseline_y=baseline, font_size=font_size
    )
    return Line(
        text=text,
        page=1,
        x0=box[0],
        y0=box[1],
        x1=box[2],
        y1=box[3],
        confidence=confidence,
    )


def extract(
    path: Path | str,
    document_id: str,
    household_id: str,
    document_type: str,
) -> ExtractedDocument:
    path = Path(path)
    lines, page_size, page_count, font_size = read_lines(path)
    fields, untrusted = pair_fields(lines, page_size, extractor="ocr")

    # Second pass over captions that produced nothing.
    resolved = {f.field for f in fields}
    unresolved = [
        (line, parse.normalize_caption(line.text))
        for line in lines
        if parse.normalize_caption(line.text)
        and parse.normalize_caption(line.text) not in resolved
    ]
    if unresolved:
        with fitz.open(path) as document:
            page = document[0]
            for caption, field_name in unresolved:
                recovered = recover_value(page, caption, field_name, font_size)
                if recovered is None:
                    continue
                value = parse.parse_value(field_name, recovered.text)
                if value is None:
                    continue
                fields.append(
                    ExtractedField(
                        field=field_name,
                        value=value,
                        page=recovered.page,
                        bbox=recovered.bbox,
                        confidence=recovered.confidence,
                        extractor="ocr_region_retry",
                    )
                )
        fields.sort(key=lambda f: f.field)

    findings = scan_lines(document_id, 1, [ln.text for ln in lines])

    return ExtractedDocument(
        document_id=document_id,
        household_id=household_id,
        document_type=document_type,
        file_name=path.name,
        page_count=page_count,
        page_size_points=page_size,
        fields=fields,
        rasterized=True,
        injection_detected=bool(findings),
        issuer=detect_issuer(lines),
        extractor="ocr",
    )
