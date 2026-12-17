"""records: read finished or running Episode folders for `bom view`, without writing to them.

find(paths) -> [folder]   every folder with an events.jsonl, at or under each path
load(folder) -> dict      what the viewer shows: header, actions (each paired with its result and its
                          before and after frames), end, reward, the exported table, the task and gaps
asset(folder, name)       the file to serve for name, or None: only shots/NNNN.png, and never a path
                          that leaves the folder

An action is one tool_call and the tool_result after it. Its before frame is the last full screen the
agent got back before it (a zoom returns a crop, not the screen); its after frame is its own result's
shot. A frame the log names but the folder no longer holds is "not retained"; a result with no shot has
no frame. Nothing is guessed from a nearby frame.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

SHOT = re.compile(r"shots/\d{4}\.png")
REWARD_KEYS = ("reward", "label", "checks", "digest", "masked")


def find(paths: list[Path]) -> list[Path]:
    found = set()
    for p in paths:
        p = Path(p).expanduser()
        if (p / "events.jsonl").is_file():
            found.add(p.resolve())
        found |= {f.parent.resolve() for f in p.glob("**/events.jsonl")}
    return sorted(found)


def lines(path: Path) -> tuple[list[dict], bool]:
    """The complete JSON lines of a JSONL file, and whether a half-written last line was left out."""
    if not path.is_file():
        return [], False
    out, partial = [], False
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                partial = True
    return out, partial


def asset(folder: Path, name: str) -> Path | None:
    if not SHOT.fullmatch(name):
        return None
    root, f = folder.resolve(), (folder / name).resolve()
    return f if f.is_relative_to(root) and f.is_file() else None


def actions(events: list[dict], folder: Path) -> list[dict]:
    t0 = events[0]["at"] if events else 0
    out, screen = [], "shots/0001.png"  # reset takes the first screenshot
    for e in events:
        d = e["data"]
        if e["kind"] == "tool_call":
            out.append(
                {
                    "n": len(out) + 1,
                    "seq": e["seq"],
                    "t": round(e["at"] - t0, 3),
                    "name": d["name"],
                    "args": d["args"],
                    "before": screen,
                    "after": None,
                    "ok": None,
                    "error": None,
                }
            )
        elif e["kind"] == "tool_result" and out and out[-1]["ok"] is None:
            a = out[-1]
            a.update(
                result_seq=e["seq"],
                ok=d.get("ok"),
                error=d.get("error"),
                after=d.get("shot"),
                result_t=round(e["at"] - t0, 3),
            )
            if a["after"] and a["name"] != "zoom":
                screen = a["after"]
    for a in out:
        a["crop"] = a["name"] == "zoom"
        for k in ("before", "after"):
            a[k + "_kept"] = bool(a[k] and asset(folder, a[k]))
    return out


def table(path: Path) -> dict | None:
    if not path.is_file():
        return None
    rows = list(csv.reader(path.read_text().splitlines()))
    return {"columns": rows[0] if rows else [], "rows": rows[1:]}


def locate(checks: list[dict], out: dict | None) -> dict:
    """Each check's exported row: the row whose first cell is the check's last word (the record's key,
    e.g. an invoice number), None when no row has it, "ambiguous" when several do."""
    if out is None:
        return {}
    keys = [r[0] if r else "" for r in out["rows"]]
    found = {}
    for c in checks:
        key = c.get("name", "").rsplit(" ", 1)[-1]
        hits = [i for i, k in enumerate(keys) if k == key]
        found[c.get("name", "")] = (
            hits[0] if len(hits) == 1 else ("ambiguous" if hits else None)
        )
    return found


def load(folder: Path) -> dict:
    folder = Path(folder)
    events, partial = lines(folder / "events.jsonl")
    head = next((e for e in events if e["kind"] == "episode_started"), None)
    end = next((e for e in events if e["kind"] == "ended"), None)
    reward = {}
    if (folder / "reward.json").is_file():
        try:
            reward = {
                k: v
                for k, v in json.loads((folder / "reward.json").read_text()).items()
                if k in REWARD_KEYS
            }
        except json.JSONDecodeError:
            partial = True
    out = table(folder / "out.csv")
    inst = folder / "instance"
    guest = inst / "guest"
    files = (
        sorted(
            str(p.relative_to(guest))
            for p in guest.rglob("*")
            if p.is_file()
            and not any(x.startswith(".") for x in p.relative_to(guest).parts)
        )
        if guest.is_dir()
        else []
    )
    model = next(
        (
            t.get("model")
            for t in lines(folder / "transcript.jsonl")[0]
            if t.get("kind") == "init"
        ),
        None,
    )
    acts = actions(events, folder)
    return {
        "name": folder.name,
        "header": head["data"] if head else {},
        "started_at": head["at"] if head else None,
        "actions": acts,
        "frames": sorted(
            p.relative_to(folder).as_posix()
            for p in (folder / "shots").glob("*.png")
            if asset(folder, p.relative_to(folder).as_posix())
        ),
        "end": {
            "reason": end["data"]["reason"],
            "at": end["at"],
            "error": end["data"].get("submission", {}).get("error", ""),
        }
        if end
        else None,
        "reward": reward,
        "output": out,
        "rows": locate(reward.get("checks", []), out),
        "task": {
            "instruction": (inst / "instruction.md").read_text()
            if (inst / "instruction.md").is_file()
            else None,
            "files": files,
            "retained": inst.is_dir(),
        },
        "model": model,
        "partial_line": partial,
    }
