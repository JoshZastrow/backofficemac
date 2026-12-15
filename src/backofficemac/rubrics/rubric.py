"""A grading rubric kept as plain markdown, shaped like the Thinking Machines tinker-cookbook rubric
recipe (tinker_cookbook/recipes/rubric/data.py):

    ## Task                       the conversation's user turn: what the submission answers
    ## Rules                      prepended to every criterion: how the judge grades
    ## Criterion: name (weight)   one rubric item; weights sum to 1

HTML comments are ignored. Parsing is pure; only Rubric.load touches the filesystem.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

SCORE = r"(?s)<score>\s*([0-9]*\.?[0-9]+)\s*</score>(?!.*<score>)"  # the last score in a reply
FORMAT = (
    "Give your final score as 0, 0.25, 0.5, 0.75 or 1, wrapped in <score> ... </score>."
)


def parse_score(reply: str) -> float:
    """The last <score> in a judge's reply, clipped to [0, 1]; 0 when there is none."""
    m = re.search(SCORE, reply)
    return min(1.0, max(0.0, float(m[1]))) if m else 0.0


@dataclass(frozen=True)
class Criterion:
    name: str
    weight: float
    text: str


@dataclass(frozen=True)
class Rubric:
    task: str
    rules: str
    criteria: tuple[Criterion, ...]
    digest: str  # short hash of the source text: runs graded by different rubrics are not comparable

    @classmethod
    def parse(cls, markdown: str, source: str = "rubric") -> Rubric:
        text = re.sub(r"(?s)<!--.*?-->", "", markdown)
        sections = dict(re.findall(r"(?ms)^## (.+?)\s*$\n(.*?)(?=^## |\Z)", text))
        criteria = tuple(
            Criterion(m[1], float(m[2]), body.strip())
            for head, body in sections.items()
            if (m := re.fullmatch(r"Criterion:\s*(\w+)\s*\(([0-9.]+)\)", head))
        )
        missing = [s for s in ("Task", "Rules") if s not in sections] + (
            [] if criteria else ["Criterion"]
        )
        if missing:
            raise ValueError(f"{source} has no {', '.join(missing)} section.")
        weight = sum(c.weight for c in criteria)
        if abs(weight - 1) > 1e-6:
            raise ValueError(f"{source}: criterion weights sum to {weight:g}, not 1.")
        digest = sha256(markdown.encode()).hexdigest()[:7]
        return cls(
            sections["Task"].strip(), sections["Rules"].strip(), criteria, digest
        )

    @classmethod
    def load(cls, path: Path, template: Path) -> Rubric:
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found. Create it from the template, which follows the Thinking Machines "
                "tinker-cookbook rubric recipe (tinker_cookbook/recipes/rubric/data.py):\n"
                f"    cp {template} {path}\n"
                "then write the Task, the Rules and one '## Criterion: name (weight)' section per item."
            )
        return cls.parse(path.read_text(), source=str(path))

    def prompt(self, criterion: Criterion, submission: str) -> str:
        """What the judge reads for one criterion."""
        return (
            f"{self.rules}\n\n<task>\n{self.task}\n</task>\n\n"
            f"<submission>\n{submission}\n</submission>\n\n"
            f'<criterion name="{criterion.name}">\n{criterion.text}\n</criterion>\n\n{FORMAT}'
        )

    def total(self, scores: Mapping[str, float]) -> float:
        return sum(c.weight * scores[c.name] for c in self.criteria)
