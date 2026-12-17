"""Gate 4, Follow live: an Episode folder read while it is being written. Each step writes files the way an
Episode does and checks what the viewer reads: never a half-written record, never a pending grade as 0."""

import json
import shutil
from pathlib import Path

from backofficemac.viewer import records, runs

SRC = Path(__file__).parents[1] / "results/2026-12-16-invoice-hard-agents/invoice_hard-1-89452f33"


def test_an_episode_read_step_by_step_while_it_is_written(tmp_path):
    ep_dir = tmp_path / "invoice_hard-1-live"
    ep_dir.mkdir()
    shutil.copytree(SRC / "shots", ep_dir / "shots")
    lines = (SRC / "events.jsonl").read_bytes().splitlines(keepends=True)
    head = [i for i, ln in enumerate(lines) if json.loads(ln)["kind"] == "tool_result"][3]  # through result 4
    log = ep_dir / "events.jsonl"

    def write(data: bytes):
        with log.open("ab") as f:
            f.write(data)

    def read():
        ep = records.load(ep_dir)
        return ep, records.phase(ep)

    assert json.loads(lines[head - 1])["kind"] == "tool_call"  # call 4, just before result 4
    write(b"".join(lines[: head - 1]))  # everything before call 4
    sig = runs.signature(ep_dir)
    ep, phase = read()
    assert phase == "open" and not ep["partial_line"]
    n = len(ep["actions"])

    call = lines[head - 1]
    write(call[:25])  # a half-written line: left for later, nothing lost
    assert runs.signature(ep_dir) != sig
    ep, phase = read()
    assert phase == "open" and ep["partial_line"] and len(ep["actions"]) == n

    write(call[25:] + lines[head])  # the rest of the call, and its result
    ep, phase = read()
    assert phase == "open" and not ep["partial_line"] and ep["actions"][-1]["ok"] is True

    end = json.dumps({"seq": 999, "at": json.loads(lines[head])["at"] + 1, "kind": "ended",
                      "data": {"reason": "submitted", "collect_s": 1.5}}).encode() + b"\n"
    write(end)
    ep, phase = read()
    assert phase == "grade pending" and ep["end"]["collect_s"] == 1.5

    grade = (SRC / "reward.json").read_text()
    (ep_dir / "reward.json").write_text(grade[:30])  # half-written grade: pending, never 0
    ep, phase = read()
    assert phase == "grade pending" and ep["reward"].get("reward") is None

    (ep_dir / "reward.json").write_text(grade)
    ep, phase = read()
    assert phase == "complete" and ep["reward"]["reward"] == json.loads(grade)["reward"]


def test_a_split_character_waits_and_a_bad_complete_line_is_a_source_error(tmp_path):
    f = tmp_path / "events.jsonl"
    rec = json.dumps({"kind": "text", "text": "Café"}, ensure_ascii=False).encode()
    cut = rec.index("é".encode()) + 1  # inside the two bytes of é
    f.write_bytes(b'{"kind": "a"}\n' + rec[:cut])
    assert records.read(f) == ([{"kind": "a"}], True, None)
    f.write_bytes(b'{"kind": "a"}\n' + rec + b"\n")
    assert records.read(f)[0][-1]["text"] == "Café"
    f.write_bytes(b'{"kind": "a"}\nnot json\n{"kind": "b"}\n')
    assert records.read(f) == ([{"kind": "a"}], False, 2)
    f.write_bytes(b'{"kind": "a"}')  # whole but not yet ended by a newline
    assert records.read(f) == ([{"kind": "a"}], False, None)


def test_a_grade_for_other_inputs_is_a_source_error_and_an_early_grade_waits_for_the_end(tmp_path):
    ep = records.load(SRC)
    assert records.phase(ep) == "complete"
    assert records.phase({**ep, "reward": {**ep["reward"], "digest": "0" * 64}}) == "source error"
    assert records.phase({**ep, "end": None}) == "open"  # a grade that arrived before `ended`
    assert records.phase({**ep, "bad_line": 7}) == "source error"


def test_transcript_calls_link_to_actions_only_through_one_matching_frame():
    ep = records.load(SRC)
    t = records.transcript(SRC, ep)
    calls = [x for x in t if x["kind"] == "call"]
    linked = [x for x in calls if x["n"] is not None]
    assert linked and all(ep["actions"][x["n"] - 1]["name"] == x["name"] for x in linked)
    assert len({x["n"] for x in linked}) == len(linked)  # never two calls on one action
    assert records.transcript(SRC / "shots", ep) is None  # no transcript.jsonl: unavailable


def test_the_timeline_has_every_call_result_and_the_end():
    ep = records.load(SRC)
    pts, backwards = records.timeline(ep)
    kinds = [p["kind"] for p in pts]
    assert kinds.count("call") == len(ep["actions"]) and kinds[-2:] == ["collect", "end"] and not backwards
    assert all(p["n"] <= len(ep["actions"]) for p in pts)
