"""Employment-stream identity.

Regression cover for a bug found by driving the UI: correcting a misread
hourly rate on one pay stub used to split a single job into two and double the
household's income. Stream identity must depend on who issued the document,
not on the figures printed inside it.
"""

from __future__ import annotations

import unittest

import _path  # noqa: F401

from realdoor.calculate import compute_income
from realdoor.models import ExtractedDocument, ExtractedField

BOX = (40.0, 500.0, 64.0, 514.0)


def stub(
    document_id: str,
    issuer: str,
    rate: float,
    hours: float = 40,
    pay_date: str = "2026-06-20",
) -> ExtractedDocument:
    return ExtractedDocument(
        document_id=document_id,
        household_id="SYN",
        document_type="pay_stub",
        file_name=f"{document_id}.pdf",
        page_count=1,
        page_size_points=(612, 792),
        issuer=issuer,
        fields=[
            ExtractedField("person_name", "Jonas Vale", 1, BOX),
            ExtractedField("pay_frequency", "weekly", 1, BOX),
            ExtractedField("regular_hours", hours, 1, BOX),
            ExtractedField("hourly_rate", rate, 1, BOX),
            ExtractedField("gross_pay", round(hours * rate, 2), 1, BOX),
            ExtractedField("pay_date", pay_date, 1, BOX),
        ],
    )


class IncomeStreamTests(unittest.TestCase):
    def test_repeated_stubs_from_one_employer_count_once(self) -> None:
        result = compute_income([stub("D02", "Copper Finch", 24.0),
                                 stub("D03", "Copper Finch", 24.0)])
        self.assertEqual(len(result.components), 1)
        self.assertAlmostEqual(result.annualized_income, 49920.00, places=2)

    def test_a_raise_is_still_one_job(self) -> None:
        """The bug: a rate change used to read as a second employer."""
        result = compute_income([
            stub("D02", "Copper Finch", 30.0, pay_date="2026-06-27"),
            stub("D03", "Copper Finch", 24.0, pay_date="2026-06-20"),
        ])
        self.assertEqual(
            len(result.components), 1,
            "a different rate at the same employer is a raise, not a second job",
        )
        # The most recent stub represents the stream: the new rate, not the old.
        self.assertAlmostEqual(result.annualized_income, 62400.00, places=2)

    def test_two_employers_are_two_streams(self) -> None:
        result = compute_income([stub("D02", "Copper Finch", 24.0),
                                 stub("D03", "North Loop Books", 20.0)])
        self.assertEqual(len(result.components), 2)
        self.assertAlmostEqual(result.annualized_income, 49920.00 + 41600.00, places=2)

    def test_missing_issuer_falls_back_to_person_and_cadence(self) -> None:
        """The gold oracle carries no issuer; stubs must still collapse."""
        result = compute_income([stub("D02", None, 24.0), stub("D03", None, 24.0)])
        self.assertEqual(len(result.components), 1)
        self.assertAlmostEqual(result.annualized_income, 49920.00, places=2)


if __name__ == "__main__":
    unittest.main()
