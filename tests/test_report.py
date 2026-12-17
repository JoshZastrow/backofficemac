"""bom report: a pure fold from fixture Episode folders to counts, masked share and timings (E1)."""

import json
import os
from pathlib import Path

from openenv.core.env_server.mcp_types import CallToolAction
from test_env import Rig, run

from backofficemac.cli import main, run_episode
from backofficemac.report import CAUSED_BY, concurrency, pct, report, transcript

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
    (refused / "transcript.jsonl").write_text(json.dumps(  # as test_uat saves it, reduced by `transcript`
        {"kind": "call", "name": "zoom", "args": {}, "error": True,
         "result": "<tool_use_error>Error: No such tool available: mcp__backofficemac__zoom</tool_use_error>"}) + "\n")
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
        "caused_by": CAUSED_BY,
        "client_refused": {"zoom": 1},
        "unknown_tool": {"zoom": 1},
        "invalid_args": {},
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
        for name in ("open_terminal", "left_mouse_up", "submit"):  # up without down: bad arguments
            await r.env.step_async(CallToolAction(tool_name=name, arguments={}))

    run(go())
    out = report([r.env.ep.dir])["out_of_scope"]
    assert out["unknown_tool"] == {"open_terminal": 1} and out["tool_error"] == {}
    assert out["invalid_args"] == {"left_mouse_up": 1}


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


