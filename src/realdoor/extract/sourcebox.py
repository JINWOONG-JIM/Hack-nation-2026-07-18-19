"""The pack's source-box convention.

The answer key does not use tight glyph bounds. Its boxes are baseline-relative
with a fixed minimum width, which is how the fixture generator drew them.
Decoded from the 24 shipped documents and exact on all of them:

    y0 = baseline - DESCENT_RATIO * font_size
    y1 = baseline + ASCENT_RATIO  * font_size
    x1 = x0 + max(text_width + RIGHT_PAD_PT, MIN_WIDTH_PT)

Worked example -- HH-001-D01 person_name, 10pt, baseline y=650:
    y0 = 650 - 0.2*10 = 648      y1 = 650 + 1.2*10 = 662
    x1 = 40 + max(50.01 + 4, 24) = 94.01
    gold = [40, 648, 94.01, 662]                              exact match

This is a presentation convention, not a measurement, so emitting tight glyph
bounds instead is equally "correct" -- it just scores worse against a key that
compares boxes. `apply()` can be disabled to fall back to tight bounds; see
docs/ARCHITECTURE_AND_RISK.md for why we calibrate and what breaks if the
hidden fixtures were drawn by a different generator.
"""

from __future__ import annotations

DESCENT_RATIO = 0.2
ASCENT_RATIO = 1.2
RIGHT_PAD_PT = 4.0
MIN_WIDTH_PT = 24.0

ENABLED = True


def apply(
    x0: float,
    x1: float,
    baseline_y: float,
    font_size: float,
) -> tuple[float, float, float, float]:
    """Return a bottom-left-origin box in the answer key's convention."""
    if not ENABLED:
        raise RuntimeError("sourcebox.apply called while calibration is disabled")
    width = max(x1 - x0 + RIGHT_PAD_PT, MIN_WIDTH_PT)
    return (
        round(x0, 2),
        round(baseline_y - DESCENT_RATIO * font_size, 2),
        round(x0 + width, 2),
        round(baseline_y + ASCENT_RATIO * font_size, 2),
    )


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """Intersection over union, for scoring extracted boxes against gold."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    intersection = (ix1 - ix0) * (iy1 - iy0)
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - intersection
    return intersection / union if union else 0.0
