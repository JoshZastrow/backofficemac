"""The judge: a model grades one criterion and replies with a score. Built on OpenEnv's rubric
primitives (an LLMJudge per criterion, combined by WeightedSum), so any client that answers a text
prompt with text works, whatever the model. Deterministic checks live elsewhere: the environment's
task graders (grading.py, tasks/*.grade) never call a model.

    client = ClaudeClient()
    judges = criterion_judges(datapoint, client)    # list[Judge], one per RubricItem
    reward = await weighted(datapoint, judges)(submission, None)
"""

from __future__ import annotations

import asyncio
from collections import Counter

from openenv.core.llm_client import LLMClient
from openenv.core.rubrics import LLMJudge, WeightedSum

from .rubric import RubricBasedDatapoint, RubricItem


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
        self.usage: Counter[str] = Counter()  # tokens over every request this client made
        self._warm: dict[int, asyncio.Future] = {}

    async def complete(self, prompt: str, **kwargs) -> str:
        """Everything up to the last </submission> is the same for every criterion, so it is cached (ADR0027).
        A cache is readable only once a request has started, so the first caller for a prefix sends a
        zero-output request that writes it, and every caller waits for that before sending its own."""
        head, mark, tail = prompt.rpartition("</submission>")  # the repo itself may contain the tag
        if not mark:
            return await self._send(prompt, kwargs.get("max_tokens", 16_000))
        shared = {"type": "text", "text": head + mark, "cache_control": {"type": "ephemeral"}}
        key = hash(head)
        if key not in self._warm:
            self._warm[key] = asyncio.ensure_future(self._send([shared, {"type": "text", "text": "."}], 0))
        await self._warm[key]
        return await self._send([shared, {"type": "text", "text": tail}], kwargs.get("max_tokens", 16_000))

    async def _send(self, content, max_tokens: int) -> str:
        r = await self._api.beta.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
        u = r.usage
        sizes = dict(
            input=u.input_tokens,
            cache_write=u.cache_creation_input_tokens or 0,
            cache_read=u.cache_read_input_tokens or 0,
        )
        self.usage.update(sizes, output=u.output_tokens, requests=1)
        self.usage["largest"] = max(self.usage["largest"], sum(sizes.values()))
        if r.stop_reason == "refusal":
            raise RuntimeError(f"judge declined: {r.stop_details}")
        return "".join(b.text for b in r.content if b.type == "text")


class Judge(LLMJudge):
    """OpenEnv's LLMJudge, keeping the judge's reply so its reasoning can be read back."""

    def __init__(self, item: RubricItem, prompt_template: str, client: LLMClient):
        super().__init__(prompt_template, client, score_pattern=item.extraction_regex)
        self.item, self.last_reply = item, ""

    async def forward(self, action, observation) -> float:
        self.last_reply = await self._client.complete(
            self._render_prompt(action, observation)
        )
        return self._parse_score(self.last_reply)


def prompt(datapoint: RubricBasedDatapoint, item: RubricItem, submission: str) -> str:
    """What the judge reads for one item: the task, the submission, the item, the score format."""
    task = "\n\n".join(m["content"] for m in datapoint.convo)
    return (
        f"<task>\n{task}\n</task>\n\n<submission>\n{submission}\n</submission>\n\n"
        f'<criterion name="{item.name}">\n{item.rubric_str}\n</criterion>\n\n'
        f"{item.grader_output_format_instruction}"
    )


def criterion_judges(datapoint: RubricBasedDatapoint, client: LLMClient) -> list[Judge]:
    """One judge per RubricItem. The submission is the action; LLMJudge fills {action} by str.format,
    so every other brace in the prompt is escaped."""

    def template(item: RubricItem) -> str:
        return (
            prompt(datapoint, item, "\0")
            .replace("{", "{{")
            .replace("}", "}}")
            .replace("\0", "{action}")
        )

    return [Judge(i, template(i), client) for i in datapoint.rubric_items]


def weighted(datapoint: RubricBasedDatapoint, judges: list[Judge]) -> WeightedSum:
    return WeightedSum(judges, [i.weight for i in datapoint.rubric_items])