def test_transcript_keeps_text_calls_and_results_and_names_each_shot(tmp_path):
    """Claude Code's stream-json (as `claude -p --output-format stream-json --verbose` writes it) becomes
    text only: an image result names the shot the event log recorded for that call; a call the client
    refused, or the server refused before a task, takes no shot; thinking and pixels are dropped."""
    use = lambda i, name, **args: {"type": "tool_use", "id": f"t{i}", "name": f"mcp__backofficemac__{name}",
                                   "input": args}
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "AAAA" * 500}}
    source = {"type": "text", "text": "[Image: source: ~/.claude/projects/x/tool-results/blob.png]"}
    result = lambda i, content, **kw: {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": f"t{i}", "content": content, **kw}]}}
    said = lambda *blocks: {"type": "assistant", "message": {"content": list(blocks)}}
    zoom = "<tool_use_error>Error: No such tool available: mcp__backofficemac__zoom</tool_use_error>"
    lines = [
        {"type": "system", "subtype": "hook_started"},
        {"type": "system", "subtype": "init", "model": "claude-opus-5-5", "claude_code_version": "2.1.347",
         "cwd": "/private/var/x", "tools": ["mcp__backofficemac__key"]},
        said(use(0, "key", text="cmd+tab")),
        result(0, "No task is running: call start_task first.", is_error=True),
        said(use(1, "start_task", task="invoice", seed=0)),
        result(1, [{"type": "text", "text": "Episode invoice-0-x.\n\nReconcile."}, image, source]),
        said({"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "text", "text": "Open it."}),
        said(use(2, "double_click", coordinate=[10, 20]), use(3, "zoom", region=[0, 0, 9, 9])),
        result(2, [image, source]),
        result(3, zoom, is_error=True),
        said(use(4, "left_click", coordinate=[5, 5])),
        result(4, "Error calling tool 'left_click': env: delivery failed: not the app in front", is_error=True),
        said(use(5, "submit")),
        result(5, [{"type": "text", "text": "Episode invoice-0-x ended (submitted): reward 1.00, success."}]),
        {"type": "rate_limit_event"},
        {"type": "result", "subtype": "success", "is_error": False, "num_turns": 7, "duration_ms": 112075,
         "total_cost_usd": 0.5265673999999999, "result": "Done.", "usage": {"output_tokens": 3202}},
    ]
    events = [
        {"kind": "episode_started", "data": {}},
        {"kind": "tool_call", "data": {"name": "double_click"}},
        {"kind": "tool_result", "data": {"ok": True, "shot": "shots/0002.png"}},
        {"kind": "tool_call", "data": {"name": "left_click"}},
        {"kind": "tool_result", "data": {"ok": False, "error": "env: delivery failed"}},
        {"kind": "tool_call", "data": {"name": "submit"}},
        {"kind": "ended", "data": {"reason": "submitted"}},
    ]
    t = transcript(lines, events)
    assert t == [
        {"kind": "init", "model": "claude-opus-5-5", "client": "2.1.347"},
        {"kind": "call", "name": "key", "args": {"text": "cmd+tab"}, "error": True,
         "result": "No task is running: call start_task first."},
        {"kind": "call", "name": "start_task", "args": {"task": "invoice", "seed": 0},
         "result": "Episode invoice-0-x.\n\nReconcile. [image: shots/0001.png]"},
        {"kind": "text", "text": "Open it."},
        {"kind": "call", "name": "double_click", "args": {"coordinate": [10, 20]}, "result": "[image: shots/0002.png]"},
        {"kind": "call", "name": "zoom", "args": {"region": [0, 0, 9, 9]}, "result": zoom, "error": True},
        {"kind": "call", "name": "left_click", "args": {"coordinate": [5, 5]}, "error": True,
         "result": "Error calling tool 'left_click': env: delivery failed: not the app in front"},
        {"kind": "call", "name": "submit", "args": {},
         "result": "Episode invoice-0-x ended (submitted): reward 1.00, success."},
        {"kind": "end", "turns": 7, "cost_usd": 0.5266, "duration_s": 112.075, "error": False, "text": "Done."},
    ]

    d = episode(tmp_path, "agent", [started(None, 1, 1), *submitted(2, 1)],
                {"reward": 1.0, "label": "success", "checks": [], "digest": "d0"})
    (d / "transcript.jsonl").write_text("".join(json.dumps(r) + "\n" for r in t))
    r = report([d, episode(tmp_path, "oracle", [started("oracle", 1, 1), *submitted(2, 1)], FAIL)])
    assert r["models"] == {"claude-opus-5-5": 1} and r["agent_cost_usd"] == 0.5266
    assert r["agents"] == {"agent": {"model": "claude-opus-5-5", "calls": 5, "turns": 7, "cost_usd": 0.5266,
                                     "duration_s": 112.075, "agent_s": 2.0}}
    assert r["out_of_scope"]["client_refused"] == {"zoom": 1} and r["out_of_scope"]["transcripts"] == "1/2"


def test_each_out_of_scope_kind_names_who_caused_it():
    """The readout's labels are the ones records.mdx gives, so the docs and the code agree."""
    from pathlib import Path

    from backofficemac.report import CAUSED_BY, KINDS

    assert set(CAUSED_BY) == set(KINDS)
    page = (Path(__file__).parents[1] / "docs/manual/records.mdx").read_text()
    for kind in KINDS:
        assert f"| `{kind}` |" in page


def test_concurrency_counts_the_most_at_once_not_the_group_size():
    # two lanes, three episodes each: the overlaps chain into one group of 6, but never more than 2 run at once
    lanes = [(0, 10), (10, 20), (20, 30)], [(5, 15), (15, 25), (25, 35)]
    c = concurrency([s for lane in lanes for s in lane])
    assert c["max"] == 2 and c["groups"] == [{"n": 6, "span_s": 35}]


def test_bom_report_prints_a_summary_not_json(tmp_path, monkeypatch, capsys):
    """A person reads the printed summary; -o saves the same numbers as JSON."""
    fixture(tmp_path / "run")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    main(["report", str(tmp_path / "run")])
    shown = capsys.readouterr().out
    assert not shown.lstrip().startswith("{") and "\033[" not in shown  # no JSON, no colour when piped
    r = report(sorted(p.parent for p in (tmp_path / "run").rglob("events.jsonl")))
    assert f"{r['episodes']} episodes" in shown and "Results" in shown and "Timings (seconds)" in shown
    for policy, cells in r["counts"].items():
        for cell, k in cells.items():
            assert all(x in shown for x in (policy, *cell.split(" ", 1), k))
    out = tmp_path / "run.json"
    main(["report", str(tmp_path / "run"), "-o", str(out)])
    assert f"Saved the JSON summary to {out}" in capsys.readouterr().out
    assert json.loads(out.read_text())["episodes"] == r["episodes"]


def test_render_shows_every_section_of_a_real_run():
    """The archived invoice_hard agent run: every number a reader needs, as run.json has it."""
    from backofficemac.report import render

    r = json.loads((Path(__file__).parents[1] / "results/2026-12-16-invoice-hard-agents/run.json").read_text())
    text = render(r)
    for s in ("9 episodes", "2/9", "6/9", "0.095", "0.233", "2 of 9 (22%)", "fix missing INV-8364",
              "16.3 episodes per hour", "$6.09 (known for 7 of 9)", "Versions  mixed", "max_steps 100, deadline_s 1200"):
        assert s in text, s
    assert "\033[" in render(r, color=True)
