"""Self-scoring against the shipped answer key.

Reports the same dimensions the pack says it grades, so a regression is visible
before submission rather than after.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .extract.sourcebox import iou
from .models import ExtractedDocument

# A box is counted as located when it overlaps the gold box this much.
IOU_THRESHOLD = 0.5


@dataclass
class ExtractionScore:
    total: int = 0
    value_hits: int = 0
    box_hits: int = 0
    missing: list[tuple[str, str]] = field(default_factory=list)
    wrong: list[tuple[str, str, object, object]] = field(default_factory=list)
    spurious: list[tuple[str, str]] = field(default_factory=list)
    ious: list[float] = field(default_factory=list)
    by_backend: dict[str, list[bool]] = field(default_factory=dict)

    @property
    def value_accuracy(self) -> float:
        return self.value_hits / self.total if self.total else 0.0

    @property
    def box_accuracy(self) -> float:
        return self.box_hits / self.total if self.total else 0.0

    @property
    def mean_iou(self) -> float:
        return statistics.mean(self.ious) if self.ious else 0.0

    def report(self) -> str:
        lines = [
            f"fields in key      : {self.total}",
            f"value accuracy     : {self.value_hits}/{self.total} "
            f"= {self.value_accuracy:.1%}",
            f"box located (IoU>={IOU_THRESHOLD}) : {self.box_hits}/{self.total} "
            f"= {self.box_accuracy:.1%}",
            f"mean IoU           : {self.mean_iou:.3f}",
            f"spurious fields    : {len(self.spurious)}",
        ]
        for backend, results in sorted(self.by_backend.items()):
            hits = sum(results)
            lines.append(
                f"  {backend:<11}      : {hits}/{len(results)} = {hits/len(results):.1%}"
            )
        if self.wrong:
            lines.append("wrong values:")
            lines += [
                f"    {doc} {name}: expected {exp!r}, got {got!r}"
                for doc, name, exp, got in self.wrong
            ]
        if self.missing:
            lines.append("missing values:")
            lines += [f"    {doc} {name}" for doc, name in self.missing]
        return "\n".join(lines)


def load_gold_records(path: Path | None = None) -> dict[str, dict]:
    path = Path(path or config.GOLD_PATH)
    records = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                record = json.loads(line)
                records[record["document_id"]] = record
    return records


def score_extraction(
    documents: list[ExtractedDocument],
    gold: dict[str, dict] | None = None,
) -> ExtractionScore:
    gold = gold if gold is not None else load_gold_records()
    score = ExtractionScore()

    for document in documents:
        record = gold.get(document.document_id)
        if record is None:
            continue
        backend = document.extractor
        results = score.by_backend.setdefault(backend, [])

        extracted = {f.field: f for f in document.fields}
        expected_names = set()

        for gold_field in record["fields"]:
            name = gold_field["field"]
            expected_names.add(name)
            score.total += 1
            got = extracted.get(name)

            if got is None:
                score.missing.append((document.document_id, name))
                results.append(False)
                continue

            correct = got.value == gold_field["value"]
            if correct:
                score.value_hits += 1
            else:
                score.wrong.append(
                    (document.document_id, name, gold_field["value"], got.value)
                )
            results.append(correct)

            overlap = iou(got.bbox, tuple(gold_field["bbox"]))
            score.ious.append(overlap)
            if overlap >= IOU_THRESHOLD:
                score.box_hits += 1

        for name in extracted:
            if name not in expected_names:
                score.spurious.append((document.document_id, name))

    return score
