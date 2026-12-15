"""The self grader: this repository, graded by LLM judges against rubrics/self.md."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from openenv.core.llm_client import LLMClient

from .grade_log import GradeLog, GradeRecord
from .judge import criterion_judges, weighted
from .rubric import RubricBasedDatapoint
from .submission import collect


@dataclass(frozen=True)
class SelfGrader:
    """<repo>/rubrics/: self.example.md is committed; self.md and self.grades.jsonl are gitignored."""

    repo: Path

    @property
    def rubric_path(self) -> Path:
        return self.repo / "rubrics" / "self.md"

    @property
    def template_path(self) -> Path:
        return self.repo / "rubrics" / "self.example.md"

    @property
    def log(self) -> GradeLog:
        return GradeLog(self.repo / "rubrics" / "self.grades.jsonl")

    def datapoint(self) -> RubricBasedDatapoint:
        return RubricBasedDatapoint.load(self.rubric_path, self.template_path)

    def _git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, capture_output=True, text=True
        ).stdout.strip()

    async def grade(self, client: LLMClient, submission: str | None = None) -> GradeRecord:
        """Judge every criterion (in parallel, through OpenEnv's WeightedSum), log the grade, return it.
        The submission is the whole repo as text, or for a recursive judge (ADR0030) its store's overview."""
        datapoint = self.datapoint()
        judges = criterion_judges(datapoint, client)
        reward = await weighted(datapoint, judges)(submission or collect(self.repo), None)
        record = GradeRecord(
            at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            commit=self._git("rev-parse", "--short", "HEAD"),
            dirty=bool(self._git("status", "--porcelain")),
            rubric=datapoint.digest,
            model=getattr(client, "model", type(client).__name__),
            reward=round(reward, 4),
            scores={j.item.name: j.last_score for j in judges},
            weights={i.name: i.weight for i in datapoint.rubric_items},
            notes={j.item.name: j.last_reply for j in judges},
            usage=dict(getattr(client, "usage", {})),
        )
        self.log.append(record)
        return record
