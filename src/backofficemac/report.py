"""report: a pure fold from Episode folders to a run summary (Evidence plan E1, ADR0024).

report(dirs) -> {episodes, counts, failed_checks, failed_why, masked_share, masked, timings, instances, rewards,
                 pass_at_k, versions, limits, concurrency, out_of_scope, models, agent_cost_usd, agents}
counts[policy]["<end reason> <label>"] = "k/n", n being that policy's episodes ("agent" when the log
names no policy; label "masked" for a masked one). Timings are p50/p95 seconds per phase: provision,
setup, agent (episode_started to the last action) and collect (export + judge). An Episode with a
transcript.jsonl (an agent client's, reduced by `transcript`) adds its model, calls other than start_task,
turns, cost, client seconds and agent_s to `agents`, and its model to `models` (episodes per model).
failed_why counts each failed check's detail (invoice_hard names the misreading). rewards["<policy> <task>"] = n, mean and std of the scored rewards. pass_at_k["<task> <seed>"] is for
agents: n samples, c of them success (reward 1), the mean reward, and the unbiased pass@k for k = 1..n.
versions counts the code version and golden build named by each episode_started; limits counts each
episode's step limit and time limit. concurrency groups
episodes whose logs overlap: the most at once, each group's size and wall time, and episodes per hour.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from itertools import accumulate
from pathlib import Path

from .episode import Episode

PHASES = ("provision_s", "setup_s", "agent_s", "collect_s")
KINDS = ("client_refused", "unknown_tool", "invalid_args", "tool_error", "tampered", "limit")
CAUSED_BY = {"client_refused": "offer mismatch", "unknown_tool": "offer mismatch", "invalid_args": "agent",
             "tool_error": "environment", "tampered": "agent", "limit": "agent"}  # as records.mdx says
REFUSED = re.compile(r"<tool_use_error>Error: No such tool available: (\S+?)</tool_use_error>")


def pct(values: list[float], p: float) -> float:
    """Nearest rank: the smallest value with at least p% of the values at or below it."""
    v = sorted(values)
    return v[max(0, math.ceil(p / 100 * len(v)) - 1)]


def stats(xs: list[float]) -> dict:
    m = sum(xs) / len(xs)
    return {"n": len(xs), "mean": round(m, 3), "std": round(math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs)), 3)}


def concurrency(spans: list[tuple[float, float]]) -> dict:
    """Episodes whose runs (provision to ended) overlap in time form a group: n episodes in span_s seconds of wall time.
    Throughput is the groups' episodes per hour of their wall time (idle time between groups left out)."""
    groups = []
    for a, b in sorted(spans):
        if groups and a < groups[-1][1]:
            groups[-1] = [groups[-1][0], max(b, groups[-1][1]), groups[-1][2] + 1]
        else:
            groups.append([a, b, 1])
    busy = [g for g in groups if g[2] > 1]
    edges = sorted([(a, 1) for a, _ in spans] + [(b, -1) for _, b in spans])  # an end sorts before a start at the same time
    return {"max": max(accumulate(d for _, d in edges), default=0),
            "groups": [{"n": n, "span_s": round(b - a, 1)} for a, b, n in busy],
            "episodes_per_hour": round(3600 * sum(g[2] for g in busy) / sum(g[1] - g[0] for g in busy), 1) if busy else 0}


def pass_at(n: int, c: int, k: int) -> float:
    """Unbiased pass@k from n samples with c successes (Chen et al. 2021)."""
    return 1.0 if n - c < k else round(1 - math.comb(n - c, k) / math.comb(n, k), 3)


