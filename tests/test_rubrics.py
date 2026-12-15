"""The repo's own rubric grader: parsing, the missing-rubric error, the grade log, and a full grading
through OpenEnv's LLMJudge + WeightedSum with a fake model client. No VM, no paid calls."""

import asyncio
import re
import subprocess
from pathlib import Path

import pytest

from backofficemac.rubrics import GradeLog, Rubric, SelfGrader, parse_score

TEMPLATE = Path(__file__).parents[1] / "rubrics" / "self.example.md"

RUBRIC = """# R
<!-- ignored: ## Criterion: hidden (1.0) -->
## Task
Build {a thing}.
## Rules
Be strict.
## Criterion: design (0.75)
Good design.
## Criterion: tests (0.25)
Good tests.
"""


class FakeClient:
    model = "fake"

    def __init__(self, scores: dict[str, float]):
        self.scores, self.prompts = scores, []

    async def complete(self, prompt: str, **_) -> str:
        self.prompts.append(prompt)
        name = re.search(r'<criterion name="(\w+)">', prompt)[1]
        return f"Earned {name}. <score>0.1</score> on reflection <score>{self.scores[name]}</score>"


def test_parse_reads_sections_weights_and_skips_comments():
    r = Rubric.parse(RUBRIC)
    assert (r.task, r.rules) == ("Build {a thing}.", "Be strict.")
    assert [(c.name, c.weight, c.text) for c in r.criteria] == [
        ("design", 0.75, "Good design."),
        ("tests", 0.25, "Good tests."),
    ]
    assert r.total({"design": 1.0, "tests": 0.0}) == 0.75


@pytest.mark.parametrize(
    "text, error",
    [
        (RUBRIC.replace("0.25", "0.5"), "sum to 1.25"),
        (RUBRIC.replace("## Rules", "## Notes"), "no Rules"),
    ],
)
def test_parse_rejects_a_malformed_rubric(text, error):
    with pytest.raises(ValueError, match=error):
        Rubric.parse(text)


def test_the_committed_template_is_a_valid_rubric():
    assert Rubric.parse(TEMPLATE.read_text()).criteria


def test_a_missing_rubric_names_the_template_and_its_source(tmp_path):
    with pytest.raises(
        FileNotFoundError, match=r"(?s)tinker-cookbook.*cp .*self\.example\.md"
    ):
        SelfGrader(tmp_path).rubric()


def test_parse_score_takes_the_last_score_and_clips():
    assert parse_score("<score>0.2</score> ... <score>0.75</score>") == 0.75
    assert parse_score("<score>7</score>") == 1.0
    assert parse_score("no score") == 0.0


def test_grade_judges_each_criterion_and_logs_the_record(tmp_path):
    (tmp_path / "rubrics").mkdir()
    (tmp_path / "rubrics" / "self.md").write_text(RUBRIC)
    (tmp_path / "README.md").write_text("# Work {with braces}\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "README.md"], cwd=tmp_path, check=True)

    client = FakeClient({"design": 1.0, "tests": 0.5})
    grader = SelfGrader(tmp_path)
    record = asyncio.run(grader.grade(client))

    assert record.scores == {"design": 1.0, "tests": 0.5}
    assert record.reward == 0.875 and record.model == "fake" and record.dirty
    assert "Earned tests" in record.notes["tests"]
    assert all(
        "# Work {with braces}" in p and "Build {a thing}." in p for p in client.prompts
    )
    assert not any(
        "self.md" in p.split("<submission>")[1] for p in client.prompts
    )  # rubric is not graded
    assert list(grader.log) == [record]
    assert grader.log.why("tests") == record.notes["tests"]
    assert "0.875" in grader.log.trend()


def test_records_logged_before_digests_still_load(tmp_path):
    log = tmp_path / "grades.jsonl"
    log.write_text(
        '{"at": "2026-01-01T00:00:00+00:00", "commit": "abc", "dirty": false, "model": "m", '
        '"reward": 0.5, "scores": {"a": 0.5}, "notes": {}}\n'
    )
    (record,) = GradeLog(log)
    assert record.rubric == "-" and record.reward == 0.5
