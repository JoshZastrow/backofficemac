"""bom mcp: the environment as a local MCP server, for any agent that speaks MCP over stdio
(Claude Desktop, Claude Code, Codex, opencode, Pi). server.py is the other door: the OpenEnv server
for training harnesses.

    claude mcp add backofficemac -- bom mcp

`start_task(task, seed)` resets the environment. Every other tool is the environment's own tool,
run as a step of the current Episode through MacEnv.step_async, so the log, the limits and the
grade are exactly those of an OpenEnv rollout. `submit` returns the reward and the failed checks.

Not part of the environment: this is a client of MacEnv, like a harness. Honest limit: an agent
that also has a shell can read the answer keys under ~/BackOfficeMac/runs. When the score matters,
give the agent only these tools (e.g. `claude -p --tools ""`, or Claude Desktop, which has no shell).
"""

from __future__ import annotations

import asyncio
import os
import signal
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import Tool
from fastmcp.tools.base import ToolResult
from mcp.types import TextContent
from openenv.core.env_server.mcp_types import CallToolAction
from pydantic import PrivateAttr

from .env import MacEnv
from .episode import state

INSTRUCTIONS = """Back Office Mac: back-office tasks in a fresh macOS VM.
Call start_task (task "invoice", seed 0 to start). It takes about a minute and returns the
instruction and a screenshot. Work only through the computer tools; each returns a new
screenshot. Coordinates are pixels in that screenshot. Call submit when done to get the grade."""

SUBMIT = (
    "Finish the task and get its grade: the reward (0 to 1) and the checks that failed."
)


def text(s: str) -> TextContent:
    return TextContent(type="text", text=s)


def report(obs) -> ToolResult:
    """A step's observation as MCP content: the screenshot, or the grade once the Episode ends."""
    if obs.error:
        raise ToolError(obs.error.message)
    if not obs.done:
        return ToolResult(content=obs.result.content)
    m, g = obs.metadata, obs.metadata["grade"]
    lines = [
        f"Episode {m['episode_id']} ended ({m['reason']}): reward {obs.reward:.2f}, {g['label']}."
    ]
    lines += [
        f"- failed: {c['name']}: {c['detail']}" for c in g["checks"] if not c["ok"]
    ]
    return ToolResult(content=[text("\n".join(lines))])


class Step(Tool):
    """One of the environment's tools, run as a step of the current Episode."""

    _env: Any = PrivateAttr()

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        env = self._env
        if env.ep is None or state(env.ep.events()).ended:
            raise ToolError("No task is running: call start_task first.")
        try:
            return report(
                await env.step_async(
                    CallToolAction(tool_name=self.name, arguments=arguments)
                )
            )
        except ToolError:
            raise
        except Exception as e:  # a host failure: the Episode is masked (not scored)
            raise ToolError(
                f"The environment failed and the task was not scored: {e}"
            ) from e


async def build(env: MacEnv) -> FastMCP:
    mcp = FastMCP("backofficemac", instructions=INSTRUCTIONS)

    @mcp.tool
    async def start_task(task: str = "invoice", seed: int = 0) -> ToolResult:
        """Start a task in a fresh macOS VM (about a minute). Returns the instruction and the first
        screenshot. Tasks: invoice, invoice_hard, fund_update. Each seed is a different variant."""
        try:
            obs = await env.reset_async(task=task, seed=seed)
        except Exception as e:
            raise ToolError(f"Could not start {task} seed {seed}: {e}") from e
        intro = f"Episode {obs.metadata['episode_id']}.\n\n{obs.metadata['instruction']}\n\nCall submit when done."
        return ToolResult(content=[text(intro), *obs.result.content])

    for t in await env.mcp_server.list_tools():
        step = Step(
            name=t.name,
            description=SUBMIT if t.name == "submit" else t.description,
            parameters=t.parameters,
        )
        step._env = env
        mcp.add_tool(step)
    return mcp


async def release(env: MacEnv) -> None:
    """The agent went away mid-task: mask the Episode and free its VM."""
    if env.ep is not None and state(env.ep.events()).ended is None:
        await env._mask("the MCP client disconnected")


def serve(env: MacEnv | None = None) -> None:
    async def main():
        e = env or MacEnv()
        mcp = await build(e)
        # Clients stop a stdio server by closing stdin or by SIGTERM. The stdin reader blocks in a
        # thread, so on a signal release the Episode from the loop, then exit. One release serves both.
        loop, done = asyncio.get_running_loop(), []

        def once() -> asyncio.Future:
            done or done.append(asyncio.ensure_future(release(e)))
            return done[0]

        async def on_signal():
            try:
                await once()
            finally:
                os._exit(0)

        for sig in (signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(sig, lambda: loop.create_task(on_signal()))
        try:
            await mcp.run_async(transport="stdio", show_banner=False)
        finally:
            await once()

    asyncio.run(main())
