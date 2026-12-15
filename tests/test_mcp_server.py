"""bom mcp over the real MCP protocol (FastMCP's in-memory client) with the folder sandbox: no VM."""

import asyncio

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_env import Rig

from backofficemac.mcp_server import build, release

ENV_TOOLS = {"screenshot", "left_click", "double_click", "right_click", "left_click_drag", "scroll", "type", "key", "wait", "submit"}


def session(tmp_path, body):
    rig = Rig(tmp_path)

    async def go():
        async with Client(await build(rig.env)) as client:
            return await body(client, rig)

    return asyncio.run(go())


def test_lists_start_task_and_the_environment_tools(tmp_path):
    async def body(client, rig):
        return {t.name: t for t in await client.list_tools()}

    tools = session(tmp_path, body)
    assert set(tools) == ENV_TOOLS | {"start_task"}
    assert "grade" in tools["submit"].description and "step" not in tools["submit"].description
    assert tools["left_click"].input_schema["required"] == ["coordinate"]


def test_a_tool_before_start_task_says_what_to_do(tmp_path):
    async def body(client, rig):
        with pytest.raises(ToolError, match="call start_task first"):
            await client.call_tool("left_click", {"coordinate": [10, 10]})

    session(tmp_path, body)


def test_start_act_submit_returns_instruction_screenshots_and_grade(tmp_path):
    async def body(client, rig):
        start = await client.call_tool("start_task", {"task": "fake", "seed": 0})
        click = await client.call_tool("left_click", {"coordinate": [10, 10]})
        done = await client.call_tool("submit", {})
        return start, click, done, rig

    start, click, done, rig = session(tmp_path, body)
    assert [c.type for c in start.content] == ["text", "image"] and "Call submit" in start.content[0].text
    assert [c.type for c in click.content] == ["image"]
    assert "reward 0.00" in done.content[0].text and "(submitted)" in done.content[0].text
    assert rig.ended() == "submitted" and rig.reward()["reward"] == 0.0


def test_a_disconnect_mid_task_masks_the_episode_and_frees_the_vm(tmp_path):
    async def body(client, rig):
        await client.call_tool("start_task", {"task": "fake", "seed": 0})
        await release(rig.env)
        return rig

    rig = session(tmp_path, body)
    assert rig.ended() == "masked" and "masked" in rig.reward()
    assert not rig.sb.dir.exists()
