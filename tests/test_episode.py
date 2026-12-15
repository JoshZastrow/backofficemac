"""The Episode log refuses bad events, and state() is a pure fold over it."""

import json

import pytest

from backofficemac.episode import Episode, State, state

STARTED = {
    "task": "invoice",
    "seed": 0,
    "digest": "d",
    "vm": "bom-x",
    "deadline": 99.0,
    "max_steps": 5,
}


def test_refuses_unknown_kind(tmp_path):
    with pytest.raises(ValueError, match="unknown event kind"):
        Episode(tmp_path / "e").event("teleport", where="mars")


def test_refuses_missing_data(tmp_path):
    with pytest.raises(ValueError, match="needs"):
        Episode(tmp_path / "e").event("tool_call", name="left_click")


def test_refuses_unknown_end_reason(tmp_path):
    with pytest.raises(ValueError, match="end reason"):
        Episode(tmp_path / "e").event("ended", reason="bored")


def test_refuses_anything_after_ended(tmp_path):
    ep = Episode(tmp_path / "e")
    ep.event("ended", reason="masked")
    with pytest.raises(ValueError, match="has ended"):
        ep.event("tool_call", name="screenshot", args={})


def test_lines_and_fold(tmp_path):
    ep = Episode(tmp_path / "e")
    assert state(ep.events()) == State() and not ep.dir.exists()
    ep.event("episode_started", **STARTED)
    for _ in range(2):
        ep.event("tool_call", name="screenshot", args={})
        ep.event("tool_result", ok=True, shot=ep.shot(b"png"))
    ep.event("ended", reason="submitted")
    lines = [json.loads(x) for x in (ep.dir / "events.jsonl").read_text().splitlines()]
    assert [x["seq"] for x in lines] == list(range(6))
    assert {x["schema"] for x in lines} == {"bom.event/1"}
    assert set(lines[0]) == {"schema", "seq", "at", "kind", "data"}
    assert lines[4]["data"]["shot"] == "shots/0002.png"
    assert state(ep.events()) == State(
        steps=2, deadline=99.0, max_steps=5, ended="submitted", digest="d"
    )


def test_reward_file(tmp_path):
    ep = Episode(tmp_path / "e")
    ep.reward({"masked": "lume down", "digest": ""})
    assert json.loads((ep.dir / "reward.json").read_text())["masked"] == "lume down"
