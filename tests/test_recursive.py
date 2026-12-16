"""The recursive judge (ADR0030): the store is pure and covers what collect() reads; the engine runs
the tools Claude's code calls and returns the final text. A scripted fake API, no paid calls."""

import asyncio
import json
import subprocess
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from backofficemac.rubrics.recursive import RLM
from backofficemac.rubrics.store import CHARS, Store, load_repo
from backofficemac.rubrics.submission import texts, tracked

REPO = Path(__file__).parents[1]
FILES = [
    (
        "docs/design/adr/0001-x.md",
        "# Context\nWhy.\n## Decision\nWe use `src/pkg/a.py`.\n",
    ),
    (
        "src/pkg/a.py",
        "from .b import f\n\ndef g():\n    return f()\n\nclass H:\n    pass\n",
    ),
    ("src/pkg/b.py", "def f():\n    return 1  # see ADR0001\n"),
]


def test_the_store_covers_every_file_the_whole_repo_judge_reads():
    store = load_repo(REPO)
    ids = {i for (i,) in store.db.execute("SELECT id FROM nodes WHERE kind='file'")}
    assert ids == {n for n, _ in texts(REPO, tracked(REPO))}
    binaries = store.sql("SELECT id FROM nodes WHERE kind='binary' LIMIT 200")
    assert {r["id"] for r in json.loads(binaries)} | ids == set(tracked(REPO))  # every tracked file
    assert ".png" in store.overview()
    assert len(store.overview()) < 8_000  # about 2k tokens, whatever the files' size


def test_sections_and_edges():
    s = Store(FILES)
    labels = json.loads(
        s.sql("SELECT label FROM nodes WHERE kind='section' ORDER BY id")
    )
    assert [r["label"] for r in labels] == [
        "Context",
        "Decision",
        "def g",
        "class H",
        "def f",
    ]
    edges = {
        (r["src"], r["dst"], r["rel"])
        for r in json.loads(s.sql("SELECT * FROM edges WHERE rel != 'contains'"))
    }
    assert edges == {
        ("docs/design/adr/0001-x.md", "src/pkg/a.py", "links"),
        ("src/pkg/a.py", "src/pkg/b.py", "imports"),
        ("src/pkg/b.py", "docs/design/adr/0001-x.md", "links"),
    }
    assert "src/pkg/b.py" in s.sql(
        "SELECT id FROM nodes_fts WHERE nodes_fts MATCH 'ADR0001'"
    )


def test_sql_is_read_only_and_capped():
    s = Store([("big.md", "x" * 50_000)])
    assert s.sql("DELETE FROM nodes").startswith("error:")
    assert s.sql("SELECT nope").startswith("error:")
    out = s.sql("SELECT text FROM nodes")
    assert len(out) < CHARS + 200 and out.endswith("select substr(text, start, 6000)]")


class FakeAPI:
    """Claude's turns, scripted: code calls sql and llm_query, then the final answer."""

    def __init__(self, turns):
        self.turns, self.requests = list(turns), []
        self.messages = self

    async def create(self, **kw):
        self.requests.append(kw)
        if "tools" not in kw:  # an llm_query sub-call
            text = kw["messages"][0]["content"]
            return reply(
                [N(type="text", text=f"sub saw {text.count('=====') // 2} nodes")],
                "end_turn",
                kw,
            )
        return self.turns.pop(0)(kw)


def reply(content, stop, kw):
    usage = N(
        input_tokens=10,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=5,
        output_tokens=3,
    )
    return N(content=content, stop_reason=stop, usage=usage, container=N(id="c1"))


def code_calls(*calls):
    return lambda kw: reply(
        [
            N(type="tool_use", id=f"t{i}", name=n, input=a)
            for i, (n, a) in enumerate(calls)
        ],
        "tool_use",
        kw,
    )


