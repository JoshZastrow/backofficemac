"""bom view: the reader pairs actions with frames without guessing, serves only what it may, and never
writes to an Episode folder."""

import hashlib
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from backofficemac.viewer import records, server

SEED1 = (
    Path(__file__).parents[1]
    / "results/2026-12-16-invoice-hard-agents/invoice_hard-1-89452f33"
)
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16


def write(
    folder: Path, events: list[dict], reward=None, shots=(), csv=None, tail=""
) -> Path:
    folder.mkdir(parents=True)
    rows = [
        {"schema": "bom.event/1", "seq": i, "at": 100.0 + i, **e}
        for i, e in enumerate(events)
    ]
    (folder / "events.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows) + tail
    )
    (folder / "shots").mkdir()
    for s in shots:
        (folder / "shots" / s).write_bytes(PNG)
    if reward is not None:
        (folder / "reward.json").write_text(json.dumps(reward))
    if csv is not None:
        (folder / "out.csv").write_text(csv)
    return folder


def start(**kw):
    return {
        "kind": "episode_started",
        "data": {
            "task": "invoice",
            "seed": 0,
            "digest": "d",
            "vm": "v",
            "deadline": 0,
            "max_steps": 10,
            **kw,
        },
    }


def call(name, **args):
    return {"kind": "tool_call", "data": {"name": name, "args": args}}


def result(shot=None, ok=True, **kw):
    return {
        "kind": "tool_result",
        "data": {"ok": ok, **({"shot": shot} if shot else {}), **kw},
    }


def digests(folder: Path) -> dict:
    return {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file()
    }


def test_seed1_pairs_every_action_and_names_its_gaps():
    before = digests(SEED1)
    e = records.load(SEED1)
    assert len(e["actions"]) == 100
    assert e["frames"] == [
        "shots/0001.png",
        "shots/0034.png",
        "shots/0067.png",
        "shots/0100.png",
    ]
    a24 = e["actions"][23]  # failed: no frame returned
    assert (a24["seq"], a24["ok"], a24["after"]) == (47, False, None)
    a100 = e["actions"][99]
    assert (a100["seq"], a100["result_seq"], a100["after"], a100["after_kept"]) == (
        199,
        200,
        "shots/0100.png",
        True,
    )
    assert "INV-8364" in a100["args"]["text"]
    assert (a100["before"], a100["before_kept"]) == (
        "shots/0099.png",
        False,
    )  # named, not retained
    assert e["reward"]["label"] == "partial" and e["end"]["reason"] == "max_steps"
    assert e["evidence"]["fix missing INV-8364"] == {"key": "INV-8364", "start": None, "out": None, "docs": []}
    assert e["task"] == {"instruction": None, "files": [], "start": None}  # trimmed: no instance/
    assert e["sources"]["inputs_from"] == "not retained"
    assert e["model"] == "claude-opus-5-5"
    assert digests(SEED1) == before  # read-only


def test_before_frame_skips_errors_and_zoom_crops(tmp_path):
    f = write(
        tmp_path / "ep",
        [
            start(),
            call("left_click", coordinate=[1, 2]),
            result("shots/0002.png"),
            call("zoom", region=[0, 0, 10, 10]),
            result("shots/0003.png"),
            call("key", text="a"),
            result(ok=False, error="boom"),
            call("left_click", coordinate=[3, 4]),
            result("shots/0004.png"),
            call("submit"),
            {"kind": "ended", "data": {"reason": "submitted"}},
        ],
        shots=["0001.png", "0002.png", "0003.png"],
    )
    a = records.load(f)["actions"]
    assert [x["before"] for x in a] == [
        "shots/0001.png",
        "shots/0002.png",
        "shots/0002.png",
        "shots/0002.png",
        "shots/0004.png",
    ]
    assert a[1]["crop"] and a[1]["after"] == "shots/0003.png"
    assert (a[2]["after"], a[2]["error"]) == (None, "boom")
    assert (a[3]["after"], a[3]["after_kept"]) == (
        "shots/0004.png",
        False,
    )  # frame not retained
    assert (
        a[4]["name"] == "submit" and a[4]["ok"] is None
    )  # submit goes straight to ended


