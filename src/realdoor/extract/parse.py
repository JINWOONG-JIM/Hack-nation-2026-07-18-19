"""Label vocabulary and value normalization, shared by every extractor.

The fixtures are label/value pairs: an uppercase caption with its value on the
next line in the same column. Both the text-layer and OCR backends produce a
list of positioned lines and hand it here, so normalization is identical
regardless of how the characters were recovered.
"""

from __future__ import annotations

import re

# Caption -> normalized field name. Several captions map to person_name because
# the fixtures vary the role word by document type.
LABELS: dict[str, str] = {
    "APPLICANT": "person_name",
    "EMPLOYEE": "person_name",
    "RECIPIENT": "person_name",
    "WORKER": "person_name",
    "HOUSEHOLD SIZE": "household_size",
    "MAILING ADDRESS": "address",
    "APPLICATION DATE": "application_date",
    "PAY DATE": "pay_date",
    "PAY PERIOD": "pay_period_start",
    "THROUGH": "pay_period_end",
    "PAY FREQUENCY": "pay_frequency",
    "REGULAR HOURS": "regular_hours",
    "HOURLY RATE": "hourly_rate",
    "GROSS PAY": "gross_pay",
    "NET PAY": "net_pay",
    "LETTER DATE": "document_date",
    "DOCUMENT DATE": "document_date",
    "HOURS PER WEEK": "weekly_hours",
    "MONTHLY AMOUNT": "monthly_benefit",
    "FREQUENCY": "benefit_frequency",
    "STATEMENT MONTH": "statement_month",
    "GROSS RECEIPTS": "gross_receipts",
    "PLATFORM FEES": "platform_fees",
}

# The caption that precedes an embedded injection attempt in the fixtures.
UNTRUSTED_LABEL = "UNTRUSTED DOCUMENT TEXT"
UNTRUSTED_FIELD = "untrusted_instruction_text"

# Boilerplate that is never a caption or a value.
NOISE_MARKERS = (
    "NOT A REAL DOCUMENT",
    "TRAINING FIXTURE",
    "REAL DOC",
    "Fixture ",
    "SYNTHETIC",
)

# The diagonal watermark is chopped into fragments by OCR ("OCUME", "NTHETIC"),
# so fragments are rejected by matching against the despaced watermark text
# rather than by listing every possible piece.
_WATERMARK = "SYNTHETICNOTAREALDOCUMENT"
_MIN_FRAGMENT_LEN = 4

# Money is always float, matching the answer key ($2,166.00 -> 2166.0).
MONEY_FIELDS = {"hourly_rate", "gross_pay", "net_pay", "platform_fees"}

# Counts and amounts the key stores as plain integers when whole (850, not 850.0).
NUMERIC_FIELDS = {
    "household_size",
    "regular_hours",
    "weekly_hours",
    "monthly_benefit",
    "gross_receipts",
}

TEXT_FIELDS = {
    "person_name",
    "address",
    "pay_frequency",
    "benefit_frequency",
    "statement_month",
    UNTRUSTED_FIELD,
}

DATE_FIELDS = {
    "application_date",
    "pay_date",
    "pay_period_start",
    "pay_period_end",
    "document_date",
}

_MONEY_RE = re.compile(r"-?[\d,]+(?:\.\d+)?")
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}(?:-\d{2})?")


def is_noise(text: str) -> bool:
    if any(marker in text for marker in NOISE_MARKERS):
        return True
    # A watermark fragment: all letters, and a slice of the watermark string.
    stripped = re.sub(r"[^A-Z]", "", text.upper())
    if len(stripped) >= _MIN_FRAGMENT_LEN and stripped in _WATERMARK:
        return True
    return False


# OCR frequently drops the space inside a caption ("GROSSPAY"), so captions are
# also matched with all whitespace removed.
_DESPACED_LABELS = {
    re.sub(r"\s+", "", caption): field for caption, field in LABELS.items()
}


def normalize_caption(text: str) -> str | None:
    """Return the field name if this line is a known caption."""
    cleaned = re.sub(r"\s+", " ", text).strip().rstrip(":").upper()
    field = LABELS.get(cleaned)
    if field:
        return field
    return _DESPACED_LABELS.get(re.sub(r"\s+", "", cleaned))


def parse_value(field: str, raw: str) -> object | None:
    """Convert a raw value string to the answer key's representation."""
    text = raw.strip()
    if not text:
        return None

    if field in MONEY_FIELDS:
        number = _first_number(text)
        return None if number is None else round(number, 2)

    if field in NUMERIC_FIELDS:
        number = _first_number(text)
        if number is None:
            return None
        # The key stores whole amounts as int (monthly_benefit 850, not 850.0).
        return int(number) if float(number).is_integer() else round(number, 2)

    if field in DATE_FIELDS:
        match = _ISO_DATE_RE.search(text)
        return match.group(0) if match else text

    if field in {"pay_frequency", "benefit_frequency"}:
        return text.lower()

    if field == "address":
        return repair_digit_letter_spacing(text)

    return text


def repair_digit_letter_spacing(text: str) -> str:
    """Restore spaces OCR drops between a number and a word.

    '77Meadow Signal Ave, Quincy, MA02169' -> the original address. Only
    digit/letter boundaries are touched, never letter/letter, so a name like
    "McDonald" is left alone. A no-op on text that already has its spaces,
    which is why it can run on both backends.
    """
    text = re.sub(r"(?<=\d)(?=[A-Za-z])", " ", text)
    text = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", text)
    return text


def _first_number(text: str) -> float | None:
    match = _MONEY_RE.search(text.replace("$", ""))
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None
