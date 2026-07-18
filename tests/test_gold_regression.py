"""The submission must reproduce the organizer answer key exactly.

Every household in evaluation/application_checklists.json is checked on all
four scored outputs: annualized income to the cent, threshold comparison,
readiness status, and the exact set of review reasons.

This runs against the gold oracle extractor, so a failure here is a bug in the
deterministic half of the pipeline. Extraction is covered separately by
test_extraction.py.
"""

from __future__ import annotations

import json
import unittest

import _path  # noqa: F401

from realdoor import config, pipeline
from realdoor.extract import load_gold_documents


def load_checklists() -> dict[str, dict]:
    with config.CHECKLISTS_PATH.open(encoding="utf-8") as fh:
        return {c["household_id"]: c for c in json.load(fh)}


class GoldRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.households = load_gold_documents()
        cls.checklists = load_checklists()
        cls.submissions = {
            s["household_id"]: s
            for s in pipeline.run_all(
                cls.households,
                required_by_household={
                    hh: c["required_document_types"]
                    for hh, c in cls.checklists.items()
                },
            )
        }

    def test_every_household_is_covered(self) -> None:
        self.assertEqual(
            sorted(self.submissions), sorted(self.checklists), "household set mismatch"
        )

    def test_annualized_income(self) -> None:
        for hh, expected in self.checklists.items():
            with self.subTest(household=hh):
                self.assertAlmostEqual(
                    self.submissions[hh]["annualized_income"],
                    expected["expected_annualized_income"],
                    places=2,
                )

    def test_comparison(self) -> None:
        for hh, expected in self.checklists.items():
            with self.subTest(household=hh):
                self.assertEqual(
                    self.submissions[hh]["comparison"], expected["comparison"]
                )

    def test_readiness_status(self) -> None:
        for hh, expected in self.checklists.items():
            with self.subTest(household=hh):
                self.assertEqual(
                    self.submissions[hh]["readiness_status"],
                    expected["expected_readiness_status"],
                )

    def test_review_reasons(self) -> None:
        for hh, expected in self.checklists.items():
            with self.subTest(household=hh):
                self.assertEqual(
                    sorted(self.submissions[hh]["review_reasons"]),
                    sorted(expected["expected_review_reasons"]),
                )

    def test_document_gaps_are_reported_even_when_not_blocking(self) -> None:
        """The pack's own contradiction, pinned so it can't regress silently.

        HH-003 and HH-006 are missing a required employment_letter yet the
        answer key marks them READY_TO_REVIEW. We match the key on status and
        still surface the gap.
        """
        for hh, expected in self.checklists.items():
            with self.subTest(household=hh):
                self.assertEqual(
                    sorted(self.submissions[hh]["document_gaps"]),
                    sorted(expected["missing_document_types"]),
                )

    def test_threshold_matches_frozen_table(self) -> None:
        for hh, expected in self.checklists.items():
            with self.subTest(household=hh):
                threshold = self.submissions[hh]["threshold"]
                self.assertIsNotNone(threshold)
                self.assertEqual(
                    threshold["amount"], expected["frozen_60_percent_threshold"]
                )


if __name__ == "__main__":
    unittest.main()
