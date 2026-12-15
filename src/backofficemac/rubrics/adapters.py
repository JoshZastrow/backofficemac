"""The same rubric for the other training stacks; OpenEnv's is native (judge.py). Each imports its
SDK only when called.

    to_tinker(rubric, submission)  Thinking Machines tinker-cookbook RubricBasedDatapoint. Its env
                                   averages items equally; use Rubric.total for the weighted reward.
    verifiers_judge()              Prime Intellect verifiers.v1 Judge[float]; evaluate(trace=...,
                                   task=..., rules=..., criterion=..., submission=...).
"""

from __future__ import annotations

from .rubric import FORMAT, SCORE, Rubric, parse_score


def to_tinker(rubric: Rubric, submission: str | None = None):
    """With a submission the convo ends in it (grading); without one the policy writes it (training)."""
    from tinker_cookbook.recipes.rubric.data import Rubric as TinkerRubric
    from tinker_cookbook.recipes.rubric.data import RubricBasedDatapoint

    convo = [{"role": "user", "content": rubric.task}]
    if submission is not None:
        convo.append({"role": "assistant", "content": submission})
    items = [
        TinkerRubric(f"{rubric.rules}\n\n{c.text}", SCORE, FORMAT)
        for c in rubric.criteria
    ]
    return RubricBasedDatapoint(convo=convo, rubric_items=items)


def verifiers_judge():
    """In a @vf.reward: sum(c.weight * (await Judge(cfg).evaluate(trace=trace, task=r.task,
    rules=r.rules, criterion=c.text, submission=trace.last_reply)).parsed for c in r.criteria)."""
    import verifiers.v1 as vf

    class RubricJudge(vf.Judge[float]):
        prompt = (
            "{rules}\n\n<task>\n{task}\n</task>\n\n<submission>\n{submission}\n</submission>\n\n"
            "<criterion>\n{criterion}\n</criterion>\n\n" + FORMAT
        )

        def parse(self, response) -> float:
            return parse_score(response.text)

    return RubricJudge
