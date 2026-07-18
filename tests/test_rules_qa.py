"""Cited-answer quality against the 36 gold Q&A records.

Two things are checked per question, and the second matters more: that the
answer carries the rule the key attributes it to, and that it contains the key
fact. An answer that is right but uncited is not acceptable here.
"""

from __future__ import annotations

import json
import unittest

import _path  # noqa: F401

from realdoor import config, pipeline, rules_qa
from realdoor.extract.gold import load_gold_documents


def load_qa() -> list[dict]:
    with config.QA_GOLD_PATH.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


class RulesQATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        households = load_gold_documents()
        cls.submissions = {
            s["household_id"]: s for s in pipeline.run_all(households)
        }
        cls.qa = load_qa()

    def _answer(self, record: dict):
        return rules_qa.answer(
            record["question"], self.submissions.get(record["household_id"])
        )

    def test_every_question_is_answered(self) -> None:
        for record in self.qa:
            with self.subTest(qa=record["qa_id"]):
                self.assertFalse(
                    self._answer(record).abstained,
                    f"abstained on a question the key expects: {record['question']}",
                )

    def test_answers_cite_the_expected_rule(self) -> None:
        for record in self.qa:
            with self.subTest(qa=record["qa_id"]):
                answer = self._answer(record)
                self.assertTrue(answer.rule_ids, "answer carried no citation")
                self.assertTrue(
                    set(answer.rule_ids) <= set(record["rule_ids"]),
                    f"cited {answer.rule_ids}, key allows {record['rule_ids']}",
                )

    def test_answers_contain_the_key_fact(self) -> None:
        for record in self.qa:
            with self.subTest(qa=record["qa_id"]):
                answer = self._answer(record)
                head = record["answer"].split(".")[0].strip().lower()
                token = record["answer"].rstrip(".").split()[0].strip("$,").lower()
                self.assertTrue(
                    head in answer.text.lower() or token in answer.text.lower(),
                    f"expected {record['answer']!r}, got {answer.text!r}",
                )

    def test_unknown_questions_abstain(self) -> None:
        for question in (
            "What is the waiting list position for this applicant?",
            "How much rent will they actually pay next year?",
            "Which school district is best for this family?",
        ):
            with self.subTest(question=question):
                answer = rules_qa.answer(question)
                self.assertTrue(answer.abstained)
                self.assertEqual(answer.rule_ids, [])


if __name__ == "__main__":
    unittest.main()
