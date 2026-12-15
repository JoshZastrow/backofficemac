"""C4 against a real macOS VM over cua-spacesd, and the whole OpenEnv path on top of it.

    uv run pytest -m vm      # needs `lume serve` and bom-golden or bom-base; boots three clones

The episode tests use a tiny TextEdit task so they run before Numbers is installed: its grader is pure
and goes through the same judge() as the real tasks, so the reward is read from the VM's final state.
"""

import asyncio
import csv
import hashlib
import json
import socket
import struct
import threading
import time
import types
import uuid
from pathlib import Path

import pytest

from backofficemac import numbers, sandbox
from backofficemac.env import MacEnv, load_config
from backofficemac.grading import Grade

pytestmark = pytest.mark.vm
TEXT = "123 abc"  # no capital and no sentence start, so TextEdit's autocorrect leaves it alone
# A cold TextEdit launch on a fresh clone takes longer than a fixed sleep. Wait until it is the
# frontmost app (lsappinfo needs no permission); its window can still be a moment behind (see opened).
FRONT = ('for i in $(seq 1 60); do lsappinfo info -only name "$(lsappinfo front)" | grep -q TextEdit'
         " && break; sleep 0.5; done; sleep 1")


def image() -> str:
    cfg = load_config()["sandbox"]
    try:
        names = asyncio.run(sandbox.vms())
    except Exception:
        pytest.skip("lume serve is not answering")
    for vm in (cfg["golden"], cfg["base"]):
        if vm in names:
            return vm
    pytest.skip("no bom-golden or bom-base VM: run bom install")


def opened(sb, do, cmd: str) -> None:
    """Run cmd (which opens a window) and wait until the screen shows it. A click that lands on the
    wallpaper before the window is drawn hides every window (macOS 26), and the keys after it are lost.
    An agent is safe from this because it looks at a screenshot first; this test has to wait for one."""
    before = do(sb.screenshot())
    do(sb.run(f"{cmd} && {FRONT}"))
    for _ in range(40):
        if do(sb.screenshot()) != before:
            break
        time.sleep(0.5)
    time.sleep(3)  # the menu bar changes before the window is drawn: give the window time to appear


def png_size(png: bytes) -> tuple[int, int]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", png[16:24])


# --- C4: every sandbox operation on one live clone --------------------------------------------


@pytest.fixture(scope="module")
def vm():
    """One clone for the module, driven from one event loop (a cua connection is bound to it)."""
    loop = asyncio.new_event_loop()
    sb = loop.run_until_complete(
        sandbox.provision(image(), f"bom-test-{uuid.uuid4().hex[:6]}")
    )
    yield sb, loop.run_until_complete
    loop.run_until_complete(sb.stop())
    loop.close()


def test_provision_connects_with_the_vms_own_token(vm):
    sb, do = vm
    assert sb.home.startswith("/Users/")
    assert sb.name in do(sandbox.vms())


def test_golden_has_answered_numbers_contacts_prompt(vm):
    """ADR0029: unanswered, it covers the agent's first document and refuses its clicks."""
    sb, do = vm
    assert do(numbers.contacts_answered(sb))


def test_run_returns_exit_code_and_merged_output(vm):
    sb, do = vm
    code, out = do(sb.run("pwd; echo oops >&2; exit 3"))
    assert code == 3
    assert out.splitlines() == [sb.home, "oops"]


def test_put_and_get_round_trip_bytes(vm, tmp_path):
    sb, do = vm
    data = bytes(range(256)) * 64
    (tmp_path / "in.bin").write_bytes(data)
    do(sb.put(tmp_path / "in.bin", "bom/deep/in.bin"))
    assert (
        do(sb.run("shasum -a 256 bom/deep/in.bin"))[1].split()[0]
        == hashlib.sha256(data).hexdigest()
    )
    do(sb.get("bom/deep/in.bin", tmp_path / "out.bin"))
    assert (tmp_path / "out.bin").read_bytes() == data


def test_screenshot_is_a_1024x768_png(vm):
    sb, do = vm
    assert png_size(do(sb.screenshot())) == (1024, 768)


def test_typing_and_a_shortcut_change_a_file_in_the_guest(vm):
    sb, do = vm
    opened(sb, do, 'printf "" > note.txt && open -e note.txt')
    do(sb.click(400, 300))  # into the document window
    do(sb.type(TEXT))
    do(sb.key(["cmd", "s"]))
    # The first save after a cold boot can take seconds: poll the file, don't sleep a fixed time.
    saved = do(sb.run(f'for i in $(seq 1 20); do [ -s note.txt ] && break; sleep 0.5; done; cat note.txt'))
    assert saved[1] == TEXT
    do(sb.run("killall TextEdit"))


