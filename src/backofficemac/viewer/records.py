"""records: read finished or running Episode folders for `bom view`, without writing to them.

find(paths) -> [folder]        every folder with an events.jsonl, at or under each path
sources(folder, runs, cache)   where its frames and task inputs come from (see below)
load(folder, src) -> dict      what the viewer shows: header, actions (each paired with its result and its
                               before and after frames), end, reward, the exported table, the task inputs,
                               and for each check its key, its starting row, its exported row and documents
asset(root, name)              a shot to serve (shots/NNNN.png under root), or None
document(src, i)               task input file i (a path under instance/guest/), or None

An action is one tool_call and the tool_result after it. Its before frame is the last full screen the
agent got back before it (a zoom returns a crop, not the screen); its after frame is its own result's
shot. A frame the log names but no folder holds is "not retained"; a result with no shot has no frame.
Nothing is guessed from a nearby frame.

A copy in results/ is trimmed: a few frames and no instance/. When the runs folder holds the same
Episode (byte-identical events.jsonl), frames and inputs come from there. Otherwise the inputs are made
again from the task and seed, and used only if their digest is the one the Episode logged. The answer key
(instance/answer.json) is never read: only instruction.md and the files under instance/guest/.
"""

from __future__ import annotations

import csv
import json
import re
import threading
from pathlib import Path

MAKING = threading.Lock()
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


def header(folder: Path) -> dict:
    events, _ = lines(folder / "events.jsonl")
    return next((e["data"] for e in events if e["kind"] == "episode_started"), {})


def shots(folder: Path) -> int:
    return len(list((folder / "shots").glob("*.png")))


def sources(folder: Path, runs: Path | None = None, cache: Path | None = None) -> dict:
    """frames: the folder to read shots from. inputs: a task instance folder (instruction.md, guest/), or
    None. frames_from / inputs_from say which: "here", "local" (the runs folder's copy of this Episode),
    "regenerated" (made again from task and seed, digest checked) or why there are none."""
    folder = folder.resolve()
    twin = (Path(runs).expanduser().resolve() / folder.name) if runs else None
    if not (
        twin
        and twin != folder
        and (twin / "events.jsonl").is_file()
        and (twin / "events.jsonl").read_bytes()
        == (folder / "events.jsonl").read_bytes()
    ):
        twin = None
    src = {
        "frames": folder,
        "frames_from": "here",
        "inputs": None,
        "inputs_from": "not retained",
        "twin": None,
    }
    if twin and shots(twin) > shots(folder):
        src.update(frames=twin, frames_from="local", twin=str(twin))
    if (folder / "instance").is_dir():
        return {**src, "inputs": folder / "instance", "inputs_from": "here"}
    if twin and (twin / "instance").is_dir():
        return {
            **src,
            "inputs": twin / "instance",
            "inputs_from": "local",
            "twin": str(twin),
        }
    h = header(folder)
    if cache is None or not {"task", "seed", "digest"} <= h.keys():
        return src
    out = Path(cache) / h["digest"]
    try:
        with MAKING:  # the server answers requests on threads; make each instance once
            if not (out / "meta.json").is_file():
                from ..tasks import make

                make(h["task"], h["seed"], out)
        made = json.loads((out / "meta.json").read_text())["digest"]
    except (
        Exception
    ) as e:  # an unknown task or a generator that changed: say so, show no inputs
        return {
            **src,
            "inputs_from": f"could not be made again ({type(e).__name__}: {e})",
        }
    if made != h["digest"]:
        return {
            **src,
            "inputs_from": "made again, but the digest differs: this code makes different inputs",
        }
    return {**src, "inputs": out, "inputs_from": "regenerated"}


def asset(root: Path, name: str) -> Path | None:
    if not SHOT.fullmatch(name):
        return None
    root = Path(root).resolve()
    f = (root / name).resolve()
    return f if f.is_relative_to(root) and f.is_file() else None


