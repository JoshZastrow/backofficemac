"""report: a pure fold from Episode folders to a run summary (Evidence plan E1, ADR0024).

report(dirs) -> {"episodes", "counts", "failed_checks", "masked_share", "masked", "timings", "instances"}
counts[policy]["<end reason> <label>"] = "k/n", n being that policy's episodes ("agent" when the log
names no policy; label "masked" for a masked one). Timings are p50/p95 seconds per phase: provision,
setup, agent (episode_started to the last action) and collect (export + judge).
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from .episode import Episode

PHASES = ("provision_s", "setup_s", "agent_s", "collect_s")


def pct(values: list[float], p: float) -> float:
    """Nearest rank: the smallest value with at least p% of the values at or below it."""
    v = sorted(values)
    return v[max(0, math.ceil(p / 100 * len(v)) - 1)]


def report(dirs) -> dict:
    counts, failed, masked, instances = {}, Counter(), Counter(), set()
    times = {k: [] for k in PHASES}
    for d in map(Path, dirs):
        events = Episode(d).events()
        started = next((e for e in events if e["kind"] == "episode_started"), None)
        end = events[-1]["data"] if events and events[-1]["kind"] == "ended" else {}
        f = d / "reward.json"
        reward = json.loads(f.read_text()) if f.is_file() else {}
        label = "masked" if "masked" in reward else reward.get("label", "none")
        data = started["data"] if started else {}
        cell = f"{end.get('reason', 'running')} {label}"
        counts.setdefault(data.get("policy", "agent"), Counter())[cell] += 1
        failed.update(c["name"] for c in reward.get("checks", ()) if not c["ok"])
        if "masked" in reward:
            masked[reward["masked"]] += 1
        if (d / "instance/meta.json").is_file():
            m = json.loads((d / "instance/meta.json").read_text())
            instances.add((m["task"], m["seed"], m["digest"]))
        sample = {k: data.get(k) for k in ("provision_s", "setup_s")}
        sample["collect_s"] = end.get("collect_s")
        acts = [e["at"] for e in events if e["kind"] == "tool_result"
                or (e["kind"] == "tool_call" and e["data"]["name"] == "submit")]
        if started and acts:
            sample["agent_s"] = round(acts[-1] - started["at"], 3)
        for k, x in sample.items():
            if x is not None:
                times[k].append(x)
    total = sum(sum(c.values()) for c in counts.values())
    return {
        "episodes": total,
        "counts": {p: {cell: f"{k}/{sum(c.values())}" for cell, k in sorted(c.items())}
                   for p, c in sorted(counts.items())},
        "failed_checks": dict(failed.most_common()),
        "masked_share": sum(masked.values()) / total if total else 0.0,
        "masked": dict(masked.most_common()),
        "timings": {k: {"n": len(v), "p50": pct(v, 50), "p95": pct(v, 95)}
                    for k, v in times.items() if v},
        "instances": [dict(zip(("task", "seed", "digest"), i)) for i in sorted(instances)],
    }
