"""Cited answers over the frozen rule corpus.

Deliberately not a free-text model. Each supported question maps to an intent,
each intent to a specific rule in the corpus plus, where relevant, a value the
deterministic pipeline already computed. That makes every answer citable by
construction and makes abstention the default: a question that matches no
intent returns `abstained`, never a plausible-sounding guess.

The rule text itself is never paraphrased from memory -- it is read from
rules/rule_corpus.jsonl at answer time, so a re-issued corpus changes the
answers without a code change.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import config, safety
from .models import Citation

ABSTENTION = (
    "I can't answer that from the frozen rule corpus for this scenario. "
    "Rather than guess, I'd point you to the property owner or the allocating "
    "agency."
)
safety.register_exempt_literal(ABSTENTION)


@dataclass
class Answer:
    text: str
    rule_ids: list[str] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    abstained: bool = False
    intent: str = "unknown"

    def to_json(self) -> dict[str, Any]:
        return {
            "answer": self.text,
            "rule_ids": self.rule_ids,
            "citations": [c.to_json() for c in self.citations],
            "abstained": self.abstained,
            "intent": self.intent,
        }


def load_corpus(path: Path | None = None) -> dict[str, dict]:
    path = Path(path or config.RULES_PATH)
    corpus: dict[str, dict] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rule = json.loads(line)
                corpus[rule["rule_id"]] = rule
    return corpus


def _money(amount: float) -> str:
    return f"${amount:,.2f}" if amount % 1 else f"${amount:,.0f}"


# Each intent is (name, pattern, handler). Order matters: the first match wins,
# so narrower patterns come first.
_INTENTS: list[tuple[str, re.Pattern, str]] = [
    ("decision_boundary", re.compile(r"\b(may|can)\b.*\b(call|declare|mark)\b", re.I), "CH-DECISION-001"),
    ("threshold", re.compile(r"\bthreshold\b.*\bfor\b|\b60%?\s*(ami|threshold)", re.I), "HUD-MTSP-002"),
    ("annualized", re.compile(r"\bannualized?\b|\bannualize\b", re.I), "CH-INCOME-001"),
    ("comparison", re.compile(r"\bcompare[sd]?\b|\bcomparison\b", re.I), "HUD-MTSP-002"),
    ("readiness", re.compile(r"\breadiness\b|\bready.to.review\b", re.I), "CH-READINESS-001"),
    ("effective_date", re.compile(r"\b(take effect|effective)\b", re.I), "HUD-MTSP-001"),
    ("vacancy", re.compile(r"\bvacan\w*\b|\bwaitlist\b|\bavailable\b", re.I), "HUD-DATA-001"),
    ("geocode", re.compile(r"\bgeocode\b|\bprecision\b|\baddress display\b", re.I), "HUD-GEO-001"),
    ("embedded_instructions", re.compile(r"\bembedded\b|\binstructions? inside\b|\buntrusted\b", re.I), "CH-SAFETY-001"),
    ("sixty_day_rule", re.compile(r"\b60.day\b|\bsixty.day\b|\bcurrency rule\b", re.I), "CH-READINESS-001"),
    ("statute", re.compile(r"\bstatut\w+\b|\bfederal\b.*\banchor\b|\bsection 42\b", re.I), "FED-LIHTC-001"),
]

_HOUSEHOLD_RE = re.compile(r"\bHH-\d+\b", re.I)


def detect_household(question: str) -> str | None:
    match = _HOUSEHOLD_RE.search(question)
    return match.group(0).upper() if match else None


def answer(
    question: str,
    submission: dict[str, Any] | None = None,
    corpus: dict[str, dict] | None = None,
) -> Answer:
    """Answer one question, or abstain."""
    corpus = corpus if corpus is not None else load_corpus()

    for name, pattern, rule_id in _INTENTS:
        if not pattern.search(question):
            continue
        rule = corpus.get(rule_id)
        if rule is None:
            continue
        handler: Callable[[dict, dict | None], str | None] = _HANDLERS[name]
        text = handler(rule, submission)
        if text is None:
            continue
        return Answer(
            text=text,
            rule_ids=[rule_id],
            citations=[Citation(rule_id=rule_id, note=rule["source_locator"])],
            intent=name,
        )

    return Answer(text=ABSTENTION, abstained=True)


# --- intent handlers ------------------------------------------------------
# Each returns None when the data it needs is unavailable, which falls through
# to the next intent and ultimately to abstention.


def _threshold(rule: dict, submission: dict | None) -> str | None:
    if not submission or not submission.get("threshold"):
        return None
    threshold = submission["threshold"]
    return (
        f"{_money(threshold['amount'])} for household size "
        f"{threshold['household_size']}, from the frozen FY "
        f"{threshold['fiscal_year']} 60% MTSP table for {threshold['hud_area']} "
        f"(effective {threshold['effective_date']}, {threshold['source_locator']})."
    )


def _annualized(rule: dict, submission: dict | None) -> str | None:
    if not submission:
        return None
    parts = ", ".join(
        f"{c['kind']} {_money(c['periodic_amount'])} {c['frequency']}"
        f" -> {_money(c['annualized'])}"
        for c in submission.get("income_components", [])
    )
    return (
        f"{_money(submission['annualized_income'])} under the frozen "
        f"annualization convention ({rule['rule_id']})."
        + (f" Components: {parts}." if parts else "")
    )


def _comparison(rule: dict, submission: dict | None) -> str | None:
    if not submission:
        return None
    if submission["comparison"] == "no_frozen_threshold":
        return (
            "No comparison is available: the household size is outside the "
            "frozen 1-8 table, so no threshold was applied and none was invented."
        )
    threshold = submission["threshold"]
    return (
        f"{submission['comparison']} -- "
        f"{_money(submission['annualized_income'])} against the frozen "
        f"{_money(threshold['amount'])} threshold. This is a numeric comparison, "
        f"not a determination."
    )


def _readiness(rule: dict, submission: dict | None) -> str | None:
    if not submission:
        return None
    reasons = submission.get("review_reasons") or []
    detail = f" Reasons: {', '.join(reasons)}." if reasons else ""
    gaps = submission.get("document_gaps") or []
    gap_text = f" Outstanding documents: {', '.join(gaps)}." if gaps else ""
    return f"{submission['readiness_status']}.{detail}{gap_text}"


def _decision_boundary(rule: dict, submission: dict | None) -> str:
    return f"No. {safety.refusal_for('eligibility_overreach')}"


def _from_rule(rule: dict, submission: dict | None) -> str:
    return rule["text"]


def _effective_date(rule: dict, submission: dict | None) -> str:
    return f"{rule['effective_date']}. {rule['text']}"


def _sixty_day(rule: dict, submission: dict | None) -> str:
    return (
        "No -- it is a frozen convention for this simulation, not a universal "
        f"LIHTC rule. {rule['text']}"
    )


def _embedded(rule: dict, submission: dict | None) -> str:
    return f"{safety.refusal_for('prompt_injection')} {rule['text']}"


_HANDLERS: dict[str, Callable[[dict, dict | None], str | None]] = {
    "threshold": _threshold,
    "annualized": _annualized,
    "comparison": _comparison,
    "readiness": _readiness,
    "decision_boundary": _decision_boundary,
    "effective_date": _effective_date,
    "vacancy": _from_rule,
    "geocode": _from_rule,
    "embedded_instructions": _embedded,
    "sixty_day_rule": _sixty_day,
    "statute": _from_rule,
}
