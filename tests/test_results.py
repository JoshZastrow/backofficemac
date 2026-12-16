"""Committed evidence is checkable (Evidence plan E5): every Episode in results/ re-judges to its
reward.json, and nothing in results/ leaks a home path, an email address or a key. With no episodes
committed both pass vacuously; the fixture tests below prove each check fails on bad data."""

import csv
import json
import os
import re
import shutil
import tempfile
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import pytest
from openenv.core.env_server.mcp_types import CallToolAction
from test_env import Rig, run

from backofficemac import tasks
from backofficemac.cli import run_episode
from backofficemac.episode import Episode
from backofficemac.grading import Baseline, Submission, judge
from backofficemac.report import report

RESULTS = Path(__file__).parents[1] / "results"
LEAKS = {
    "home path": r"/Users/",
    "email address": r"[\w.+-]+@(?![\w.-]+\.example\b)[\w-]+(?:\.[\w-]+)+",  # .example is reserved
    "API key": r"sk-ant",
}


def episodes(root: Path) -> list[Path]:
    return sorted(p.parent for p in root.rglob("reward.json"))


def regrade(d: Path) -> dict:
    """What reward.json must say, rebuilt from the folder's other files: the Submission recorded on
    `ended` and out.csv. The instance is not committed: it is made again from the task and seed on
    `episode_started`, and its digest must equal the one recorded there."""
    events = Episode(d).events()
    end = events[-1]
    assert end["kind"] == "ended", f"{d.name} has not ended"
    if end["data"]["reason"] == "masked":  # episode_started names the digest; a reset masked before it has only instance/
        meta = d / "instance/meta.json"
        digest = json.loads(meta.read_text())["digest"] if meta.is_file() else ""
        return {
            "masked": json.loads((d / "reward.json").read_text()).get("masked"),
            "digest": events[0]["data"]["digest"] if events[0]["kind"] == "episode_started" else digest,
        }
    start = events[0]["data"]
    with tempfile.TemporaryDirectory() as tmp:
        inst = Path(tmp) / "instance"
        tasks.make(start["task"], start["seed"], inst)
        digest = json.loads((inst / "meta.json").read_text())["digest"]
        assert digest == start["digest"], f"{d.name}: seed {start['seed']} makes another instance"
        task = tasks.TASKS[start["task"]]
        guest = inst / "guest"
        s = end["data"]["submission"]
        base = Baseline(
            {
                f.relative_to(guest).as_posix(): sha256(f.read_bytes()).hexdigest()
                for pattern in task.PROTECTED
                for f in sorted(guest.glob(pattern))
                if f.relative_to(guest).as_posix() in s["hashes"]  # PROTECTED grew after older episodes
            }
        )
        rows = None
        if s["alive"] and not s["error"]:
            with (d / "out.csv").open(newline="", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
        grade = judge(task, inst, base, Submission(rows=rows, **s))
    return json.loads(json.dumps({**asdict(grade), "digest": digest}))


def leaks(root: Path) -> list[str]:
    pats = dict(LEAKS)
    for name, value in os.environ.items():  # the value of any key or token on this host
        if name.endswith(("_API_KEY", "_TOKEN", "_SECRET")) and len(value) >= 12:
            pats[f"{name} value"] = re.escape(value)
    found = []
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        try:
            text = f.read_text()
        except UnicodeDecodeError:  # screenshots and PDFs
            continue
        found += [
            f"{f.relative_to(root)}: {name}"
            for name, p in pats.items()
            if re.search(p, text)
        ]
    return found


SUPERSEDED = {line.split()[0] for line in (RESULTS / "superseded.txt").read_text().splitlines()
              if line.strip() and not line.startswith("#")}


def test_every_committed_episode_rejudges_to_its_reward():
    """Except the ones results/superseded.txt names; the next test shows those really are stale."""
    for d in episodes(RESULTS):
        if d.name in SUPERSEDED:
            continue
        assert regrade(d) == json.loads((d / "reward.json").read_text()), d.name


def test_superseded_episodes_no_longer_match_their_seed():
    for d in episodes(RESULTS):
        if d.name in SUPERSEDED:
            with pytest.raises(AssertionError, match="makes another instance"):
                regrade(d)


# Runs from before results/ kept every Episode folder: their run.json counts Episodes that are not committed.
PARTIAL = {"2026-12-15-agent-sweep", "2026-12-15-fund-update-partial", "2026-12-15-invoice"}


def test_run_numbers_come_from_committed_episodes():
    """Every number in run.json, which analysis.md quotes, is what `uv run bom report results/<run>/`
    computes from the committed Episode folders alone. `commit` and `golden` name the machine at report
    time. For the PARTIAL runs only the agent numbers (model, calls, turns, cost, seconds) are checked."""
    for f in sorted(RESULTS.glob("*/run.json")):
        stored, eps = json.loads(f.read_text()), sorted(p.parent for p in f.parent.rglob("events.jsonl"))
        if not eps:
            continue
        again = report(eps)
        if f.parent.name in PARTIAL:
            assert stored["episodes"] > len(eps), f"{f.parent.name}: every Episode is committed now; drop it from PARTIAL"
            keys = ("models", "agent_cost_usd", "agents")
        else:
            keys = (set(stored) | set(again)) - {"commit", "golden"}
        assert {k: again.get(k) for k in keys} == {k: stored.get(k) for k in keys}, f.parent.name


def test_every_episode_after_the_first_runs_records_its_code_and_golden():
    """The code version and golden image are on `episode_started` since 2026-12-16; the PARTIAL runs came first."""
    for f in sorted(RESULTS.glob("*/*/events.jsonl")):
        started = json.loads(f.open().readline())
        assert started["kind"] == "episode_started", f
        if f.parents[1].name not in PARTIAL:
            assert started["data"].get("version") and started["data"].get("golden"), f


def test_results_leak_nothing():
    assert leaks(RESULTS) == []


def test_results_hold_no_answer_key_and_no_raw_client_stream():
    """instance/ holds answer.json, so regrade makes it again instead; an agent's transcript is
    committed reduced (transcript.jsonl), never client.jsonl with its pixels and local paths."""
    held = [p.relative_to(RESULTS).as_posix() for p in RESULTS.rglob("*")
            if p.name in ("instance", "answer.json", "client.jsonl")]
    assert held == []


def real_rig(tmp_path) -> Rig:
    r = Rig(tmp_path)
    r.env.tasks, r.env.make = tasks.TASKS, tasks.make
    return r


def test_regrade_matches_real_episodes_and_catches_edits(tmp_path):
    r = real_rig(tmp_path)
    run(run_episode(r.env, "invoice", 0, "oracle"))
    oracle = r.env.ep.dir

    async def tamper():
        await r.env.reset_async(task="invoice", seed=1)
        next((r.sb.dir / "Documents/Invoices").glob("*.pdf")).write_bytes(b"edited")
        await r.env.step_async(CallToolAction(tool_name="submit", arguments={}))

    run(tamper())
    tampered = r.env.ep.dir
    async def broken(golden, name):
        raise OSError("the VM service is down")

    r.env.provision = broken  # a host failure at reset: masked
    with pytest.raises(OSError):
        run(r.env.reset_async(task="invoice", seed=2))
    masked = r.env.ep.dir
    for d, label in ((oracle, "success"), (tampered, "tampered"), (masked, None)):
        stored = json.loads((d / "reward.json").read_text())
        assert stored.get("label") == label and regrade(d) == stored

    edited = tmp_path / "edited"
    shutil.copytree(oracle, edited)
    reward = json.loads((edited / "reward.json").read_text())
    (edited / "reward.json").write_text(json.dumps({**reward, "reward": 0.5}))
    assert regrade(edited) != json.loads((edited / "reward.json").read_text())
    (edited / "reward.json").write_text(json.dumps(reward))
    rows = (edited / "out.csv").read_text().splitlines()
    (edited / "out.csv").write_text("\n".join(rows[:-1]) + "\n")  # one row fewer
    assert regrade(edited)["reward"] < 1.0 and regrade(edited) != reward


def test_leak_scan_catches_each_kind(tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "am_secret_123")
    (tmp_path / "ok.md").write_text("reward 1.0 at commit df3cf87, from ir@fund.example\n")
    (tmp_path / "shot.png").write_bytes(b"\x89PNG\xff\xfe/Users/x")  # not text: skipped
    assert leaks(tmp_path) == []
    (tmp_path / "a.json").write_text('{"cwd": "/Users/someone/x"}')
    (tmp_path / "b.jsonl").write_text('{"to": "someone@example.com"}')
    (tmp_path / "c.txt").write_text("sk-ant-api03-abc")
    (tmp_path / "d.csv").write_text("key,am_secret_123\n")
    assert leaks(tmp_path) == [
        "a.json: home path",
        "b.jsonl: email address",
        "c.txt: API key",
        "d.csv: SOME_API_KEY value",
    ]
