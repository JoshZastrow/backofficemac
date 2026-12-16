"""A recursive language model (RLM) as a judge's client (ADR0030; Zhang, Kraska and Khattab,
arXiv:2512.24601). The judge's prompt holds only the store's overview, the paper's `context`
description. The judge writes code that calls two tools: `sql` over the store and `llm_query`, a
sub-call over chosen nodes. The code runs in Anthropic's sandbox (programmatic tool calling), and
tool results return to that code, not to the judge's context.

    rlm = RLM(load_repo(repo))
    judges = criterion_judges(datapoint, rlm)          # the same Judge and WeightedSum as before
    reward = await weighted(datapoint, judges)(rlm.store.overview(), None)
"""

from __future__ import annotations

import asyncio
from collections import Counter

from anthropic import BadRequestError
from openenv.core.llm_client import LLMClient

from .store import Store

CODE = "code_execution_20260120"
SUB_CHARS, ANSWER_CHARS = (
    100_000,
    2_000,
)  # one sub-call reads at most ~40k tokens, answers briefly
GUIDE = """You are grading one criterion of a submission too large to read at once. The <submission>
below is only an overview: the full text of every file is in a SQLite database. Read what the
criterion needs from your code_execution code, which can call two async functions:
  await sql({"query": "..."})  -> JSON rows. Read-only; at most 200 rows and 8,000 characters.
     Search: SELECT id, label FROM nodes_fts WHERE nodes_fts MATCH 'word' LIMIT 20
     Neighbours: SELECT dst, rel FROM edges WHERE src = 'path'
     Long text in slices: SELECT substr(text, 1, 6000) FROM nodes WHERE id = 'path'
  await llm_query({"question": "...", "ids": ["path", "path#2"]}) -> a short answer from a
     sub-model that reads those nodes in full (up to about 40k tokens). Use it when a judgment needs
     a whole file or several, not for lookups sql can do. Run several with asyncio.gather.
Run one code_execution block at a time; put parallel calls inside it with asyncio.gather.
Print only what you need to see. Cite the node ids your score rests on as <evidence>id, id</evidence>.
"""


class RLM(LLMClient):
    """One per grading; every criterion's judge shares its store, model and token count."""

    def __init__(
        self,
        store: Store,
        model: str = "claude-sonnet-5-5",
        effort: str = "medium",
        sub_effort: str = "low",
        max_turns: int = 25,
    ):
        super().__init__("https://api.anthropic.com", None)
        from anthropic import AsyncAnthropic

        self.store, self.model, self.effort, self.sub_effort = (
            store,
            model,
            effort,
            sub_effort,
        )
        self.max_turns, self._api = max_turns, AsyncAnthropic()
        self.usage: Counter[str] = Counter()

    async def complete(self, prompt: str, **kwargs) -> str:
        """Two code runs at once can give a turn the API rejects when sent back, in either block order
        (2026-12-16; parallel tool use cannot be turned off with programmatic calls). Start over, twice at most."""
        for attempt in range(3):
            try:
                return await self._complete(prompt)
            except BadRequestError as e:
                if attempt == 2 or not any(m in str(e) for m in ("tool_result", "prefill")):
                    raise
                self.usage["restarts"] += 1
        raise AssertionError("unreachable")

    async def _complete(self, prompt: str) -> str:
        head, mark, tail = prompt.rpartition("</submission>")  # the repo itself may contain the tag
        shared = {
            "type": "text",
            "text": GUIDE + head + mark,
            "cache_control": {"type": "ephemeral"},
        }
        messages = [
            {"role": "user", "content": [shared, {"type": "text", "text": tail or "."}]}
        ]
        container = None
        for _ in range(self.max_turns):
            r = await self._send(
                messages, self.effort, 16_000, TOOLS, container=container
            )
            container = r.container.id if r.container else container
            messages.append({"role": "assistant", "content": r.content})
            calls = [b for b in r.content if b.type == "tool_use"]
            if not calls:  # a paused turn can still carry tool calls: they need results first
                if r.stop_reason == "pause_turn":
                    continue
                return "".join(b.text for b in r.content if b.type == "text")
            results = await asyncio.gather(*(self._run(b.name, b.input) for b in calls))
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": b.id, "content": out}
                        for b, out in zip(calls, results)
                    ],
                }
            )
        raise RuntimeError(f"judge did not finish within {self.max_turns} turns")

    async def _run(self, name: str, args: dict) -> str:
        if name == "sql":
            return self.store.sql(args.get("query", ""))
        if name == "llm_query":
            return await self.llm_query(
                args.get("question", ""), list(args.get("ids", []))
            )
        return f"error: no tool {name!r}"

    async def llm_query(self, question: str, ids: list[str]) -> str:
        text = self.store.text(ids, SUB_CHARS)
        if not text:
            return "error: none of those ids exist; find ids with sql first"
        prompt = f"<nodes>{text}\n</nodes>\n\n{question}\nAnswer in at most 150 words. Quote file names."
        r = await self._send(
            [{"role": "user", "content": prompt}],
            self.sub_effort,
            4_000,
            None,
            sub=True,
        )
        return "".join(b.text for b in r.content if b.type == "text")[:ANSWER_CHARS]

    async def _send(
        self, messages, effort, max_tokens, tools, container=None, sub=False
    ):
        r = await self._api.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            output_config={"effort": effort},
            messages=messages,
            # the root's loop re-sends its history each turn, so cache it; a sub-call is read once
            **(
                {"tools": tools, "cache_control": {"type": "ephemeral"}}
                if tools
                else {}
            ),
            **({"container": container} if container else {}),
        )
        u = r.usage
        sizes = dict(
            input=u.input_tokens,
            cache_write=u.cache_creation_input_tokens or 0,
            cache_read=u.cache_read_input_tokens or 0,
        )
        self.usage.update(
            sizes, output=u.output_tokens, requests=1, sub_requests=int(sub)
        )
        self.usage["largest"] = max(self.usage["largest"], sum(sizes.values()))
        if r.stop_reason == "refusal":
            raise RuntimeError(f"judge declined: {r.stop_details}")
        return r


def _tool(name: str, description: str, properties: dict) -> dict:
    return {
        "name": name,
        "description": description,
        "allowed_callers": [CODE],
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
        },
    }


TOOLS = [
    {"type": CODE, "name": "code_execution"},
    _tool(
        "sql",
        "One read-only SQLite query over the submission's store. Returns JSON rows.",
        {"query": {"type": "string"}},
    ),
    _tool(
        "llm_query",
        "Ask a sub-model one question about the full text of the given node ids.",
        {
            "question": {"type": "string"},
            "ids": {"type": "array", "items": {"type": "string"}},
        },
    ),
]
