"""Gate 4: two Episodes of one instance, where they first differ, and pairs that are refused."""

import subprocess
import sys
from pathlib import Path

from backofficemac.viewer import compare, records

RUN = Path(__file__).parents[1] / "results/2026-12-16-invoice-hard-agents"


def ep(actions, end=True, **header):
    acts = [{"name": n, "args": a} for n, a in actions]
    return {"name": "e", "started_at": 0, "header": header, "actions": acts, "end": {"reason": "x"} if end else None}


def test_actions_match_on_tool_and_arguments_with_keys_sorted_at_every_level():
    a = ep([("click", {"x": 1, "y": {"b": 1, "a": 2}}), ("type", {"text": "A"})])
    b = ep([("click", {"y": {"a": 2, "b": 1}, "x": 1}), ("type", {"text": "B"})])
    assert compare.first_action(a, b) == 2
    assert compare.first_action(a, ep([("click", {"x": 2, "y": {}})])) == 1
    assert compare.first_action(a, a) is None


def test_uneven_lengths_wait_for_an_open_episode_and_name_the_first_extra_action():
    long = ep([("wait", {}), ("submit", {})])
    assert compare.first_action(ep([("wait", {})]), long) == 2
    assert compare.first_action(ep([("wait", {})], end=False), long) is None
    assert compare.first_action(long, ep([("wait", {})], end=False)) is None


def test_checks_tell_missing_failed_and_repeated_apart():
    ok = lambda n, o=True, d="": {"name": n, "ok": o, "detail": d}  # noqa: E731
    ra = {"checks": [ok("a"), ok("b", False, "row missing"), ok("c"), ok("d")]}
    rb = {"checks": [ok("a"), ok("b", False, "wrong total"), ok("d"), ok("d"), ok("e")]}
    rows = {r["name"]: r for r in compare.checks(ra, rb)}
    assert [n for n, r in rows.items() if r["differ"]] == ["b", "c", "d", "e"]
    assert rows["c"]["b"] is None and rows["d"]["b"] == "ambiguous" and rows["e"]["a"] is None
    assert compare.first_check(ra, rb) == "b"
    assert compare.checks(ra, {}) == [] and compare.first_check(ra, ra) is None


def test_the_seed_1_pair_differs_from_action_1_and_on_two_checks():
    a, b = records.load(RUN / "invoice_hard-1-89452f33"), records.load(RUN / "invoice_hard-1-cb2fcea1")
    assert compare.pair(a, b) is None
    assert compare.first_action(a, b) == 1
    assert compare.first_check(a["reward"], b["reward"]) == "fix credit INV-5179"
    assert sum(r["differ"] for r in compare.checks(a["reward"], b["reward"])) == 2


def test_pairs_that_cannot_be_compared_say_why():
    a, c = records.load(RUN / "invoice_hard-1-89452f33"), records.load(RUN / "invoice_hard-2-4ea9320f")
    assert "different task inputs" in compare.pair(a, c)
    assert compare.pair(a, a) == "the same Episode twice"
    assert "no task digest" in compare.pair(a, {**c, "header": {}})
    assert compare.mixed(a, {**a, "header": {**a["header"], "build": "other"}}) == ["build"]


def test_bom_view_refuses_two_episodes_of_different_inputs_with_exit_code_2():
    out = subprocess.run([sys.executable, "-m", "backofficemac.cli", "view", str(RUN / "invoice_hard-1-89452f33"),
                          str(RUN / "invoice_hard-2-4ea9320f"), "--no-open"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 2 and "cannot compare: different task inputs" in out.stderr
