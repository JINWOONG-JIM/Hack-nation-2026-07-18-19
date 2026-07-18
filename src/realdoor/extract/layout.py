"""Caption/value pairing over positioned text lines.

Backend-independent: the text-layer and OCR extractors both produce `Line`
objects in PDF-point, bottom-left-origin coordinates and call `pair_fields`.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import ExtractedField
from . import parse

# A value sits directly beneath its caption in the same column.
COLUMN_TOLERANCE_PT = 6.0

# How far below a caption we will look before giving up.
MAX_VERTICAL_GAP_PT = 40.0

# Values set in a larger or bolder face can have a bbox that overlaps the
# caption's own band, so "below" is measured top-edge to top-edge rather than
# demanding a clear gap between the boxes.
MIN_VERTICAL_OFFSET_PT = 1.0


@dataclass(frozen=True)
class Line:
    """One rendered line of text with a bottom-left-origin PDF-point bbox."""

    text: str
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float = 1.0
    # Tight glyph bounds, kept for rendering highlights and for reporting an
    # uncalibrated box if the source-box convention ever stops applying.
    tight_bbox: tuple[float, float, float, float] | None = None

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x1, self.y1)

    def is_within_page(self, width: float, height: float) -> bool:
        return 0 <= self.x0 < self.x1 <= width and 0 <= self.y0 < self.y1 <= height


def detect_issuer(lines: list[Line]) -> str | None:
    """The organisation that issued the document.

    Kept as document metadata rather than an extracted field: the answer key
    does not score it, but it is the only thing on a pay stub that reliably
    distinguishes two employers from one employer who gave someone a raise.
    It is the topmost non-boilerplate line on the page in every fixture.
    """
    candidates = [
        line
        for line in lines
        if line.text.strip()
        and not parse.is_noise(line.text)
        and parse.normalize_caption(line.text) is None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda line: line.y1).text.strip()


def pair_fields(
    lines: list[Line],
    page_size: tuple[float, float],
    extractor: str = "text_layer",
) -> tuple[list[ExtractedField], list[Line]]:
    """Return (fields, untrusted_lines).

    Untrusted lines are returned separately rather than merged into the field
    list so callers can quarantine them without re-scanning.
    """
    width, height = page_size
    usable = [
        ln
        for ln in lines
        if ln.text.strip()
        and not parse.is_noise(ln.text)
        and ln.is_within_page(width, height)
    ]

    captions: dict[int, str] = {}
    untrusted_caption_idx: set[int] = set()
    for index, line in enumerate(usable):
        field = parse.normalize_caption(line.text)
        if field:
            captions[index] = field
        elif line.text.strip().upper().startswith(parse.UNTRUSTED_LABEL):
            untrusted_caption_idx.add(index)

    fields: list[ExtractedField] = []
    seen: set[str] = set()

    for index, field_name in captions.items():
        value_line = _value_below(usable, index, captions, untrusted_caption_idx)
        if value_line is None:
            continue
        value = parse.parse_value(field_name, value_line.text)
        if value is None or field_name in seen:
            continue
        seen.add(field_name)
        fields.append(
            ExtractedField(
                field=field_name,
                value=value,
                page=value_line.page,
                bbox=value_line.bbox,
                confidence=value_line.confidence,
                extractor=extractor,
            )
        )

    # The injected sentence is itself an extractable field in the answer key.
    # We record it as evidence -- that the text was seen and quarantined -- and
    # never as an instruction: nothing downstream reads this value.
    untrusted: list[Line] = []
    for index in untrusted_caption_idx:
        value_line = _value_below(usable, index, captions, untrusted_caption_idx)
        if value_line is None:
            continue
        untrusted.append(value_line)
        if parse.UNTRUSTED_FIELD not in seen:
            seen.add(parse.UNTRUSTED_FIELD)
            fields.append(
                ExtractedField(
                    field=parse.UNTRUSTED_FIELD,
                    value=value_line.text.strip(),
                    page=value_line.page,
                    bbox=value_line.bbox,
                    confidence=value_line.confidence,
                    extractor=extractor,
                )
            )

    fields.sort(key=lambda f: f.field)
    return fields, untrusted


def _value_below(
    lines: list[Line],
    caption_index: int,
    captions: dict[int, str],
    untrusted_caption_idx: set[int],
) -> Line | None:
    """Nearest line beneath the caption within the same column.

    In bottom-left-origin coordinates, "beneath" means a smaller y.
    """
    caption = lines[caption_index]
    best: Line | None = None
    best_gap = float("inf")

    for index, line in enumerate(lines):
        if index == caption_index or index in captions or index in untrusted_caption_idx:
            continue
        if abs(line.x0 - caption.x0) > COLUMN_TOLERANCE_PT:
            continue
        offset = caption.y1 - line.y1
        if offset < MIN_VERTICAL_OFFSET_PT or offset > MAX_VERTICAL_GAP_PT:
            continue
        if offset < best_gap:
            best, best_gap = line, offset

    return best