def rlm_with(turns, store=None, max_turns=5):
    rlm = RLM.__new__(RLM)
    rlm.store, rlm.model, rlm.effort, rlm.sub_effort = (
        store or Store(FILES),
        "m",
        "medium",
        "low",
    )
    rlm.max_turns, rlm._api, rlm.usage = max_turns, FakeAPI(turns), Counter()
    return rlm


def test_rlm_runs_the_tools_code_calls_and_returns_the_final_text():
    final = lambda kw: reply(
        [
            N(
                type="text",
                text="Fine. <evidence>src/pkg/a.py</evidence> <score>0.75</score>",
            )
        ],
        "end_turn",
        kw,
    )
    rlm = rlm_with(
        [
            code_calls(
                ("sql", {"query": "SELECT id FROM nodes WHERE kind='file'"}),
                (
                    "llm_query",
                    {"question": "ok?", "ids": ["src/pkg/a.py", "src/pkg/b.py"]},
                ),
            ),
            final,
        ]
    )
    prompt = '<task>t</task>\n\n<submission>\noverview\n</submission>\n\n<criterion name="x">c</criterion>'
    assert asyncio.run(rlm.complete(prompt)).endswith("<score>0.75</score>")

    root2 = rlm._api.requests[-1]
    results = root2["messages"][2]["content"]  # the list is shared: [task, code, results, answer]
    assert [r["tool_use_id"] for r in results] == ["t0", "t1"]
    assert (
        "src/pkg/b.py" in results[0]["content"]
        and results[1]["content"] == "sub saw 2 nodes"
    )
    assert root2["container"] == "c1" and root2["cache_control"] == {
        "type": "ephemeral"
    }
    first = rlm._api.requests[0]["messages"][0]["content"]
    assert first[0]["cache_control"] and first[0]["text"].endswith(
        "</submission>"
    )  # shared, cached
    assert rlm.usage["requests"] == 3 and rlm.usage["sub_requests"] == 1


def test_rlm_stops_at_its_turn_limit():
    rlm = rlm_with([code_calls(("sql", {"query": "SELECT 1"}))] * 2, max_turns=2)
    with pytest.raises(RuntimeError, match="within 2 turns"):
        asyncio.run(rlm.complete("<submission>o</submission> c"))


def test_llm_query_rejects_unknown_ids():
    assert asyncio.run(rlm_with([]).llm_query("q", ["nope"])).startswith("error:")


def test_a_paused_turn_with_tool_calls_gets_their_results():
    """pause_turn can carry tool calls; the next request must answer them (the API 400s otherwise)."""
    paused = lambda kw: reply([N(type="tool_use", id="p1", name="sql", input={"query": "SELECT 1"})], "pause_turn", kw)
    final = lambda kw: reply([N(type="text", text="<score>1</score>")], "end_turn", kw)
    rlm = rlm_with([paused, final])
    assert asyncio.run(rlm.complete("<submission>x</submission> grade")) == "<score>1</score>"
    answered = [b for m in rlm._api.requests[-1]["messages"] if m["role"] == "user" for b in m["content"]
                if isinstance(b, dict) and b.get("type") == "tool_result"]
    assert [b["tool_use_id"] for b in answered] == ["p1"]


def test_tool_calls_end_the_assistant_turn_that_is_sent_back():
    """With two code executions at once, a finished one's result can follow the pending tool call
    (seen 2026-12-16); sent back in that order the API 400s, so the calls go last."""
    mixed = lambda kw: reply([N(type="server_tool_use", id="s1"), N(type="tool_use", id="t1", name="sql", input={"query": "SELECT 1"}),
                              N(type="code_execution_tool_result", tool_use_id="s2")], "tool_use", kw)
    final = lambda kw: reply([N(type="text", text="<score>1</score>")], "end_turn", kw)
    rlm = rlm_with([mixed, final])
    asyncio.run(rlm.complete("<submission>x</submission> grade"))
    turn = [m for m in rlm._api.requests[-1]["messages"] if m["role"] == "assistant"][0]["content"]
    assert [b.type for b in turn] == ["server_tool_use", "code_execution_tool_result", "tool_use"]
