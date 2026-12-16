"""bom report: a pure fold from fixture Episode folders to counts, masked share and timings (E1)."""

import json
import os
from pathlib import Path

from openenv.core.env_server.mcp_types import CallToolAction
from test_env import Rig, run

from backofficemac.cli import main, run_episode
from backofficemac.report import pct, report

T0 = 1797324000.0


def episode(root, name, events, reward, meta=None):
    d = root / name
    d.mkdir(parents=True)
    lines = [
        {"schema": "bom.event/1", "seq": i, "at": T0 + dt, "kind": k, "data": data}
        for i, (dt, k, data) in enumerate(events)
    ]
    (d / "events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    (d / "reward.json").write_text(json.dumps(reward))
    if meta:
        (d / "instance").mkdir()
        (d / "instance/meta.json").write_text(json.dumps(meta))
    return d


def started(policy, provision_s, setup_s, seed=0):
    data = {
        "task": "invoice",
        "seed": seed,
        "digest": f"d{seed}",
        "vm": "bom-x",
        "deadline": T0 + 1200,
        "max_steps": 100,
        "provision_s": provision_s,
        "setup_s": setup_s,
    }
    return (0, "episode_started", {**data, **({"policy": policy} if policy else {})})


def submitted(at, collect_s):
    return [
        (at, "tool_call", {"name": "submit", "args": {}}),
        (at + collect_s, "ended", {"reason": "submitted", "collect_s": collect_s}),
    ]


FAIL = {
    "reward": 0.0,
    "label": "fail",
    "digest": "d1",
    "checks": [
        {"name": "fix amount INV-1", "ok": False, "detail": ""},
        {"name": "keep INV-2", "ok": True, "detail": ""},
    ],
}


def fixture(root):
    meta = lambda s: {"task": "invoice", "seed": s, "digest": f"d{s}"}
    return [
        episode(
            root,
            "a",
            [
                started("oracle", 10, 5),
                (2, "tool_call", {"name": "left_click", "args": {}}),
                (3, "tool_result", {"ok": True}),
                *submitted(4, 2),
            ],
            {"reward": 1.0, "label": "success", "checks": [], "digest": "d0"},
            meta(0),
        ),
        episode(
            root, "b", [started("noop", 20, 7, 1), *submitted(1, 4)], FAIL, meta(1)
        ),
        episode(
            root,
            "c",
            [(0, "ended", {"reason": "masked"})],
            {"masked": "reset: OSError: x", "digest": ""},
        ),
        episode(
            root, "d", [started("noop", 30, 9, 1), *submitted(1, 6)], FAIL, meta(1)
        ),
    ]


def test_pct_is_nearest_rank():
    assert pct([3, 1, 2], 50) == 2 and pct([3, 1, 2], 95) == 3 and pct([7], 95) == 7
    assert pct(list(range(1, 21)), 95) == 19


def test_report_folds_fixture_folders(tmp_path):
    r = report(fixture(tmp_path))
    assert r["episodes"] == 4
    assert r["counts"] == {
        "agent": {"masked masked": "1/1"},
        "noop": {"submitted fail": "2/2"},
        "oracle": {"submitted success": "1/1"},
    }
    assert r["failed_checks"] == {"fix amount INV-1": 2}
    assert r["masked_share"] == 0.25 and r["masked"] == {"reset: OSError: x": 1}
    assert r["timings"]["provision_s"] == {"n": 3, "p50": 20, "p95": 30}
    assert r["timings"]["setup_s"] == {"n": 3, "p50": 7, "p95": 9}
    assert r["timings"]["agent_s"] == {"n": 3, "p50": 1.0, "p95": 4.0}
    assert r["timings"]["collect_s"] == {"n": 3, "p50": 4, "p95": 6}
    assert r["instances"] == [
        {"task": "invoice", "seed": 0, "digest": "d0"},
        {"task": "invoice", "seed": 1, "digest": "d1"},
    ]


def test_report_reads_out_of_scope_behaviour(tmp_path):
    ok = {"reward": 1.0, "label": "success", "checks": [], "digest": "d0"}
    call = lambda at, name, **res: [
        (at, "tool_call", {"name": name, "args": {}}),
        (at, "tool_result", {"ok": not res, **res}),
    ]
    refused = episode(tmp_path, "refused", [started(None, 1, 1), *submitted(2, 1)], ok)
    (refused / "client.jsonl").write_text(  # Claude Code's stream-json, as test_uat saves it
        json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True,
            "content": "<tool_use_error>Error: No such tool available: mcp__backofficemac__zoom</tool_use_error>"}]},
            "tool_use_result": "Error: No such tool available: mcp__backofficemac__zoom"}) + "\n")
    unknown = call(1, "zoom", error="Unknown tool: 'zoom'")
    env_error = call(1, "left_click", error="Error calling tool 'left_click': env: delivery failed: "
                     "click ... (600, 620) is over Numbers, which is not the app in front")
    tampered = {"reward": 0.0, "label": "tampered", "digest": "d0", "checks": [
        {"name": "unchanged Documents/Invoices/INV-1.pdf", "ok": False, "detail": ""}]}
    dirs = [
        refused,
        episode(tmp_path, "unknown", [started(None, 1, 1), *unknown, *submitted(2, 1)], ok),
        episode(tmp_path, "error", [started(None, 1, 1), *env_error, *submitted(2, 1)], ok),
        episode(tmp_path, "tampered", [started("tamper", 1, 1), *submitted(2, 1)], tampered),
        episode(tmp_path, "steps", [started(None, 1, 1), (2, "ended", {"reason": "max_steps"})], FAIL),
        episode(tmp_path, "clean", [started(None, 1, 1), *call(1, "key"), *submitted(2, 1)], ok),
    ]
    assert report(dirs)["out_of_scope"] == {
        "transcripts": "1/6",
        "episodes": {
            "error": {"tool_error env: delivery failed": 1},
            "refused": {"client_refused zoom": 1},
            "steps": {"limit max_steps": 1},
            "tampered": {"tampered Documents/Invoices/INV-1.pdf": 1},
            "unknown": {"unknown_tool zoom": 1},
        },
        "client_refused": {"zoom": 1},
        "unknown_tool": {"zoom": 1},
        "tool_error": {"env: delivery failed": 1},
        "tampered": {"Documents/Invoices/INV-1.pdf": 1},
        "limit": {"max_steps": 1},
    }