def transcript(lines: list[dict], events: list[dict]) -> list[dict]:
    """Claude Code's stream-json reduced to what a reviewer reads: the model, each assistant text, each
    tool call with its result as text, and the result line. A screenshot becomes "[image: shots/N.png]",
    named by the event log (reset takes shots/0001.png); thinking, usage and pixels are dropped."""
    logged = []  # the shot of each tool_call the server logged, in order
    for e in events:
        if e["kind"] == "tool_call":
            logged.append(None)
        elif e["kind"] == "tool_result" and logged:
            logged[-1] = e["data"].get("shot")
    logged, out, calls = iter(logged), [], {}
    for line in lines:
        kind, content = line.get("type"), line.get("message", {}).get("content")
        if kind == "system" and line.get("subtype") == "init":
            out.append({"kind": "init", "model": line.get("model"), "client": line.get("claude_code_version")})
        elif kind == "result":
            out.append({"kind": "end", "turns": line.get("num_turns"),
                        "cost_usd": round(line.get("total_cost_usd") or 0, 4),
                        "duration_s": (line.get("duration_ms") or 0) / 1000,
                        "error": line.get("is_error"), "text": line.get("result")})
        for b in content if isinstance(content, list) else ():
            if kind == "assistant" and b.get("type") == "text":
                out.append({"kind": "text", "text": b["text"]})
            elif kind == "assistant" and b.get("type") == "tool_use":
                calls[b["id"]] = {"kind": "call", "name": b["name"].rsplit("__", 1)[-1], "args": b["input"]}
                out.append(calls[b["id"]])
            elif kind == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                call, c = calls[b["tool_use_id"]], b.get("content")
                parts = [{"type": "text", "text": c}] if isinstance(c, str) else c or []
                text = " ".join(x.get("text", "") for x in parts if x.get("type") == "text"
                                and not x["text"].startswith("[Image: source: "))
                refused = REFUSED.search(text) or text.startswith("No task is running")
                shot = ("shots/0001.png" if call["name"] == "start_task"
                        else None if refused else next(logged, None))
                if any(x.get("type") == "image" for x in parts):
                    text = f"{text} [image: {shot}]" if shot else f"{text} [image]"
                call.update(result=text.strip(), **({"error": True} if b.get("is_error") else {}))
    return out


def out_of_scope(t: list[dict], events: list[dict], end: dict, reward: dict) -> Counter:
    """(kind, detail) -> count for KINDS: calls to a missing tool, refused by the client (transcript.jsonl,
    if any) or reaching us; our errors (never the agent's: rule 6); protected files changed; limits hit."""
    out, name = Counter(), ""
    out.update(("client_refused", n.rsplit("__", 1)[-1]) for r in t if r["kind"] == "call"
               for n in REFUSED.findall(r.get("result", "")))
    for e in events:
        if e["kind"] == "tool_call":
            name = e["data"]["name"]
        elif e["kind"] == "tool_result" and not e["data"]["ok"]:
            err = re.sub(r"^Error calling tool '\w+': ", "", e["data"].get("error", ""))
            cls = ": ".join(err.partition("\n")[0].split(": ")[:2])  # "env: delivery failed[: click ...]"
            kind = ("unknown_tool" if cls.startswith(("Unknown tool", "unsupported action"))
                    else "invalid_args" if "validation error" in cls or "needs a" in cls else "tool_error")
            out[(kind, name) if kind != "tool_error" else (kind, cls)] += 1
    out.update(("tampered", c["name"].removeprefix("unchanged ")) for c in reward.get("checks", ())
               if not c["ok"] and c["name"].startswith("unchanged "))
    out.update(("limit", r) for r in [end.get("reason")] if r in ("max_steps", "deadline"))
    return out


