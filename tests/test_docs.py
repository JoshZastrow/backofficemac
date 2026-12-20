"""The manual's Bring your own harness recipe, run as printed: the PyAutoGUI table against translate(),
and the episode loop against MacEnv behind OpenEnv's server, with the folder sandbox (no VM)."""

import json
import re
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from openenv.core.env_server.http_server import create_app
from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation
from test_env import FAKE, Rig

PAGE = (Path(__file__).parents[1] / "docs/manual/connect.mdx").read_text()
BLOCKS = re.findall(r"```python\n(.*?)```", PAGE, re.S)
ROWS = [
    r.strip("|").split(" | ")
    for r in PAGE.split("| PyAutoGUI call | Tool calls |")[1]
    .split("\n\n")[0]
    .strip()
    .splitlines()[1:]
]


def ticks(cell):
    return re.findall(r"`([^`]*)`", cell)


def translate(call):
    ns = {}
    exec(next(b for b in BLOCKS if "def translate" in b), ns)
    return ns["translate"](call)


@pytest.mark.parametrize("left,right", ROWS)
def test_each_pyautogui_row_is_what_translate_returns(left, right):
    if right.startswith("none"):
        for call in ticks(left):
            with pytest.raises(ValueError):
                translate(call)
    else:
        want = [
            (name, json.loads(args))
            for name, args in (t.split(" ", 1) for t in ticks(right))
        ]
        assert translate(ticks(left)[0]) == want


@pytest.fixture
def url(tmp_path):
    def env():  # one MacEnv per session, as `bom serve` makes them
        d = tmp_path / str(time.monotonic_ns())
        d.mkdir()
        rig = Rig(d, max_steps=100)
        rig.env.tasks["invoice"] = FAKE
        return rig.env

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_app(env, CallToolAction, CallToolObservation, env_name="fake")
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True


def test_the_episode_loop_steps_every_translated_row_and_ends_graded(url):
    script = [
        tc
        for left, right in ROWS
        if not right.startswith("none")
        for tc in translate(ticks(left)[0])
        if tc[0] != "wait"
    ] + [("submit", {})]
    loop = next(b for b in BLOCKS if "async def rollout" in b)
    src = loop.replace("raise NotImplementedError", "return SCRIPT.pop(0)")
    src = src.replace('rollout("invoice", 0)', 'rollout("invoice", 0, URL)')
    ns = {"SCRIPT": script, "URL": url}
    exec(src, ns)
    assert not script
    assert [
        h for h in ns["history"] if isinstance(h[2], str)
    ] == []  # no action came back as an error
    assert ns["reward"] == 0.0 and ns["grade"]["label"] == "fail"


def test_the_first_client_example_runs_as_printed(url, capsys):
    """The page's first block: reset, one click, submit; it prints the instruction, then reward and label."""
    first = BLOCKS[0].replace("http://127.0.0.1:8000", url)
    exec(first, {"__name__": "__main__"})
    out = capsys.readouterr().out.strip().splitlines()
    assert out[-1] == "0.0 fail" and out[0]


def test_every_adr_names_its_evidence_and_the_named_tests_exist():
    root = Path(__file__).parents[1]
    rows = [r for r in (root / "docs/design/adr/README.md").read_text().splitlines() if re.match(r"\| \[\d{4}\]", r)]
    tests = "".join(p.read_text() for p in (root / "tests").glob("test_*.py"))
    assert len(rows) >= 32
    for row in rows:
        evidence = row.strip("|").split(" | ")[-1]
        assert evidence.strip(), row
        for name in re.findall(r"\b(test_\w+)\b", evidence):
            assert f"def {name}" in tests or (root / "tests" / f"{name}.py").is_file(), name


def test_the_cookbook_report_example_checks_against_its_attempt(tmp_path):
    """Write a report's example, as printed, beside the committed copy of its attempt. The call, export and
    check citations verify; the trimmed copy does not keep shots/0040.png, so the frame is not retained."""
    import shutil
    import textwrap

    from backofficemac.viewer import cite

    page = (Path(__file__).parents[1] / "docs/manual/cookbook.mdx").read_text()
    section = page.split("## Write a report")[1].split("### With a coding agent")[0]
    block = lambda lang: textwrap.dedent(re.search(rf"( *)```{lang}\n(.*?)\n *```", section, re.S).group(0))
    body = lambda lang: block(lang).split("\n", 1)[1].rsplit("\n", 1)[0]
    runs = tmp_path / "runs"
    shutil.copytree(Path(__file__).parents[1] / "results/2026-12-16-k3-agents/fund_update-0-853dfcc3",
                    runs / "fund_update-0-853dfcc3")
    (runs / "reports").mkdir()
    (runs / "reports/tidewater-flag.md").write_text(body("markdown"))
    (runs / "reports/tidewater-flag.citations.json").write_text(body("json"))
    v = cite.verify(runs / "reports/tidewater-flag.md")
    assert v["errors"] == [] and v["title"] == "Tidewater Opportunities Fund is flagged for review"
    status = {c["id"]: (c["status"], c["reason"]) for c in v["citations"]}
    assert {i: s for i, (s, _) in status.items()} == {"1": "Verified", "2": "Unavailable", "3": "Verified",
                                                     "4": "Verified"}
    assert status["2"][1] == "shots/0040.png is not retained in this folder"
