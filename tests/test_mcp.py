"""bom mcp over the real MCP protocol (FastMCP's in-memory client) with the folder sandbox: no VM."""

import asyncio

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_env import Rig

from backofficemac.mcp import build, release

ENV_TOOLS = {
    "screenshot", "zoom", "left_click", "right_click", "middle_click", "double_click", "triple_click",
    "left_click_drag", "mouse_move", "left_mouse_down", "left_mouse_up", "cursor_position",
    "scroll", "type", "key", "hold_key", "wait", "submit",
}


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
    assert "required" not in tools["left_click"].input_schema  # coordinate defaults to the pointer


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


STUB_SERVER = """
import sys, backofficemac.mcp as m
async def fake_release(e):
    open(sys.argv[1], "w").write("released")
m.release = fake_release
build = m.build
async def ready_build(e):  # signal readiness: serve installs its handlers right after build
    mcp = await build(e)
    open(sys.argv[1] + ".ready", "w").close()
    return mcp
m.build = ready_build
class E:
    class mcp_server:
        @staticmethod
        async def list_tools(): return []
m.serve(E())
"""


def test_sigterm_still_releases_the_episode(tmp_path):
    """Claude Code stops its MCP servers with SIGTERM, not only by closing stdin (UAT 2, ADR0028)."""
    import signal, subprocess, sys, time

    marker = tmp_path / "released"
    p = subprocess.Popen(
        [sys.executable, "-c", STUB_SERVER, str(marker)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    ready = tmp_path / "released.ready"
    for _ in range(300):  # imports can take seconds under load
        if ready.exists():
            break
        time.sleep(0.1)
    time.sleep(0.5)  # past the handler setup that follows build
    p.send_signal(signal.SIGTERM)
    p.wait(timeout=10)
    p.stdin.close()
    assert marker.read_text() == "released"


def test_extension_bundle_matches_its_source():
    """The committed Claude Desktop bundle is a build of extension/: repack it after an edit."""
    import json
    import tomllib
    import zipfile
    from pathlib import Path

    root = Path(__file__).parents[1]
    with zipfile.ZipFile(root / "extension/backofficemac.mcpb") as z:
        assert sorted(z.namelist()) == ["manifest.json", "server/bom-mcp"]
        for name in z.namelist():
            assert z.read(name) == (root / "extension" / name).read_bytes(), f"{name}: repack the bundle"
        assert z.getinfo("server/bom-mcp").external_attr >> 16 & 0o111, "the launcher must be executable"
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    assert json.loads((root / "extension/manifest.json").read_text())["version"] == version