def report(dirs) -> dict:
    counts, failed, why, masked, instances = {}, Counter(), Counter(), Counter(), set()
    times = {k: [] for k in PHASES}
    oos, eps, agents, scored, versions, limits, spans = Counter(), {}, {}, {}, Counter(), Counter(), []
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
        why.update(c["detail"] for c in reward.get("checks", ()) if not c["ok"] and c.get("detail"))
        if "masked" in reward:
            masked[reward["masked"]] += 1
        elif "reward" in reward and data:
            scored.setdefault((data.get("policy", "agent"), data["task"], data["seed"]), []).append(reward["reward"])
        versions.update(f"{k} {data[k]}" for k in ("version", "build") if data.get(k))
        if data.get("max_steps"):
            limits[f"max_steps {data['max_steps']}, deadline_s {round(data['deadline'] - started['at'])}"] += 1
        if (d / "instance/meta.json").is_file():
            m = json.loads((d / "instance/meta.json").read_text())
            instances.add((m["task"], m["seed"], m["digest"]))
        sample = {k: data.get(k) for k in ("provision_s", "setup_s")}
        sample["collect_s"] = end.get("collect_s")
        if started and end:  # from the clone's start (provision and setup come before episode_started)
            spans.append((started["at"] - (data.get("provision_s") or 0) - (data.get("setup_s") or 0), events[-1]["at"]))
        acts = [e["at"] for e in events if e["kind"] == "tool_result"
                or (e["kind"] == "tool_call" and e["data"]["name"] == "submit")]
        if started and acts:
            sample["agent_s"] = round(acts[-1] - started["at"], 3)
        f = d / "transcript.jsonl"
        t = [json.loads(x) for x in f.read_text().splitlines()] if f.is_file() else []
        if t:
            first = lambda kind: next((r for r in t if r["kind"] == kind), {})
            calls = sum(r["kind"] == "call" and r["name"] != "start_task" for r in t)  # refused too
            agents[d.name] = {"model": first("init").get("model"), "calls": calls,
                              **{k: first("end").get(k) for k in ("turns", "cost_usd", "duration_s")},
                              "agent_s": sample.get("agent_s")}
        o = out_of_scope(t, events, end, reward)
        oos.update(o)
        eps.update({d.name: {f"{k} {v}": n for (k, v), n in sorted(o.items())}} if o else {})
        for k, x in sample.items():
            if x is not None:
                times[k].append(x)
    total = sum(sum(c.values()) for c in counts.values())
    return {
        "episodes": total,
        "counts": {p: {cell: f"{k}/{sum(c.values())}" for cell, k in sorted(c.items())}
                   for p, c in sorted(counts.items())},
        "failed_checks": dict(failed.most_common()),
        "failed_why": dict(why.most_common()),
        "masked_share": sum(masked.values()) / total if total else 0.0,
        "masked": dict(masked.most_common()),
        "timings": {k: {"n": len(v), "p50": pct(v, 50), "p95": pct(v, 95)}
                    for k, v in times.items() if v},
        "instances": [dict(zip(("task", "seed", "digest"), i)) for i in sorted(instances)],
        "rewards": {f"{p} {t}": stats([x for (q, u, _), xs in scored.items() if (q, u) == (p, t) for x in xs])
                    for p, t in sorted({k[:2] for k in scored})},
        "pass_at_k": {f"{t} {s}": {**stats(xs), "c": sum(x == 1 for x in xs),
                                   **{f"pass@{k}": pass_at(len(xs), sum(x == 1 for x in xs), k)
                                      for k in range(1, len(xs) + 1)}}
                      for (p, t, s), xs in sorted(scored.items()) if p == "agent"},
        "versions": dict(sorted(versions.items())),
        "limits": dict(sorted(limits.items())),
        "concurrency": concurrency(spans),
        "out_of_scope": {"transcripts": f"{len(agents)}/{total}", "episodes": eps, "caused_by": CAUSED_BY,
                         **{k: {v: n for (j, v), n in sorted(oos.items()) if j == k} for k in KINDS}},
        "models": dict(Counter(a["model"] for a in agents.values()).most_common()),
        "agent_cost_usd": round(sum(a["cost_usd"] or 0 for a in agents.values()), 4),
        "agents": dict(sorted(agents.items())),
    }