def test_half_written_last_line_is_skipped_and_flagged(tmp_path):
    f = write(tmp_path / "ep", [start(), call("screenshot")], tail='{"schema": "bom.ev')
    e = records.load(f)
    assert e["partial_line"] and len(e["actions"]) == 1 and e["end"] is None


def test_each_check_gets_its_starting_row_exported_row_and_documents(tmp_path):
    out = "Invoice #,Vendor\nINV-1,A\nINV-2,B\nINV-2,C\n"
    checks = [{"name": "fix vendor INV-1", "ok": True}, {"name": "fix missing INV-9", "ok": False},
              {"name": "fix amount INV-2", "ok": False}, {"name": "Q3 Bluewater Fund II", "ok": False}]
    f = write(tmp_path / "ep", [start()], reward={"reward": 0.5, "label": "partial", "checks": checks}, csv=out)
    guest = f / "instance" / "guest" / "Documents"
    (guest / "Invoices").mkdir(parents=True)
    (guest / "Ledger.csv").write_text("Invoice #,Vendor\nINV-1,Z\nINV-2,B\nBluewater Fund II,x\n")
    for doc in ("Invoices/INV-1.pdf", "Invoices/INV-9.pdf", "Invoices/CN-7.pdf", "01 Bluewater Fund II - Q3.txt"):
        (guest / doc).write_text("x")
    e = records.load(f)
    files = e["task"]["files"]
    assert e["task"]["start"]["file"] == "Documents/Ledger.csv"
    assert e["evidence"] == {
        "fix vendor INV-1": {"key": "INV-1", "start": 0, "out": 0, "docs": [files.index("Documents/Invoices/INV-1.pdf")]},
        "fix missing INV-9": {"key": "INV-9", "start": None, "out": None, "docs": [files.index("Documents/Invoices/INV-9.pdf")]},
        "fix amount INV-2": {"key": "INV-2", "start": 1, "out": "ambiguous", "docs": []},
        "Q3 Bluewater Fund II": {"key": "Bluewater Fund II", "start": 2, "out": None,
                                 "docs": [files.index("Documents/01 Bluewater Fund II - Q3.txt")]},
    }


def test_a_trimmed_copy_reads_frames_and_inputs_from_its_full_record(tmp_path):
    events = [start(), call("left_click", coordinate=[1, 2]), result("shots/0002.png")]
    trimmed = write(tmp_path / "results" / "ep", events, shots=["0001.png"])
    full = write(tmp_path / "runs" / "ep", events, shots=["0001.png", "0002.png"])
    (full / "instance" / "guest").mkdir(parents=True)
    (full / "instance" / "instruction.md").write_text("Do it.")
    src = records.sources(trimmed, tmp_path / "runs")
    assert (src["frames_from"], src["inputs_from"]) == ("local", "local")
    e = records.load(trimmed, src)
    assert e["frames"] == ["shots/0001.png", "shots/0002.png"] and e["actions"][0]["after_kept"]
    assert e["task"]["instruction"] == "Do it."
    (full / "events.jsonl").write_text((full / "events.jsonl").read_text() + "\n")  # not the same Episode
    assert records.sources(trimmed, tmp_path / "runs")["frames_from"] == "here"


def test_inputs_are_made_again_only_when_the_digest_matches(tmp_path):
    src = records.sources(SEED1, None, tmp_path / "cache")
    assert src["inputs_from"] == "regenerated"
    e = records.load(SEED1, src)
    assert e["task"]["instruction"].startswith("Reconcile the ledger")
    assert "Documents/Invoices/INV-8364.pdf" in e["task"]["files"]
    assert e["evidence"]["fix missing INV-8364"]["docs"] == [e["task"]["files"].index("Documents/Invoices/INV-8364.pdf")]
    assert e["task"]["start"]["rows"]  # the ledger the agent started from
    assert '"expected"' not in json.dumps(e) and "answer" not in json.dumps(e["task"])
    fake = write(tmp_path / "fake", [start(task="invoice", seed=0, digest="not-this")])
    assert "digest differs" in records.sources(fake, None, tmp_path / "cache")["inputs_from"]


