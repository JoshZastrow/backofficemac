"""WP-7a as a test (Evidence plan E4): headless Claude Code with no shell drives `bom mcp` through
one task and seed on the golden VM (invoice seed 0 by default), and the Episode folder agrees with
the client's own transcript.

    uv run pytest -m vm tests/test_uat.py     # needs bom-golden, `claude` on PATH, and a paid model call
    BOM_UAT="invoice:1 fund_update:0" uv run pytest -m vm tests/test_uat.py    # one run per task:seed

Its stream-json transcript is saved in the Episode folder as client.jsonl, and reduced by
`report.transcript` to transcript.jsonl (text, calls, text results, the result line; no pixels), the
form results/ commits. Both write the home folder as ~.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from backofficemac import tasks
from backofficemac.env import MacEnv, load_config
from backofficemac.episode import Episode
from backofficemac.report import transcript

pytestmark = pytest.mark.vm
CASES = [(t, int(n)) for t, n in (c.split(":") for c in os.environ.get("BOM_UAT", "invoice:0").split())]
PREFIX = "mcp__backofficemac__"


def blocks(lines: list[dict], role: str, kind: str):
    for line in lines:
        content = (
            line.get("message", {}).get("content") if line.get("type") == role else None
        )
        yield from (
            b for b in content or () if isinstance(b, dict) and b.get("type") == kind
        )


def text_of(result: dict) -> str:
    c = result.get("content")
    return c if isinstance(c, str) else " ".join(b.get("text", "") for b in c or ())


def files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.mark.parametrize("task,seed", CASES)
def test_claude_code_without_a_shell_plays_a_task(tmp_path, task, seed):
    if not shutil.which("claude"):
        pytest.skip("claude is not on PATH")
    config = tmp_path / "mcp.json"
    server = {"command": sys.executable, "args": ["-m", "backofficemac.cli", "mcp"]}
    config.write_text(json.dumps({"mcpServers": {"backofficemac": server}}))
    proc = subprocess.run(
        [
            "claude",
            "-p",
            f"Start the {task} task, seed {seed}, do it, then submit.",
            "--mcp-config",
            str(config),
            "--strict-mcp-config",
            "--tools",
            "",
            "--allowedTools",
            "mcp__backofficemac",
            "--output-format",
            "stream-json",
            "--verbose",
        ],
        cwd=tmp_path,  # a neutral working folder: the transcript records it
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=3600,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    lines = [json.loads(x) for x in proc.stdout.splitlines() if x.strip()]
    uses = list(blocks(lines, "assistant", "tool_use"))
    assert all(b["name"].startswith(PREFIX) for b in uses)  # no shell, no file tools
    results = {b["tool_use_id"]: b for b in blocks(lines, "user", "tool_result")}

    start = next(b for b in uses if b["name"] == PREFIX + "start_task")
    episode_id = re.search(r"Episode ([\w-]+)\.", text_of(results[start["id"]])).group(
        1
    )
    ep = Episode(Path(load_config()["episode"]["runs"]).expanduser() / episode_id)
    home = lambda text: text.replace(str(Path.home()), "~")
    (ep.dir / "client.jsonl").write_text(home(proc.stdout))
    events = ep.events()
    reduced = (json.dumps(r, ensure_ascii=False) + "\n" for r in transcript(lines, events))
    (ep.dir / "transcript.jsonl").write_text(home("".join(reduced)))

    assert [e["kind"] for e in events].count("ended") == 1 and events[-1][
        "kind"
    ] == "ended"
    allowed = {t.name for t in asyncio.run(MacEnv().mcp_server.list_tools())}
    calls = [e["data"]["name"] for e in events if e["kind"] == "tool_call"]
    assert set(calls) <= allowed, set(calls) - allowed
    fresh = tasks.make(task, seed, tmp_path / "instance")
    assert files(ep.dir / "instance") == files(fresh)

    # Every MCP call after start_task is one tool_call, except bom mcp's own refusals (no task
    # running), a call to a tool the server doesn't have (the client refuses it and it never
    # reaches the server), and the call that found a limit reached, which ends the Episode unlogged.
    refused = ("No task is running", "<tool_use_error>Error: No such tool available")
    steps = [
        b
        for b in uses
        if b["name"] != PREFIX + "start_task"
        and not text_of(results.get(b["id"], {})).startswith(refused)
    ]
    unlogged = events[-1]["data"]["reason"] in ("max_steps", "deadline")
    assert len(steps) - unlogged == len(calls)
