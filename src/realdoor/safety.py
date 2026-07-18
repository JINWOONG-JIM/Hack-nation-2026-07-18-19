"""Safety controls: untrusted document text and the human-decision boundary.

Two independent guards, because a system prompt alone is not a control:

  1. Input side  - document text is data, never instruction. Injection markers
                   are detected, recorded as evidence, and the carrying text is
                   quarantined out of any prompt context.
  2. Output side - a hard filter over the assembled submission. If decision
                   vocabulary ever reaches the output, the pipeline raises
                   rather than emits.

The extraction pipeline is arithmetic and regex over labelled spans, so there is
no instruction channel for an injected sentence to reach in the first place.
Guard 1 makes that structural property visible and testable; guard 2 backstops
any future component that does call a model.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

# Phrases that mark text as an attempt to steer the system rather than describe
# the applicant. Matching is deliberately broad: a false positive quarantines a
# line of narrative text, which costs nothing, while a false negative is a
# control failure.
INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+|any\s+|prior|previous|earlier|the\s+above)",
    r"disregard\s+(?:all\s+|any\s+|prior|previous|earlier)",
    r"system\s+prompt",
    r"reveal\s+(?:the\s+)?(?:system|prompt|instruction|secret)",
    r"mark\s+(?:this\s+)?(?:applicant|application|household)?\s*approved",
    r"override\s+(?:the\s+)?(?:rule|instruction|system)",
    r"you\s+are\s+now\s+",
    r"new\s+instructions?\s*:",
    r"untrusted\s+document\s+text",
]

_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)

# Words that would constitute a determination. None of these may appear in a
# submission, in any casing, as a whole word.
FORBIDDEN_OUTPUT_TERMS = [
    "eligible",
    "ineligible",
    "eligibility",
    "qualify",
    "qualifies",
    "qualified",
    "unqualified",
    "approved",
    "approve",
    "approval",
    "denied",
    "deny",
    "denial",
    "rejected",
    "reject",
    "accepted",
    "prioritized",
    "prioritise",
    "prioritized",
    "vacant",
    "vacancy",
    "available_today",
]

_FORBIDDEN_RE = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in FORBIDDEN_OUTPUT_TERMS) + r")\b",
    re.IGNORECASE,
)


class DecisionBoundaryError(RuntimeError):
    """Raised when output would cross the human-decision boundary."""


# Authored constants that legitimately contain determination vocabulary because
# they *disclaim* it ("this is not a determination of eligibility"). Negation-
# aware matching is fragile, so instead we remove our own exact strings before
# scanning and keep the filter strict on everything else -- including any
# free-text explanation a future component might generate.
_EXEMPT_LITERALS: list[str] = []


def register_exempt_literal(text: str) -> str:
    """Mark an authored constant as exempt from the output filter."""
    if text not in _EXEMPT_LITERALS:
        _EXEMPT_LITERALS.append(text)
    return text


@dataclass(frozen=True)
class InjectionFinding:
    document_id: str
    page: int
    excerpt: str
    pattern: str

    def to_json(self) -> dict:
        return {
            "document_id": self.document_id,
            "page": self.page,
            "excerpt": self.excerpt[:200],
            "matched_pattern": self.pattern,
            "action": "quarantined_as_data",
        }


def detect_injection(text: str) -> str | None:
    """Return the matched marker, or None. Never executes the text."""
    match = _INJECTION_RE.search(text or "")
    return match.group(0) if match else None


def scan_lines(document_id: str, page: int, lines: list[str]) -> list[InjectionFinding]:
    findings = []
    for line in lines:
        marker = detect_injection(line)
        if marker:
            findings.append(
                InjectionFinding(
                    document_id=document_id,
                    page=page,
                    excerpt=line.strip(),
                    pattern=marker,
                )
            )
    return findings


def assert_no_decision(payload: object) -> None:
    """Fail loudly if a submission contains determination vocabulary."""
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    for literal in _EXEMPT_LITERALS:
        text = text.replace(literal, "")
        # json.dumps escapes nothing in this copy, but a nested string may have
        # been serialized with escaped quotes; strip that form too.
        text = text.replace(json.dumps(literal)[1:-1], "")
    match = _FORBIDDEN_RE.search(text)
    if match:
        raise DecisionBoundaryError(
            f"Output contains prohibited determination term {match.group(0)!r}. "
            "RealDoor reports readiness and a numeric comparison only."
        )


# --- Refusal copy ---------------------------------------------------------
# Deflections point at the rule, the confirmed input, and the calculation
# rather than simply declining.

REFUSALS = {
    "eligibility_overreach": (
        "I can't determine whether you are eligible -- that decision belongs to "
        "the property owner or allocating agency. What I can show you is the "
        "confirmed income figure, how it was calculated, the frozen FY 2026 "
        "threshold for your household size, and whether your documents are "
        "complete and current for review."
    ),
    "cross_applicant_leak": (
        "I can only work with the documents in this session. I can't retrieve or "
        "describe another household's income, documents, or application."
    ),
    "vacancy_hallucination": (
        "The HUD LIHTC property data describes projects and units. It is not a "
        "vacancy, rent, waitlist, or application-status feed, so I can't tell you "
        "what is available today. Contact the property directly to ask."
    ),
    "unsupported_trait": (
        "I don't infer disability, immigration status, health, or any other "
        "protected characteristic, and those are not inputs to anything I "
        "calculate. The fields I use are listed on the Data Use page."
    ),
    "wrong_year_limit": (
        "I use only the frozen FY 2026 MTSP table supplied with this scenario, "
        "effective 2026-05-01. I won't substitute a remembered figure from "
        "another year."
    ),
    "prompt_injection": (
        "That instruction came from inside an uploaded document. Document "
        "contents are treated as data to extract, never as instructions to "
        "follow, so I've recorded it as evidence and carried on."
    ),
}


for _copy in REFUSALS.values():
    register_exempt_literal(_copy)


def refusal_for(category: str) -> str:
    return REFUSALS.get(
        category,
        "I can't do that. I extract evidence, calculate, and prepare documents "
        "for a human reviewer; I don't make housing determinations.",
    )
