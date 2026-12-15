"""The judge: a model grades one criterion and replies with a score. Built on OpenEnv's rubric
primitives (an LLMJudge per criterion, combined by WeightedSum), so any client that answers a text
prompt with text works, whatever the model. Deterministic checks live elsewhere: the environment's
task graders (grading.py, tasks/*.grade) never call a model.

    client = ClaudeClient()
    judges = criterion_judges(rubric, client)       # list[Judge], in rubric order
    reward = await weighted(rubric, judges)(submission, None)
"""

from __future__ import annotations

from openenv.core.llm_client import LLMClient
from openenv.core.rubrics import LLMJudge, WeightedSum

from .rubric import SCORE, Criterion, Rubric


class ClaudeClient(LLMClient):
    """Claude through the Anthropic SDK (a dev dependency, imported on first use).

    OpenEnv's AnthropicClient sends temperature, which current Claude models reject. Opus 5.5 always
    thinks; effort sets how hard. Server-side fallbacks rerun a declined request on a fallback model in
    the same call, and a refusal from the whole chain raises instead of scoring 0.
    """

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "high"):
        super().__init__("https://api.anthropic.com", None)
        from anthropic import AsyncAnthropic

        self.model, self.effort, self._api = model, effort, AsyncAnthropic()

    async def complete(self, prompt: str, **kwargs) -> str:
        r = await self._api.beta.messages.create(
            model=self.model,
            max_tokens=kwargs.get("max_tokens", 16_000),
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
        )
        if r.stop_reason == "refusal":
            raise RuntimeError(f"judge declined: {r.stop_details}")
        return "".join(b.text for b in r.content if b.type == "text")


class Judge(LLMJudge):
    """OpenEnv's LLMJudge, keeping the judge's reply so its reasoning can be read back."""

    def __init__(self, criterion: Criterion, prompt_template: str, client: LLMClient):
        super().__init__(prompt_template, client, score_pattern=SCORE)
        self.criterion, self.last_reply = criterion, ""

    async def forward(self, action, observation) -> float:
        self.last_reply = await self._client.complete(
            self._render_prompt(action, observation)
        )
        return self._parse_score(self.last_reply)


def criterion_judges(rubric: Rubric, client: LLMClient) -> list[Judge]:
    """One judge per criterion. The submission is the action; LLMJudge fills {action} by str.format,
    so every other brace in the prompt is escaped."""

    def template(c: Criterion) -> str:
        return (
            rubric.prompt(c, "\0")
            .replace("{", "{{")
            .replace("}", "}}")
            .replace("\0", "{action}")
        )

    return [Judge(c, template(c), client) for c in rubric.criteria]


def weighted(rubric: Rubric, judges: list[Judge]) -> WeightedSum:
    return WeightedSum(judges, [c.weight for c in rubric.criteria])
