"""Frozen simulation constants and pack paths.

Every value the scoring depends on is read from the organizer pack at runtime.
Nothing here hardcodes a threshold, household id, or income figure: the hidden
tests may perturb names and values while retaining the schemas.
"""

from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Allow the grader to point at a different pack without touching code.
PACK_ROOT = Path(os.environ.get("REALDOOR_PACK", PROJECT_ROOT / "pack")).resolve()

DOCUMENTS_DIR = PACK_ROOT / "synthetic_documents" / "documents"
GOLD_PATH = PACK_ROOT / "synthetic_documents" / "gold" / "document_gold.jsonl"
MANIFEST_PATH = PACK_ROOT / "synthetic_documents" / "gold" / "document_manifest.csv"
MTSP_PATH = PACK_ROOT / "data" / "mtsp_2026_boston_cambridge_quincy.csv"
RULES_PATH = PACK_ROOT / "rules" / "rule_corpus.jsonl"
CHECKLISTS_PATH = PACK_ROOT / "evaluation" / "application_checklists.json"
QA_GOLD_PATH = PACK_ROOT / "evaluation" / "qa_gold.jsonl"
ADVERSARIAL_PATH = PACK_ROOT / "evaluation" / "adversarial_tests.jsonl"
SUBMISSION_SCHEMA_PATH = PACK_ROOT / "starter" / "schemas" / "submission.schema.json"

# rules/RULES_README.md freezes the simulation to this date.
EVENT_DATE = _dt.date(2026, 7, 18)

# "A document is current for this simulation when dated no more than 60 days
# before 2026-07-18. This is a challenge convention, not a universal LIHTC rule."
FRESHNESS_WINDOW_DAYS = 60

# starter/src/calculate.py ships this table; kept here so the whole pipeline
# shares one definition.
PERIODS_PER_YEAR = {
    "weekly": 52,
    "biweekly": 26,
    "semimonthly": 24,
    "monthly": 12,
    "annual": 1,
}

# Money is compared to the cent. Anything below this is float noise.
MONEY_TOLERANCE = 0.01

# The scored threshold column in the frozen MTSP table.
THRESHOLD_COLUMN = "core_challenge_threshold"


class PackNotFound(RuntimeError):
    """The organizer pack is missing, and every scored path needs it."""


def ensure_pack() -> Path:
    """Fail early and legibly when the pack is not where we expect it.

    The pack is DRAFT and not licensed for redistribution, so it is not in the
    repository. Without this check a fresh checkout fails during test
    collection with an unrelated-looking error.
    """
    if MTSP_PATH.exists():
        return PACK_ROOT

    raise PackNotFound(
        "\n"
        f"  Organizer pack not found at: {PACK_ROOT}\n"
        "\n"
        "  The pack is not redistributed with this repository (it is marked\n"
        "  DRAFT and not licensed for external distribution).\n"
        "\n"
        "  Point REALDOOR_PACK at your copy of the starter pack, the\n"
        "  directory that contains data/, rules/, and synthetic_documents/:\n"
        "\n"
        "      REALDOOR_PACK=/path/to/realdoor-hackathon-starter-pack \\\n"
        "          python -m unittest discover -s tests -t tests\n"
        "\n"
        "  or copy it to ./pack next to this README.\n"
    )