def render(r: dict, color: bool = False) -> str:
    """The summary for a person: headings and aligned tables, the same numbers as the JSON."""
    b = (lambda s: f"\033[1m{s}\033[0m") if color else str
    hue = {"success": 32, "partial": 33, "fail": 31, "tampered": 31, "masked": 90}
    paint = (lambda s, w: f"\033[{hue[s.strip()]}m{s}\033[0m" if s.strip() in hue else s) if color else (lambda s, w: s)

    def table(head: list[str], rows: list[list], indent: str = "  ") -> list[str]:
        rows = [[str(c) for c in r] for r in rows]
        w = [max(len(x) for x in col) for col in zip(head, *rows)]
        num = [all(_isnum(r[i]) for r in rows) for i in range(len(head))]
        cell = lambda s, i: s.rjust(w[i]) if num[i] else s.ljust(w[i])
        out = [indent + "  ".join(cell(h, i) for i, h in enumerate(head)).rstrip()]
        return out + [indent + "  ".join(paint(cell(c, i), w[i]) for i, c in enumerate(r)).rstrip() for r in rows]

    n = r["episodes"]
    head = [f"{n} episode{'s' * (n != 1)}"] + [f"{k} {r[k]}" for k in ("commit", "golden") if r.get(k)]
    out = [b("Back Office Mac run report"), " · ".join(head)]
    out += ["", b("Results")]
    out += table(["policy", "ended", "label", "count"],
                 [[p, *cell.split(" ", 1), k] for p, c in r["counts"].items() for cell, k in c.items()])
    if r.get("rewards"):
        out += ["", b("Rewards") + " (scored episodes only)"]
        out += table(["policy", "task", "n", "mean", "std"],
                     [[*key.split(" ", 1), s["n"], f"{s['mean']:.3f}", f"{s['std']:.3f}"] for key, s in r["rewards"].items()])
    if r.get("pass_at_k"):
        out += ["", b("pass@k") + " (agent attempts; c = attempts with reward 1)"]
        out += table(["task", "seed", "n", "c", "mean", "pass@1", "pass@n"],
                     [[*key.split(" ", 1), s["n"], s["c"], f"{s['mean']:.3f}", f"{s['pass@1']:.3f}", f"{s[f'pass@{s[chr(110)]}']:.3f}"]
                      for key, s in r["pass_at_k"].items()])
    masked = sum(r["masked"].values())
    out += ["", b("Masked") + f"  {masked} of {n} ({r['masked_share']:.0%}), not scored and left out of every average"]
    out += table(["reason", "episodes"], list(r["masked"].items())) if masked else []
    if r["failed_checks"]:
        top = list(r["failed_checks"].items())[:10]
        more = f" (top {len(top)} of {len(r['failed_checks'])})" if len(r["failed_checks"]) > len(top) else ""
        out += ["", b("Failed checks") + more]
        out += table(["check", "episodes"], top)
        if r.get("failed_why"):
            out += ["", b("Why checks failed")] + table(["detail", "checks"], list(r["failed_why"].items())[:10])
    if r["timings"]:
        out += ["", b("Timings") + " (seconds)"]
        out += table(["phase", "n", "p50", "p95"],
                     [[k.removesuffix("_s"), t["n"], f"{t['p50']:.1f}", f"{t['p95']:.1f}"] for k, t in r["timings"].items()])
    c = r["concurrency"]
    if c["groups"]:
        together = sum(g["n"] for g in c["groups"])
        busy = sum(g["span_s"] for g in c["groups"])
        out += ["", b("Throughput") + f"  {c['episodes_per_hour']} episodes per hour: {together} ran together in "
                f"{busy:.0f} s, at most {c['max']} at once"]
    if r.get("models"):
        known = sum(a["cost_usd"] is not None for a in r["agents"].values())
        models = ", ".join(f"{m} ×{k}" for m, k in r["models"].items())
        out += ["", b("Agents") + f"  {r['out_of_scope']['transcripts']} with a transcript · {models} · "
                f"cost ${r['agent_cost_usd']:.2f} (known for {known} of {len(r['agents'])})"]
    oos = [[k, v, m] for k in KINDS for v, m in r["out_of_scope"].get(k, {}).items()]
    if oos:
        out += ["", b("Out of scope") + " (what was tried that the task does not allow or the environment does not offer)"]
        out += table(["kind", "detail", "count"], oos)
    for title, d in (("Versions", r.get("versions", {})), ("Limits", r.get("limits", {}))):
        if d:
            mixed = title == "Limits" and len(d) > 1 or title == "Versions" and sum(k.startswith("version") for k in d) > 1
            out += ["", b(title) + ("  mixed: check before you compare" if mixed else "")]
            out += table(["kind", "value", "episodes"] if title == "Versions" else ["value", "episodes"],
                         [[*k.split(" ", 1), m] if title == "Versions" else [k, m] for k, m in d.items()])
    return "\n".join(out)


def _isnum(s: str) -> bool:
    try:
        float(s.split("/")[0].lstrip("$"))
        return True
    except ValueError:
        return False