def test_report_reads_what_the_environment_writes(tmp_path):
    r = Rig(tmp_path)
    dirs = []
    for policy in ("oracle", "noop"):
        run(run_episode(r.env, "fake", 0, policy))
        dirs.append(r.env.ep.dir)
    out = report(dirs)
    assert out["counts"] == {
        "noop": {"submitted fail": "1/1"},
        "oracle": {"submitted success": "1/1"},
    }
    assert {k: v["n"] for k, v in out["timings"].items()} == {
        "provision_s": 2,
        "setup_s": 2,
        "agent_s": 2,
        "collect_s": 2,
    }


def test_report_names_a_tool_the_environment_lacks(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        for name in ("open_terminal", "submit"):
            await r.env.step_async(CallToolAction(tool_name=name, arguments={}))

    run(go())
    out = report([r.env.ep.dir])["out_of_scope"]
    assert out["unknown_tool"] == {"open_terminal": 1} and out["tool_error"] == {}


def test_bom_report_writes_json_with_the_commit_and_golden(tmp_path, monkeypatch):
    fixture(tmp_path / "run")
    out = tmp_path / "run.json"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    main(["report", str(tmp_path / "run"), "-o", str(out)])
    assert json.loads(out.read_text())["golden"] == ""  # no golden built on this Mac
    marker = tmp_path / "BackOfficeMac/bom-golden.build"
    marker.parent.mkdir()
    marker.write_text("2\n")
    os.utime(marker, (T0, T0))
    main(["report", str(tmp_path / "run"), "-o", str(out)])
    r = json.loads(out.read_text())
    assert isinstance(r["commit"], str) and r["episodes"] == 4
    assert r["golden"] == "build 2 @ 2026-12-15T08:40:00+00:00"