def guest_files(inputs: Path | None) -> list[str]:
    guest = inputs / "guest" if inputs else None
    if not guest or not guest.is_dir():
        return []
    return sorted(
        p.relative_to(guest).as_posix()
        for p in guest.rglob("*")
        if p.is_file()
        and not any(x.startswith(".") for x in p.relative_to(guest).parts)
    )


def document(src: dict, i: int) -> Path | None:
    files = guest_files(src["inputs"])
    if not 0 <= i < len(files):
        return None
    guest = (src["inputs"] / "guest").resolve()
    f = (guest / files[i]).resolve()
    return f if f.is_relative_to(guest) and f.is_file() else None


def actions(events: list[dict], frames: Path) -> list[dict]:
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
            a[k + "_kept"] = bool(a[k] and asset(frames, a[k]))
    return out


def table(path: Path) -> dict | None:
    if not path.is_file():
        return None
    rows = list(csv.reader(path.read_text().splitlines()))
    return {"columns": rows[0] if rows else [], "rows": rows[1:]}


def start_table(
    inputs: Path | None, columns: list[str] | None
) -> tuple[str, dict] | None:
    """The table the agent started from: the guest CSV with the exported table's columns, else the first."""
    csvs = [f for f in guest_files(inputs) if f.endswith(".csv")]
    tables = [(f, table(inputs / "guest" / f)) for f in csvs]
    match = [t for t in tables if columns and t[1]["columns"] == columns]
    return (match or tables or [None])[0]


def row(t: dict | None, key: str):
    """The index of the one row whose first cell is key; None if none; "ambiguous" if several."""
    if t is None:
        return None
    hits = [i for i, r in enumerate(t["rows"]) if r and r[0] == key]
    return hits[0] if len(hits) == 1 else ("ambiguous" if hits else None)


def evidence(
    checks: list[dict], start: dict | None, out: dict | None, files: list[str]
) -> dict:
    """Each check's key (the record it is about: the longest first cell of a starting or exported row that
    ends the check's name, such as "INV-8364" or "Bluewater Credit Fund II"; else its last word), that
    record's starting and exported rows, and the input documents named after it."""
    cells = {r[0] for t in (start, out) if t for r in t["rows"] if r and r[0]}
    found = {}
    for c in checks:
        name = c.get("name", "")
        keys = [k for k in cells if name.endswith(" " + k)]
        key = max(keys, key=len) if keys else name.rsplit(" ", 1)[-1]
        docs = [
            i
            for i, f in enumerate(files)
            if not f.endswith(".csv") and key in Path(f).name
        ]
        found[name] = {
            "key": key,
            "start": row(start, key),
            "out": row(out, key),
            "docs": docs,
        }
    return found


def load(folder: Path, src: dict | None = None) -> dict:
    folder = Path(folder)
    src = src or sources(folder)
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
    inputs = src["inputs"]
    files = guest_files(inputs)
    start = start_table(inputs, out and out["columns"])
    model = next(
        (
            t.get("model")
            for t in lines(folder / "transcript.jsonl")[0]
            if t.get("kind") == "init"
        ),
        None,
    )
    instruction = inputs / "instruction.md" if inputs else None
    return {
        "name": folder.name,
        "header": head["data"] if head else {},
        "started_at": head["at"] if head else None,
        "actions": actions(events, src["frames"]),
        "frames": sorted(
            f"shots/{p.name}"
            for p in (src["frames"] / "shots").glob("*.png")
            if asset(src["frames"], f"shots/{p.name}")
        ),
        "sources": {
            k: (str(v) if isinstance(v, Path) else v)
            for k, v in src.items()
            if k != "inputs"
        },
        "end": {
            "reason": end["data"]["reason"],
            "at": end["at"],
            "error": end["data"].get("submission", {}).get("error", ""),
        }
        if end
        else None,
        "reward": reward,
        "output": out,
        "evidence": evidence(reward.get("checks", []), start and start[1], out, files),
        "task": {
            "instruction": instruction.read_text()
            if instruction and instruction.is_file()
            else None,
            "files": files,
            "start": start and {"file": start[0], **start[1]},
        },
        "model": model,
        "partial_line": partial,
    }
