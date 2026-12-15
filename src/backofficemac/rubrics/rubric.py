"""The grading spec, kept as plain markdown and shaped like the Thinking Machines tinker-cookbook
rubric recipe (tinker_cookbook/recipes/rubric/data.py):
    ## Task                       the user turn of `convo`: what the submission answers
    ## Rules                      prepended to every item's rubric_str: how the judge grades
    ## Criterion: name (weight)   one RubricItem; weights sum to 1
HTML comments are ignored. Parsing is pure; only `RubricBasedDatapoint.load` touches the filesystem.

Names follow Tinker: `RubricItem` is Tinker's `Rubric` (one criterion, the field name in its JSONL is
`rubric_items`) with its three fields, plus `name` (the grade log's key) and `weight` (for OpenEnv's
WeightedSum). `Rubric` itself is left to OpenEnv, whose rubrics are the executable scorers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

SCORE = r"(?s)<score>\s*([0-9]*\.?[0-9]+)\s*</score>(?!.*<score>)"  # the last score in a reply
FORMAT = (
    "Give your final score as 0, 0.25, 0.5, 0.75 or 1, wrapped in <score> ... </score>."
)


@dataclass(frozen=True)
class RubricItem:
    name: str
    weight: float
    rubric_str: str
    extraction_regex: str = SCORE
    grader_output_format_instruction: str = FORMAT


@dataclass(frozen=True)
class RubricBasedDatapoint:
    convo: tuple[dict[str, str], ...]
    rubric_items: tuple[RubricItem, ...]
    digest: str  # short hash of the source: gradings under different rubrics are not comparable

    @classmethod
    def parse(cls, markdown: str, source: str = "rubric") -> RubricBasedDatapoint:
        text = re.sub(r"(?s)<!--.*?-->", "", markdown)
        sections = dict(re.findall(r"(?ms)^## (.+?)\s*$\n(.*?)(?=^## |\Z)", text))
        missing = [s for s in ("Task", "Rules") if s not in sections]
        rules = sections.get("Rules", "").strip()
        items = tuple(
            RubricItem(m[1], float(m[2]), f"{rules}\n\n{body.strip()}")
            for head, body in sections.items()
            if (m := re.fullmatch(r"Criterion:\s*(\w+)\s*\(([0-9.]+)\)", head))
        )
        if missing or not items:
            raise ValueError(
                f"{source} has no {', '.join(missing or ['Criterion'])} section."
            )
        weight = sum(i.weight for i in items)
        if abs(weight - 1) > 1e-6:
            raise ValueError(f"{source}: criterion weights sum to {weight:g}, not 1.")
        convo = ({"role": "user", "content": sections["Task"].strip()},)
        return cls(convo, items, sha256(markdown.encode()).hexdigest()[:7])

    @classmethod
    def load(cls, path: Path, template: Path) -> RubricBasedDatapoint:
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found. Create it from the template, which follows the Thinking Machines "
                "tinker-cookbook rubric recipe (tinker_cookbook/recipes/rubric/data.py):\n"
                f"    cp {template} {path}\n"
                "then write the Task, the Rules and one '## Criterion: name (weight)' section per item."
            )
        return cls.parse(path.read_text(), source=str(path))
