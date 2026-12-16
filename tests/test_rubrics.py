"""The repo's own rubric grader: parsing, the missing-rubric error, the grade log, and a full grading
through OpenEnv's LLMJudge + WeightedSum with a fake model client. No VM, no paid calls."""

import asyncio
import re
import subprocess
from pathlib import Path

import pytest

from backofficemac.rubrics import GradeLog, RubricBasedDatapoint, SelfGrader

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
    d = RubricBasedDatapoint.parse(RUBRIC)
    assert d.convo == ({"role": "user", "content": "Build {a thing}."},)
    assert [(i.name, i.weight, i.rubric_str) for i in d.rubric_items] == [
        ("design", 0.75, "Be strict.\n\nGood design."),
        ("tests", 0.25, "Be strict.\n\nGood tests."),
    ]


@pytest.mark.parametrize(
    "text, error",
    [
        (RUBRIC.replace("0.25", "0.5"), "sum to 1.25"),
        (RUBRIC.replace("## Rules", "## Notes"), "no Rules"),
    ],
)
def test_parse_rejects_a_malformed_rubric(text, error):
    with pytest.raises(ValueError, match=error):
        RubricBasedDatapoint.parse(text)


def test_the_committed_template_is_a_valid_rubric():
    assert RubricBasedDatapoint.parse(TEMPLATE.read_text()).rubric_items


def test_a_missing_rubric_names_the_template_and_its_source(tmp_path):
    with pytest.raises(
        FileNotFoundError, match=r"(?s)tinker-cookbook.*cp .*self\.example\.md"
    ):
        SelfGrader(tmp_path).datapoint()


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


class FakeAPI:
    """Stands in for AsyncAnthropic: records each request's content and answers with usage."""

    def __init__(self):
        self.sent, self.beta = [], self
        self.messages = self

    async def create(self, *, max_tokens, messages, **_):
        from types import SimpleNamespace as N

        self.sent.append((max_tokens, messages[0]["content"]))
        usage = N(input_tokens=5, cache_creation_input_tokens=0 if self.sent[1:] else 100,
                  cache_read_input_tokens=100 if self.sent[1:] else 0, output_tokens=max_tokens and 7)
        return N(usage=usage, stop_reason="end_turn", content=[N(type="text", text="<score>1</score>")])


def test_claude_client_writes_the_shared_prefix_once_then_reads_it():
    from backofficemac.rubrics import ClaudeClient

    client = ClaudeClient.__new__(ClaudeClient)
    client.model, client.effort, client._api = "m", "high", FakeAPI()
    client.usage, client._warm = __import__("collections").Counter(), {}
    sub = "repo quoting </submission> in its own code"
    prompts = [f"<task>t</task><submission>{sub}</submission><criterion>{n}</criterion>" for n in "ab"]

    async def both():
        return await asyncio.gather(*(client.complete(p) for p in prompts))

    assert asyncio.run(both()) == ["<score>1</score>"] * 2
    (warm_tokens, warm), *real = client._api.sent
    assert warm_tokens == 0 and len(real) == 2  # one zero-output request writes the cache first
    assert all(c[0] == warm[0] and c[0]["cache_control"] for _, c in real)  # same cached block
    assert {c[1]["text"] for _, c in real} == {"<criterion>a</criterion>", "<criterion>b</criterion>"}
    assert client.usage["cache_write"] == 100 and client.usage["cache_read"] == 200
    assert client.usage["requests"] == 3 and client.usage["largest"] == 105


def test_the_judge_reads_the_whole_repo_and_marks_cut_files(tmp_path):
    from backofficemac.rubrics.submission import collect

    (tmp_path / "big.txt").write_text("x" * 30)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "big.txt"], cwd=tmp_path, check=True)
    assert collect(tmp_path, per_file=10).endswith("x" * 10 + "\n[cut: this file is longer than 10 characters]")


def test_this_repo_fits_the_judge():
    """ADR0027: the whole repo (about 2.5 characters a token) must fit `bom evaluate self --full`'s 1M-token
    context with room for the rubric and the answer. Past 250,000 tokens the recursive judge became the
    default, as the decision said (ADR0027, Revisited twice); this line now guards only --full."""
    from backofficemac.rubrics.submission import collect

    assert len(collect(Path(__file__).parents[1])) < 900_000 * 2.5
