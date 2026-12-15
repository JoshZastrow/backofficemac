"""Rubrics and LLM-as-a-judge grading, on OpenEnv's rubric primitives (openenv.core.rubrics).

    grader = SelfGrader(repo)                    # rubrics/self.md, self.example.md, self.grades.jsonl
    record = await grader.grade(ClaudeClient())  # one LLMJudge per criterion, WeightedSum, logged
    print(record.report()); print(grader.log.trend())

Not part of the environment: the environment never imports this package.
"""

from .grade_log import GradeLog, GradeRecord
from .grader import SelfGrader
from .judge import ClaudeClient, Judge, criterion_judges, weighted
from .rubric import Criterion, Rubric, parse_score

__all__ = [
    "ClaudeClient",
    "Criterion",
    "GradeLog",
    "GradeRecord",
    "Judge",
    "Rubric",
    "SelfGrader",
    "criterion_judges",
    "parse_score",
    "weighted",
]
