"""Rubrics and LLM-as-a-judge grading, on OpenEnv's rubric primitives (openenv.core.rubrics).

    grader = SelfGrader(repo)                    # rubrics/self.md, self.example.md, self.grades.jsonl
    record = await grader.grade(ClaudeClient())  # one LLMJudge per criterion, WeightedSum, logged
    print(record.report()); print(grader.log.trend())

Not part of the environment: the environment never imports this package.

The rubric follows the Thinking Machines tinker-cookbook rubric recipe
(tinker_cookbook/recipes/rubric/data.py), the reference we model LLM grading on. Converters to that
recipe and to Prime Intellect verifiers were removed untested; see `git show 758e705:src/backofficemac/rubrics/adapters.py`.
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
