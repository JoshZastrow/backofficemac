"""The OpenEnv wire without a VM: server.py's create_app call behind a real uvicorn, driven by the
client code docs/manual/connect.mdx shows (MCPToolClient over the /ws WebSocket), on the folder sandbox."""

import asyncio
import base64
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from openenv.core.env_server.http_server import create_app
from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation
from openenv.core.mcp_client import MCPToolClient
from test_env import PNG, Rig

from backofficemac.env import MacEnv
from backofficemac.episode import Episode, state


@pytest.fixture
def served(tmp_path):
    """A server whose sessions each get a fresh MacEnv on one Rig's fakes, as server.py builds it."""
    rig = Rig(tmp_path)
    e = rig.env

    def factory():
        return MacEnv(
            e.config,
            tasks=e.tasks,
            make=e.make,
            provision=e.provision,
            sweep=e.sweep,
            seed_table=e.seed_table,
            export_table=e.export_table,
        )

    app = create_app(
        factory, CallToolAction, CallToolObservation, env_name="backofficemac"
    )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{port}", rig
    srv.should_exit = True


def ended(rig, episode_id, wait_s=5.0):
    """The end reason, once the server has written it (a session closes after the client leaves)."""
    until = time.monotonic() + wait_s
    while (end := state(Episode(rig.env.runs / episode_id).events()).ended) is None:
        if time.monotonic() > until:
            return None
        time.sleep(0.02)
    return end


def test_the_documented_client_runs_an_episode_then_a_dropped_session_is_masked(served):
    url, rig = served

    async def dropped():
        async with MCPToolClient(base_url=url, message_timeout_s=60) as env:
            first = await env.reset(task="fake", seed=0)
            await env.step(
                CallToolAction(tool_name="left_click", arguments={"coordinate": [1, 2]})
            )
            return first.observation.metadata["episode_id"]  # leaves without submit

    episode_id = asyncio.run(dropped())
    assert ended(rig, episode_id) == "masked"
    reward = (rig.env.runs / episode_id / "reward.json").read_text()
    assert "the client closed the session" in reward
    assert not rig.sb.dir.exists(), "the VM outlived its session"

    async def full():
        async with MCPToolClient(base_url=url, message_timeout_s=60) as env:
            first = await env.reset(task="fake", seed=0)
            png = base64.b64decode(first.observation.result["content"][0]["data"])
            step = await env.step(
                CallToolAction(
                    tool_name="left_click", arguments={"coordinate": [512, 384]}
                )
            )
            await env.step(CallToolAction(tool_name="wait", arguments={"duration": 0}))
            end = await env.step(CallToolAction(tool_name="submit", arguments={}))
            return first, png, step, end

    first, png, step, end = asyncio.run(full())
    assert first.observation.metadata["instruction"] == "Fix the ledger.\n"
    assert first.observation.metadata["screen"] == [1024, 768] and png == PNG
    assert not step.done and step.observation.result["content"][0]["type"] == "image"
    assert (
        end.done
        and end.reward == 0.0
        and end.observation.metadata["grade"]["label"] == "fail"
    )
    assert ended(rig, first.observation.metadata["episode_id"]) == "submitted"


def test_a_stateless_http_reset_does_not_leak_its_vm(served):
    """POST /reset builds an env, resets it and closes it: the VM goes with it."""
    url, rig = served
    r = httpx.post(f"{url}/reset", json={"task": "fake", "seed": 0}, timeout=60)
    assert r.status_code == 200, r.text
    episode_id = r.json()["observation"]["metadata"]["episode_id"]
    assert ended(rig, episode_id) == "masked" and not rig.sb.dir.exists()
