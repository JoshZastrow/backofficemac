"""report: a pure fold from Episode folders to a run summary (Evidence plan E1, ADR0024).

report(dirs) -> {episodes, counts, failed_checks, masked_share, masked, timings, instances, out_of_scope}
counts[policy]["<end reason> <label>"] = "k/n", n being that policy's episodes ("agent" when the log
names no policy; label "masked" for a masked one). Timings are p50/p95 seconds per phase: provision,
setup, agent (episode_started to the last action) and collect (export + judge).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from .episode import Episode

PHASES = ("provision_s", "setup_s", "agent_s", "collect_s")
KINDS = ("client_refused", "unknown_tool", "tool_error", "tampered", "limit")
REFUSED = re.compile(r"<tool_use_error>Error: No such tool available: (\S+?)</tool_use_error>")


def pct(values: list[float], p: float) -> float:
    """Nearest rank: the smallest value with at least p% of the values at or below it."""
    v = sorted(values)
    return v[max(0, math.ceil(p / 100 * len(v)) - 1)]


def out_of_scope(d: Path, events: list[dict], end: dict, reward: dict) -> Counter:
    """(kind, detail) -> count for KINDS: calls to a missing tool, refused by the client (client.jsonl, if
    any) or reaching us; our errors (never the agent's: rule 6); protected files changed; limits hit."""
    f, out, name = d / "client.jsonl", Counter(), ""
    if f.is_file():
        out.update(("client_refused", n.rsplit("__", 1)[-1]) for n in REFUSED.findall(f.read_text()))
    for e in events:
        if e["kind"] == "tool_call":
            name = e["data"]["name"]
        elif e["kind"] == "tool_result" and not e["data"]["ok"]:
            err = re.sub(r"^Error calling tool '\w+': ", "", e["data"].get("error", ""))
            cls = ": ".join(err.partition("\n")[0].split(": ")[:2])  # "env: delivery failed[: click ...]"
            out[("unknown_tool", name) if cls.startswith(("Unknown tool", "unsupported action")) else ("tool_error", cls)] += 1
    out.update(("tampered", c["name"].removeprefix("unchanged ")) for c in reward.get("checks", ())
               if not c["ok"] and c["name"].startswith("unchanged "))
    out.update(("limit", r) for r in [end.get("reason")] if r in ("max_steps", "deadline"))
    return out


def report(dirs) -> dict:
    counts, failed, masked, instances = {}, Counter(), Counter(), set()
    times = {k: [] for k in PHASES}
    oos, eps, transcripts = Counter(), {}, 0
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
        o = out_of_scope(d, events, end, reward)
        oos.update(o)
        eps.update({d.name: {f"{k} {v}": n for (k, v), n in sorted(o.items())}} if o else {})
        transcripts += (d / "client.jsonl").is_file()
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
        "out_of_scope": {"transcripts": f"{transcripts}/{total}", "episodes": eps,
                         **{k: {v: n for (j, v), n in sorted(oos.items()) if j == k} for k in KINDS}},
    }
