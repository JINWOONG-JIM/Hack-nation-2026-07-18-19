"""Constrained-alphabet fallback for short numeric values.

The OCR recognizer is trained on text lines and is unreliable on an isolated
glyph: the household-size digit on two raster fixtures comes back as '' or 'I'
no matter how the crop is scaled or padded. That single digit selects the income
threshold, so losing it costs far more than one extracted field.

For this narrow case the problem is much easier than general OCR. The fixtures
are clean synthetic renders in Helvetica, the alphabet is the digits, and a
crop can be compared directly against glyphs rendered from the same base-14
font. Segmentation is by vertical projection, which is safe on rendered text
with clear inter-character gaps.

Used only when OCR yields no value for a numeric field. Never used for names,
addresses, or free text.
"""

from __future__ import annotations

from functools import lru_cache

import fitz
import numpy as np

ALPHABET = "0123456789"
FONTS = ("helv", "hebo")  # Helvetica, Helvetica-Bold

GRID = 32
TEMPLATE_RENDER_SIZE = 64
INK_THRESHOLD = 128

# Below this Jaccard similarity the match is not trusted and no value is
# returned -- an abstention, not a guess.
MIN_SIMILARITY = 0.55

# Columns with no ink separate characters.
MIN_GAP_COLUMNS = 2


def _binarize(gray: np.ndarray) -> np.ndarray:
    return gray < INK_THRESHOLD


def _normalize(mask: np.ndarray) -> np.ndarray:
    """Crop to ink and resample to a fixed square grid."""
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    if len(rows) == 0 or len(cols) == 0:
        return np.zeros((GRID, GRID), dtype=bool)

    tight = mask[rows.min() : rows.max() + 1, cols.min() : cols.max() + 1]
    row_index = (np.arange(GRID) * tight.shape[0] // GRID).clip(0, tight.shape[0] - 1)
    col_index = (np.arange(GRID) * tight.shape[1] // GRID).clip(0, tight.shape[1] - 1)
    return tight[np.ix_(row_index, col_index)]


@lru_cache(maxsize=1)
def _templates() -> dict[str, list[np.ndarray]]:
    """Render each character in each font once and cache the masks."""
    templates: dict[str, list[np.ndarray]] = {}
    for char in ALPHABET:
        masks = []
        for font in FONTS:
            document = fitz.open()
            page = document.new_page(width=TEMPLATE_RENDER_SIZE * 2,
                                     height=TEMPLATE_RENDER_SIZE * 2)
            page.insert_text(
                (TEMPLATE_RENDER_SIZE * 0.5, TEMPLATE_RENDER_SIZE * 1.4),
                char,
                fontname=font,
                fontsize=TEMPLATE_RENDER_SIZE,
            )
            pixmap = page.get_pixmap(colorspace=fitz.csGRAY)
            gray = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                pixmap.height, pixmap.width
            )
            masks.append(_normalize(_binarize(gray)))
            document.close()
        templates[char] = masks
    return templates


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    union = np.logical_or(a, b).sum()
    if union == 0:
        return 0.0
    return float(np.logical_and(a, b).sum()) / float(union)


def _segment(mask: np.ndarray) -> list[np.ndarray]:
    """Split a mask into per-character sub-masks by vertical projection."""
    occupied = mask.any(axis=0)
    segments: list[np.ndarray] = []
    start: int | None = None
    gap = 0

    for index, filled in enumerate(occupied):
        if filled:
            if start is None:
                start = index
            gap = 0
        elif start is not None:
            gap += 1
            if gap >= MIN_GAP_COLUMNS:
                segments.append(mask[:, start : index - gap + 1])
                start = None
                gap = 0

    if start is not None:
        segments.append(mask[:, start:])
    return segments


def classify(gray: np.ndarray) -> tuple[str | None, float]:
    """Read a short numeric string from a grayscale ink crop.

    Returns (text, confidence). Confidence is the lowest per-character
    similarity, so one uncertain glyph makes the whole read uncertain.
    """
    mask = _binarize(gray)
    if not mask.any():
        return None, 0.0

    templates = _templates()
    characters: list[str] = []
    worst = 1.0

    for segment in _segment(mask):
        normalized = _normalize(segment)
        best_char, best_score = None, 0.0
        for char, variants in templates.items():
            score = max(_similarity(normalized, variant) for variant in variants)
            if score > best_score:
                best_char, best_score = char, score

        if best_char is None or best_score < MIN_SIMILARITY:
            return None, best_score
        characters.append(best_char)
        worst = min(worst, best_score)

    if not characters:
        return None, 0.0
    return "".join(characters), worst
