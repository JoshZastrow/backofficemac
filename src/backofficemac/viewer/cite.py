"""Check a written finding against the Episode it cites (bom.citations/1). Pure apart from reading files.

A report is <run>/reports/<name>.md with markers [1], [2], ... and <name>.citations.json beside it. Each
citation is Verified (identity and every test agree), Changed (a readable source contradicts it) or
Unavailable (a source is missing, unreadable, ambiguous or unsafe). Identity comes before content: a
different digest is Changed, a missing one Unavailable. A matching image hash proves the file, not what
the image shows; a person still reads it."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path

from . import records

SCHEMA = "bom.citations/1"
SAFE = re.compile(r"shots/\d{4}\.png")


def find(run_dirs) -> list[Path]:
    """The reports (markdown with a citation index beside it) of these run folders."""
    return sorted(
        m
        for d in run_dirs
        for m in Path(d).glob("reports/*.md")
        if m.with_suffix(".citations.json").is_file()
    )


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(md: Path) -> dict:
    """{title, markdown, episode, run, errors, citations: [{id, kind, status, reason, target}], totals}."""
    md = Path(md)
    text = md.read_text()
    out = {
        "title": next(
            (ln.lstrip("# ") for ln in text.splitlines() if ln.startswith("# ")),
            md.stem,
        ),
        "markdown": text,
        "run": md.parent.parent.name,
        "episode": None,
        "errors": [],
        "citations": [],
    }
    try:
        idx = json.loads(md.with_suffix(".citations.json").read_text())
    except (OSError, ValueError):
        out["errors"].append("the citation index is missing or unreadable")
        return {**out, "totals": {}}
    cites = idx.get("citations") or []
    ids = [str(c.get("id")) for c in cites]
    markers = Counter(re.findall(r"\[(\d+)\]", text))
    if idx.get("schema") != SCHEMA:
        out["errors"].append(f"the index schema is {idx.get('schema')!r}, not {SCHEMA}")
    out["errors"] += [
        f"citation {i} is listed more than once"
        for i, n in Counter(ids).items()
        if n > 1
    ]
    out["errors"] += [
        f"marker [{i}] appears {markers[i]} times"
        if markers[i]
        else f"citation {i} has no marker"
        for i in ids
        if markers[i] != 1
    ]
    out["errors"] += [f"marker [{m}] has no citation" for m in markers if m not in ids]
    name = str(idx.get("episode") or "")
    out["episode"] = name
    folder = md.parent.parent / name
    if idx.get("run") != out["run"]:
        out["errors"].append(
            f"the index names run {idx.get('run')!r}, but the report is in {out['run']!r}"
        )
    for c in cites:
        status, reason, target = check(c, folder, name, idx.get("digest"))
        out["citations"].append(
            {
                "id": str(c.get("id")),
                "kind": c.get("kind"),
                "status": status,
                "reason": reason,
                "target": target,
            }
        )
    out["totals"] = dict(Counter(c["status"] for c in out["citations"]))
    return out


def check(
    c: dict, folder: Path, name: str, digest: str | None
) -> tuple[str, str, dict | None]:
    """One citation's (status, reason, target). The target says where the evidence is shown."""
    if (
        not name
        or "/" in name
        or name.startswith(".")
        or not (folder / "events.jsonl").is_file()
    ):
        return "Unavailable", f"no Episode folder {name!r} in this run", None
    events, _, bad = records.read(folder / "events.jsonl")
    head = next((e["data"] for e in events if e["kind"] == "episode_started"), {})
    if not digest or not head.get("digest"):
        return (
            "Unavailable",
            "a task digest is missing, so the Episode's identity is unknown",
            None,
        )
    if head["digest"] != digest:
        return (
            "Changed",
            f"the Episode's task digest is {head['digest'][:12]}, not {digest[:12]}",
            None,
        )
    seq = {e["seq"]: e for e in events}
    calls = [e["seq"] for e in events if e["kind"] == "tool_call"]
    kind = c.get("kind")
    if kind == "call":
        e = seq.get(c.get("seq"))
        if e is None:
            return (
                "Unavailable",
                f"no event {c.get('seq')}" + (f" (line {bad} is bad)" if bad else ""),
                None,
            )
        target = {
            "episode": name,
            "view": "Replay",
            "n": calls.index(e["seq"]) + 1 if e["seq"] in calls else None,
            "side": "Before",
        }
        if e["kind"] != "tool_call" or e["data"].get("name") != c.get("name"):
            return (
                "Changed",
                f"event {e['seq']} is {e['kind']} {e['data'].get('name')!r}, not a {c.get('name')!r} call",
                target,
            )
        value = e
        for part in str(c.get("field", "")).split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value is None or str(c.get("contains")) not in str(value):
            return (
                "Changed",
                f"{c.get('field')} does not contain {c.get('contains')!r}",
                target,
            )
        return (
            "Verified",
            f"call {target['n']} ({c['name']}) contains {c['contains']!r}",
            target,
        )
    if kind == "frame":
        shot, e = str(c.get("shot")), seq.get(c.get("seq"))
        if not SAFE.fullmatch(shot):
            return "Unavailable", f"{shot!r} is not a frame path", None
        target = {  # a result answers the call before it
            "episode": name,
            "view": "Replay",
            "n": sum(s < (c.get("seq") or 0) for s in calls),
            "side": "After",
        }
        if e is None or e["kind"] != "tool_result":
            return "Unavailable", f"no result event {c.get('seq')}", None
        if e["data"].get("shot") != shot:
            return (
                "Changed",
                f"event {e['seq']} returned {e['data'].get('shot')!r}, not {shot}",
                target,
            )
        if not (folder / shot).is_file():
            return "Unavailable", f"{shot} is not retained in this folder", target
        if sha(folder / shot) != c.get("sha256"):
            return (
                "Changed",
                f"{shot} has different bytes than when it was cited",
                target,
            )
        return (
            "Verified",
            f"{shot} is the frame returned by action {target['n']}; read it to confirm what it shows",
            target,
        )
    if kind == "export":
        f, target = (
            folder / "out.csv",
            {"episode": name, "view": "Output", "n": None, "side": None},
        )
        if not f.is_file():
            return "Unavailable", "the Episode has no exported table (out.csv)", target
        if sha(f) != c.get("sha256"):
            return (
                "Changed",
                "out.csv has different bytes than when it was cited",
                target,
            )
        try:
            rows = list(csv.reader(io.StringIO(f.read_text())))
        except (UnicodeDecodeError, csv.Error):
            return "Unavailable", "out.csv cannot be read", target
        cols = [
            i for i, h in enumerate(rows[0] if rows else []) if h == c.get("column")
        ]
        if len(cols) != 1:
            return (
                "Unavailable",
                f"out.csv has {len(cols)} columns named {c.get('column')!r}",
                target,
            )
        hits = sum(r[cols[0]] == c.get("value") for r in rows[1:] if len(r) > cols[0])
        want_absent = c.get("predicate") == "absent"
        if (hits == 0) == want_absent:
            return (
                "Verified",
                f"{c.get('value')} is {'absent from' if want_absent else 'in'} {c.get('column')} "
                f"({len(rows) - 1} rows)",
                target,
            )
        return (
            "Changed",
            f"{c.get('value')} appears {hits} times in {c.get('column')}",
            target,
        )
    if kind == "check":
        target = {
            "episode": name,
            "view": "Checks",
            "n": None,
            "side": None,
            "check": c.get("name"),
        }
        try:
            grade = json.loads((folder / "reward.json").read_text())
        except (OSError, ValueError):
            return (
                "Unavailable",
                "the Episode has no readable grade (reward.json)",
                target,
            )
        if grade.get("digest") and grade["digest"] != digest:
            return "Changed", "the grade belongs to different task inputs", target
        found = [x for x in grade.get("checks", []) if x.get("name") == c.get("name")]
        if len(found) != 1:
            return (
                ("Changed", f"the grade has no check {c.get('name')!r}", target)
                if not found
                else (
                    "Unavailable",
                    f"the grade has {len(found)} checks named {c.get('name')!r}",
                    target,
                )
            )
        x = found[0]
        if (x["ok"], x.get("detail")) != (c.get("ok"), c.get("detail")):
            return (
                "Changed",
                f"the check is now ok={x['ok']}, {x.get('detail')!r}",
                target,
            )
        if "reward" in c and grade.get("reward") != c["reward"]:
            return "Changed", f"the reward is now {grade.get('reward')}", target
        return (
            "Verified",
            f"{x['name']}: {'pass' if x['ok'] else 'fail'}, {x.get('detail')!r}; reward {grade.get('reward')}",
            target,
        )
    return "Unavailable", f"unknown citation kind {kind!r}", None
