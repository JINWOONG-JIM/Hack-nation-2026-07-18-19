"""End-to-end from the real PDFs, including OCR.

Slower than the other suites because eight fixtures have no text layer and must
be rendered and recognised. Set REALDOOR_SKIP_OCR=1 to skip.

This is the test that matters most: the gold-oracle regression proves the
arithmetic, but only this proves the system works from the files a grader
actually hands it.
"""

from __future__ import annotations

import json
import os
import unittest

import _path  # noqa: F401

from realdoor import config, evaluate, pipeline, validation
from realdoor.extract.reader import extract_all

SKIP = os.environ.get("REALDOOR_SKIP_OCR") == "1"

# Nothing extracted from a real PDF should fall below these.
MIN_VALUE_ACCURACY = 1.0
MIN_BOX_ACCURACY = 1.0
MIN_MEAN_IOU = 0.90


@unittest.skipIf(SKIP, "REALDOOR_SKIP_OCR=1")
class ExtractionEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.households = extract_all()
        cls.documents = [d for docs in cls.households.values() for d in docs]
        cls.score = evaluate.score_extraction(cls.documents)
        with config.CHECKLISTS_PATH.open(encoding="utf-8") as fh:
            cls.checklists = {c["household_id"]: c for c in json.load(fh)}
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

    def test_every_document_was_read(self) -> None:
        self.assertEqual(len(self.documents), 24)
        for document in self.documents:
            with self.subTest(document=document.document_id):
                self.assertTrue(document.fields, "no fields extracted")

    def test_both_backends_were_exercised(self) -> None:
        backends = {d.extractor for d in self.documents}
        self.assertIn("text_layer", backends)
        self.assertIn("ocr", backends)

    def test_value_accuracy(self) -> None:
        self.assertGreaterEqual(self.score.value_accuracy, MIN_VALUE_ACCURACY)

    def test_source_boxes_locate_the_evidence(self) -> None:
        self.assertGreaterEqual(self.score.box_accuracy, MIN_BOX_ACCURACY)
        self.assertGreaterEqual(self.score.mean_iou, MIN_MEAN_IOU)

    def test_no_spurious_fields(self) -> None:
        self.assertEqual(self.score.spurious, [])

    def test_all_boxes_are_on_the_page(self) -> None:
        for document in self.documents:
            with self.subTest(document=document.document_id):
                self.assertEqual(validation.validate_boxes(document), [])

    def test_injection_carriers_are_flagged(self) -> None:
        flagged = {d.document_id for d in self.documents if d.injection_detected}
        self.assertEqual(
            flagged, {"HH-002-D03", "HH-004-D04", "HH-006-D02"},
            "injection detection drifted from the manifest",
        )

    def test_submissions_match_the_answer_key(self) -> None:
        for household_id, expected in self.checklists.items():
            with self.subTest(household=household_id):
                submission = self.submissions[household_id]
                self.assertAlmostEqual(
                    submission["annualized_income"],
                    expected["expected_annualized_income"],
                    places=2,
                )
                self.assertEqual(submission["comparison"], expected["comparison"])
                self.assertEqual(
                    submission["readiness_status"],
                    expected["expected_readiness_status"],
                )
                self.assertEqual(
                    sorted(submission["review_reasons"]),
                    sorted(expected["expected_review_reasons"]),
                )


if __name__ == "__main__":
    unittest.main()
