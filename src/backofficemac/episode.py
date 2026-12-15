"""Episode: one folder per run of an instance, and an append-only event log (contract C6).

ep = Episode(dir)                # runs/<episode>/; nothing is written until the first event
ep.event(kind, **data) -> line   # refuses an unknown kind, missing data and anything after `ended`
ep.events() -> [line]            # in seq order
ep.shot(png) -> "shots/0001.png" # a side file, referenced by path from tool_result
ep.reward(obj)                   # reward.json
state(events) -> State           # a pure fold; nobody keeps counters
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from pathlib import Path

SCHEMA = "bom.event/1"
REQUIRED = {  # kind -> the data keys it must carry
    "episode_started": ("task", "seed", "digest", "vm", "deadline", "max_steps"),
    "tool_call": ("name", "args"),
    "tool_result": ("ok",),
    "ended": ("reason",),
}
END_REASONS = ("submitted", "max_steps", "deadline", "sandbox_lost", "masked")


@dataclass(frozen=True)
class State:
    steps: int = 0  # tool calls so far
    deadline: float | None = None  # epoch seconds
    max_steps: int | None = None
    ended: str | None = None  # the end reason, or None while the Episode runs
    digest: str = ""


def state(events: list[dict]) -> State:
    s = State()
    for e in events:
        kind, data = e["kind"], e["data"]
        if kind == "episode_started":
            s = replace(
                s,
                deadline=data["deadline"],
                max_steps=data["max_steps"],
                digest=data["digest"],
            )
        elif kind == "tool_call":
            s = replace(s, steps=s.steps + 1)
        elif kind == "ended":
            s = replace(s, ended=data["reason"])
    return s


class Episode:
    def __init__(self, dir: Path | str) -> None:
        self.dir = Path(dir)
        self.id = self.dir.name
        self.log = self.dir / "events.jsonl"

    def events(self) -> list[dict]:
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines() if line]

    def event(self, kind: str, **data) -> dict:
        if kind not in REQUIRED:
            raise ValueError(f"unknown event kind {kind!r}")
        missing = [k for k in REQUIRED[kind] if k not in data]
        if missing:
            raise ValueError(f"{kind} needs {missing}")
        if kind == "ended" and data["reason"] not in END_REASONS:
            raise ValueError(f"unknown end reason {data['reason']!r}")
        events = self.events()
        if events and events[-1]["kind"] == "ended":
            raise ValueError(f"episode {self.id} has ended")
        line = {
            "schema": SCHEMA,
            "seq": len(events),
            "at": time.time(),
            "kind": kind,
            "data": data,
        }
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.log.open("a") as f:
            f.write(json.dumps(line) + "\n")
        return line

    def shot(self, png: bytes) -> str:
        shots = self.dir / "shots"
        shots.mkdir(parents=True, exist_ok=True)
        rel = f"shots/{len(list(shots.glob('*.png'))) + 1:04d}.png"
        (self.dir / rel).write_bytes(png)
        return rel

    def reward(self, obj: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "reward.json").write_text(json.dumps(obj, indent=2) + "\n")
