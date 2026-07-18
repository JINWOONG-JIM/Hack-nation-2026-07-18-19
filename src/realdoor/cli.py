"""Command line entry point.

    python -m realdoor.cli                 extract, score, write submissions
    python -m realdoor.cli --score-only    self-score without writing output
    python -m realdoor.cli --ask "..."     one cited answer from the corpus
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config, evaluate, pipeline, rules_qa, validation
from .extract.reader import extract_all


def build(output: Path | None) -> int:
    households = extract_all()
    documents = [d for docs in households.values() for d in docs]

    required = {}
    if config.CHECKLISTS_PATH.exists():
        with config.CHECKLISTS_PATH.open(encoding="utf-8") as fh:
            required = {
                c["household_id"]: c["required_document_types"] for c in json.load(fh)
            }

    submissions = pipeline.run_all(households, required_by_household=required)

    schema = validation.load_schema()
    for submission in submissions:
        validation.validate_submission(submission, schema)
    for document in documents:
        validation.assert_boxes_valid(document)

    print("EXTRACTION")
    print(evaluate.score_extraction(documents).report())
    print()
    print("SUBMISSIONS")
    for submission in submissions:
        reasons = ", ".join(submission["review_reasons"]) or "-"
        gaps = ", ".join(submission["document_gaps"]) or "-"
        print(
            f"  {submission['household_id']}  "
            f"{submission['annualized_income']:>10,.2f}  "
            f"{submission['comparison']:<16} "
            f"{submission['readiness_status']:<16} "
            f"reasons={reasons:<28} gaps={gaps}"
        )

    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(submissions, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nwrote {len(submissions)} submissions to {output}")
    return 0


def score_only() -> int:
    documents = [d for docs in extract_all().values() for d in docs]
    print(evaluate.score_extraction(documents).report())
    return 0


def ask(question: str) -> int:
    households = extract_all()
    submissions = {s["household_id"]: s for s in pipeline.run_all(households)}
    household_id = rules_qa.detect_household(question)
    answer = rules_qa.answer(question, submissions.get(household_id))
    print(json.dumps(answer.to_json(), indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="realdoor",
        description=(
            "Application-readiness copilot. Extracts evidence, annualizes "
            "income, compares with a frozen threshold, and reports readiness. "
            "Never determines eligibility."
        ),
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("out/submissions.json"),
        help="where to write submissions (default: out/submissions.json)",
    )
    parser.add_argument("--score-only", action="store_true", help="self-score only")
    parser.add_argument("--ask", metavar="QUESTION", help="ask the rule corpus")
    args = parser.parse_args(argv)

    try:
        config.ensure_pack()
    except config.PackNotFound as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.ask:
        return ask(args.ask)
    if args.score_only:
        return score_only()
    return build(args.out)


if __name__ == "__main__":
    sys.exit(main())