def test_scroll_and_page_keys_move_the_view(vm):
    sb, do = vm
    opened(sb, do, 'seq -f "line %g" 1 500 > long.txt && open -e long.txt')
    do(sb.click(400, 300))
    top = do(sb.screenshot())
    do(sb.scroll(400, 300, 0, 10))
    time.sleep(1)
    scrolled = do(sb.screenshot())
    do(sb.key(["PageDown"]))
    time.sleep(1)
    paged = do(sb.screenshot())
    assert len({top, scrolled, paged}) == 3
    do(sb.click(400, 300, count=2))
    do(sb.click(400, 300, button="right"))
    do(sb.key(["escape"]))
    do(sb.drag(200, 200, 400, 260))
    do(sb.run("killall TextEdit"))


# --- The OpenEnv server: tool calls in, a reward judged from the VM's state out -------------------


def make_note(task, seed, out: Path):
    (out / "guest/Documents").mkdir(parents=True)
    (out / "guest/Documents/note.csv").write_text(
        ""
    )  # setup turns it into note.txt in TextEdit
    (out / "guest/Documents/reference.txt").write_text("do not edit\n")
    (out / "instruction.md").write_text(
        f"Type {TEXT} in the open TextEdit document and save it.\n"
    )
    (out / "answer.json").write_text(json.dumps({"expected": [{"text": TEXT}]}))
    digest = hashlib.sha256(json.dumps([task, seed]).encode()).hexdigest()
    (out / "meta.json").write_text(
        json.dumps({"task": task, "seed": seed, "digest": digest})
    )


def grade_note(instance: Path, rows):
    ok = rows == json.loads((instance / "answer.json").read_text())["expected"]
    return Grade(1.0 if ok else 0.0, "success" if ok else "fail")


NOTE = types.SimpleNamespace(
    NAME="note",
    OUTPUT="Documents/note.txt",
    PROTECTED=["Documents/reference.txt"],
    grade=grade_note,
)


async def open_in_textedit(sb, csv_remote, dst_remote):
    """Setup (control plane): the injected stand-in for Numbers' seed_table."""
    txt = csv_remote.removesuffix(".csv") + ".txt"
    await sb.run(f'mv "{csv_remote}" "{txt}" && open -e "{txt}" && {FRONT}')


async def export_text(sb, src_remote, csv_remote):
    """Collect (control plane): the saved note as a one-column CSV."""
    await sb.run(
        f'{{ echo text; cat "{src_remote}"; echo; }} > "{csv_remote}"; killall TextEdit'
    )


def note_env(runs: Path, golden: str):
    config = {
        "sandbox": {"base": "bom-base", "golden": golden},
        "episode": {"max_steps": 20, "deadline_s": 600, "runs": str(runs)},
    }

    class NoteEnv(MacEnv):
        def __init__(self):
            super().__init__(
                config,
                tasks={"note": NOTE},
                make=make_note,
                sweep=lambda keep: asyncio.sleep(
                    0, []
                ),  # never touch the user's other VMs
                seed_table=open_in_textedit,
                export_table=export_text,
            )

    return NoteEnv


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    import uvicorn
    from openenv.core.env_server.http_server import create_app
    from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation

    runs = tmp_path_factory.mktemp("runs")
    app = create_app(
        note_env(runs, image()), CallToolAction, CallToolObservation, env_name="note"
    )
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}", runs
    srv.should_exit = True


def episode(url: str, steps: list[tuple[str, dict]]):
    from openenv.core.env_server.mcp_types import CallToolAction
    from openenv.core.mcp_client import MCPToolClient

    async def go():
        async with MCPToolClient(base_url=url, message_timeout_s=600) as env:
            first = await env.reset(task="note", seed=0)
            for tool, args in steps:
                r = await env.step(CallToolAction(tool_name=tool, arguments=args))
                assert not r.done, (tool, r.observation)
            return first, await env.step(
                CallToolAction(tool_name="submit", arguments={})
            )

    return asyncio.run(go())


def read_csv(path: Path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def test_tool_calls_through_the_server_edit_the_vm_and_the_grader_pays(server):
    url, runs = server
    first, end = episode(
        url,
        [
            ("left_click", {"coordinate": [400, 300]}),
            ("type", {"text": TEXT}),
            ("key", {"text": "cmd+s"}),
            ("wait", {"duration": 5}),  # the first save after a cold boot can take seconds
        ],
    )
    assert "image" in json.dumps(first.observation.result, default=str)
    assert first.observation.metadata["instruction"].startswith("Type 123 abc")
    assert end.done and end.reward == 1.0, end.observation.metadata
    ep = runs / end.observation.metadata["episode_id"]
    assert read_csv(ep / "out.csv") == [{"text": TEXT}]
    assert json.loads((ep / "reward.json").read_text())["reward"] == 1.0
    events = [json.loads(line) for line in (ep / "events.jsonl").read_text().splitlines()]
    calls = [e["data"]["name"] for e in events if e["kind"] == "tool_call"]
    assert calls == ["left_click", "type", "key", "wait", "submit"]


def test_submitting_without_acting_scores_zero_from_the_same_vm_state(server):
    url, runs = server
    _, end = episode(url, [])
    assert end.done and end.reward == 0.0
    assert end.observation.metadata["grade"]["label"] == "fail"