def test_answer_keys_are_never_read_and_guest_files_are_listed_by_name(tmp_path):
    f = write(tmp_path / "ep", [start()])
    (f / "instance" / "guest" / "Documents").mkdir(parents=True)
    (f / "instance" / "guest" / "Documents" / "Ledger.csv").write_text("x")
    (f / "instance" / "guest" / ".DS_Store").write_text("x")
    (f / "instance" / "answer.json").write_text('{"secret": "KEY-123"}')
    (f / "instance" / "instruction.md").write_text("Do the task.")
    (f / "oracle.csv").write_text("KEY-123")
    (f / "reward.json").write_text(
        json.dumps({"reward": 1, "label": "success", "checks": [], "extra": "KEY-123"})
    )
    e = records.load(f)
    assert (e["task"]["instruction"], e["task"]["files"]) == ("Do the task.", ["Documents/Ledger.csv"])
    assert "KEY-123" not in json.dumps(e)
    src = records.sources(f)
    assert records.document(src, 0) == (f / "instance/guest/Documents/Ledger.csv").resolve()
    assert records.document(src, 1) is None and records.document(src, -1) is None


def test_asset_allows_only_shots_inside_the_folder(tmp_path):
    f = write(tmp_path / "ep", [start()], shots=["0001.png"])
    (tmp_path / "secret.png").write_bytes(PNG)
    (f / "shots" / "0002.png").symlink_to(tmp_path / "secret.png")
    assert records.asset(f, "shots/0001.png") == (f / "shots/0001.png").resolve()
    for bad in (
        "shots/0002.png",
        "../secret.png",
        "shots/../../secret.png",
        "instance/answer.json",
        "reward.json",
        "shots/.0001.png",
        "/etc/passwd",
    ):
        assert records.asset(f, bad) is None, bad


@pytest.fixture
def site(tmp_path):
    f = write(
        tmp_path / "ep",
        [
            start(),
            call("type", text="<script>alert(1)</script>"),
            result("shots/0002.png"),
        ],
        shots=["0001.png", "0002.png"],
    )
    (f / "instance" / "guest" / "Documents").mkdir(parents=True)
    (f / "instance" / "guest" / "Documents" / "INV-1.pdf").write_bytes(b"%PDF-1.4")
    (f / "instance" / "guest" / "Documents" / "note.html").write_text("<script>alert(1)</script>")
    (f / "instance" / "answer.json").write_text("{}")
    httpd = server.make([f.resolve()], cache=tmp_path / "cache")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", server.ident(f.resolve())
    httpd.shutdown()


def get(url, host=None):
    req = urllib.request.Request(url, headers={"Host": host} if host else {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_server_serves_episode_frames_and_static_files_only(site):
    base, eid = site
    status, body = get(f"{base}/api/episode/{eid}")
    assert (
        status == 200
        and json.loads(body)["actions"][0]["args"]["text"]
        == "<script>alert(1)</script>"
    )
    assert get(f"{base}/api/frame/{eid}/0002")[1] == PNG
    assert get(f"{base}/")[0] == 200 and get(f"{base}/static/app.js")[0] == 200
    assert len(json.loads(get(f"{base}/api/episodes")[1])) == 1
    assert get(f"{base}/api/doc/{eid}/0") == (200, b"%PDF-1.4")
    with urllib.request.urlopen(f"{base}/api/doc/{eid}/1") as r:  # never served as a page
        assert r.headers["Content-Type"].startswith("text/plain")
    for path in (
        f"/api/doc/{eid}/2",
        f"/api/doc/{eid}/-1",
        f"/api/doc/{eid}/..%2F..%2Fanswer.json",
        f"/api/frame/{eid}/..%2Finstance%2Fanswer",
        f"/api/frame/{eid}/0009",
        "/api/episode/nope",
        "/static/../records.py",
        "/static/records.py",
    ):
        assert get(base + path)[0] == 404, path


def test_server_refuses_other_hosts(site):
    base, eid = site
    assert get(f"{base}/api/episode/{eid}", host="evil.example")[0] == 403
