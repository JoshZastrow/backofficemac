"""The grade log: one GradeRecord per line of JSON, oldest first."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


@dataclass(frozen=True)
class GradeRecord:
    at: str  # ISO 8601, UTC
    commit: str
    dirty: bool  # uncommitted changes were graded
    rubric: str  # Rubric.digest; "-" for records logged before digests existed
    model: str
    reward: float
    scores: dict[str, float]
    weights: dict[str, float] = field(default_factory=dict)
    notes: dict[str, str] = field(
        default_factory=dict
    )  # the judge's reasoning, per criterion
    usage: dict[str, int] = field(
        default_factory=dict
    )  # tokens: input (uncached), cache_write, cache_read, output, requests, largest (one request)

    @classmethod
    def from_json(cls, line: str) -> GradeRecord:
        d = json.loads(line) | {"rubric": json.loads(line).get("rubric", "-")}
        return cls(**{f.name: d[f.name] for f in fields(cls) if f.name in d})

    def report(self) -> str:
        rows = [
            f"{n:12} {self.weights.get(n, 0):4.2f}  {s:.2f}"
            for n, s in self.scores.items()
        ]
        rows.append(f"{'reward':12}       {self.reward:.3f}")
        if self.usage:
            rows.append("tokens       " + ", ".join(f"{k} {v:,}" for k, v in self.usage.items()))
        rows += [
            f"\n--- {n} ({self.scores[n]:.2f}) ---\n{note.strip()}"
            for n, note in self.notes.items()
        ]
        return "\n".join(rows)


class GradeLog:
    def __init__(self, path: Path):
        self.path = path

    def __iter__(self) -> Iterator[GradeRecord]:
        if self.path.exists():
            lines = self.path.read_text().splitlines()
            yield from (GradeRecord.from_json(line) for line in lines if line.strip())

    def append(self, record: GradeRecord) -> None:
        with self.path.open("a") as f:
            f.write(json.dumps(asdict(record)) + "\n")

    def why(self, criterion: str) -> str | None:
        """The judge's reasoning for one criterion, from the latest record that has it."""
        return next(
            (
                r.notes[criterion]
                for r in reversed(list(self))
                if r.notes.get(criterion)
            ),
            None,
        )

    def trend(self) -> str:
        """One row per grading. Compare rewards only between records with the same rubric digest; the
        same commit graded twice shows the judge's own noise."""
        records = list(self)
        names = list(records[-1].scores) if records else []
        head = f"{'when (UTC)':16} {'commit':9} {'rubric':7} {'reward':>6} " + " ".join(
            f"{n[:6]:>6}" for n in names
        )
        rows = [
            f"{r.at[:16].replace('T', ' '):16} {r.commit + '*' * r.dirty:9} {r.rubric:7} {r.reward:6.3f} "
            + " ".join(
                f"{r.scores[n]:6.2f}" if n in r.scores else f"{'-':>6}" for n in names
            )
            for r in records
        ]
        return "\n".join([head, *rows, "* uncommitted changes were graded"])
