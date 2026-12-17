"""runs: one summary row per Episode folder, and the views over many rows, for `bom view`. Reads, never writes.

rows(paths, runs) -> [row]      every Episode at or under paths; a folder is read again only when its files change
select(rows, filters)           the rows that match every filter key (values of one key are OR)
sort(rows, key)                 stream (newest first), reward_asc, reward_desc, total_desc, group
groups(rows) -> [group]         rows with the same run, task digest, policy and model; most varied first
overview(rows) -> dict          headline counts, groups, failed checks and any archived run.json beside them
config(rows) -> dict            versions, builds, limits, models: what produced the rows, and what is mixed
logs(folder) -> dict            one Episode's events in order, each tool call and result numbered as its action

Numbers come from the scored rows only (a reward in reward.json), unrounded. Masked, open (no ended event),
not graded (ended, no reward.json) and unreadable Episodes are counted but never averaged.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from .records import find, lines

FILTERS = ("run", "task", "seed", "policy", "model", "label", "stop", "check", "group")
SORTS = ("stream", "reward_asc", "reward_desc", "total_desc", "group")
LOCAL = "Local episodes"
_cache: dict[Path, tuple[tuple, dict]] = {}


def ident(text) -> str:
    return hashlib.sha256(str(text).encode()).hexdigest()[:12]


def signature(folder: Path) -> tuple:
    out = []
    for name in ("events.jsonl", "reward.json", "transcript.jsonl"):
        try:
            s = (folder / name).stat()
            out.append((s.st_mtime_ns, s.st_size))
        except FileNotFoundError:
            out.append(None)
    return tuple(out)


def row(folder: Path, runs: Path | None = None) -> dict:
    sig = signature(folder)
    hit = _cache.get(folder)
    if hit and hit[0] == sig:
        return hit[1]
    r = _read(folder, runs)
    _cache[folder] = (sig, r)
    return r


def _read(folder: Path, runs: Path | None) -> dict:
    events, _ = lines(folder / "events.jsonl")
    started = next((e for e in events if e["kind"] == "episode_started"), None)
    end = next((e for e in events if e["kind"] == "ended"), None)
    h = started["data"] if started else {}
    reward, label = {}, None
    if (folder / "reward.json").is_file():
        try:
            reward = json.loads((folder / "reward.json").read_text())
            label = "masked" if "masked" in reward else reward.get("label")
        except json.JSONDecodeError:
            label = "unreadable"
    label = label or ("open" if not end else "not graded")
    policy = h.get("policy", "agent")
    model = next(
        (
            t.get("model")
            for t in lines(folder / "transcript.jsonl")[0]
            if t.get("kind") == "init"
        ),
        None,
    )
    if policy == "agent":
        model = model or "Unknown model"
    acts = [
        e["at"]
        for e in events
        if e["kind"] == "tool_result"
        or (e["kind"] == "tool_call" and e["data"].get("name") == "submit")
    ]
    t0 = started["at"] if started else None
    run = (
        LOCAL
        if runs and folder.parent.resolve() == Path(runs).expanduser().resolve()
        else folder.parent.name
    )
    digest = h.get("digest")
    key = (run, digest or f"no digest {folder.name}", policy, model)
    return {
        "id": ident(folder),
        "path": str(folder),
        "dir": str(folder.parent),
        "run": run,
        "name": folder.name,
        "task": h.get("task"),
        "seed": h.get("seed"),
        "digest": digest,
        "policy": policy,
        "model": model,
        "group": ident(key)[:8],
        "actions": sum(e["kind"] == "tool_call" for e in events),
        "agent_s": round(acts[-1] - t0, 3) if t0 is not None and acts else None,
        "total_s": round(
            end["at"] - (t0 - (h.get("provision_s") or 0) - (h.get("setup_s") or 0)), 3
        )
        if end and t0 is not None
        else None,
        "started_at": t0,
        "last_event_at": events[-1]["at"] if events else None,
        "stop": end["data"].get("reason") if end else None,
        "label": label,
        "reward": reward.get("reward")
        if label not in ("masked", "unreadable")
        else None,
        "failed": [c["name"] for c in reward.get("checks", ()) if not c.get("ok")],
        "version": h.get("version"),
        "build": h.get("build"),
        "max_steps": h.get("max_steps"),
        "deadline_s": round(h["deadline"] - t0)
        if h.get("deadline") and t0 is not None
        else None,
    }


def rows(paths: list[Path], runs: Path | None = None) -> list[dict]:
    return [row(f, runs) for f in find(paths)]


def select(rs: list[dict], filters: dict[str, list]) -> list[dict]:
    bad = set(filters) - set(FILTERS)
    if bad:
        raise ValueError(f"unknown filter: {', '.join(sorted(bad))}")
    want = {k: {str(v) for v in vs} for k, vs in filters.items() if vs}

    def keep(r):
        return all(
            bool(vs & set(r["failed"])) if k == "check" else str(r[k]) in vs
            for k, vs in want.items()
        )

    return [r for r in rs if keep(r)]


def sort(rs: list[dict], key: str = "stream") -> list[dict]:
    if key not in SORTS:
        raise ValueError(f"unknown sort: {key}")
    if key == "stream":
        return sorted(rs, key=lambda r: r["started_at"] or 0, reverse=True)
    if key == "group":
        return sorted(rs, key=lambda r: (r["group"], -(r["started_at"] or 0)))
    field, down = {
        "reward_asc": ("reward", False),
        "reward_desc": ("reward", True),
        "total_desc": ("total_s", True),
    }[key]
    have = sorted(
        (r for r in rs if r[field] is not None), key=lambda r: r[field], reverse=down
    )
    return have + [r for r in rs if r[field] is None]


def stats(xs: list[float]) -> dict:
    if not xs:
        return {"mean": None, "std": None, "min": None, "max": None}
    m = sum(xs) / len(xs)
    return {
        "mean": m,
        "std": math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs)),
        "min": min(xs),
        "max": max(xs),
    }


def status(xs: list[float]) -> str:
    if len(xs) < 2:
        return "Insufficient samples"
    if all(x == 0 for x in xs):
        return "All zero"
    if all(x == 1 for x in xs):
        return "All passed"
    if all(x == xs[0] for x in xs):
        return "Same partial reward"
    return "Mixed rewards"


def groups(rs: list[dict]) -> list[dict]:
    by: dict[str, list[dict]] = {}
    for r in rs:
        by.setdefault(r["group"], []).append(r)
    out = []
    for gid, g in by.items():
        xs = [r["reward"] for r in g if r["reward"] is not None]
        versions = sorted({r["version"] for r in g if r["version"]})
        f = g[0]
        out.append(
            {
                "id": gid,
                "run": f["run"],
                "task": f["task"],
                "seed": f["seed"],
                "digest": f["digest"] or "No digest",
                "policy": f["policy"],
                "model": f["model"],
                "n": len(g),
                "scored": len(xs),
                **stats(xs),
                "status": status(xs),
                "versions": versions,
                "mixed": len(versions) > 1,
            }
        )
    return sorted(
        out,
        key=lambda g: (
            g["std"] is None,
            -(g["std"] or 0),
            g["mean"] if g["mean"] is not None else 2,
        ),
    )


def archived(rs: list[dict]) -> list[dict]:
    """Each run folder's run.json (bom report's totals when the run was archived), beside the rows present."""
    out = []
    for d in sorted({r["dir"] for r in rs}):
        f = Path(d) / "run.json"
        try:
            j = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        present = sum(r["dir"] == d for r in rs)
        out.append(
            {
                "run": Path(d).name,
                "episodes": j.get("episodes"),
                "present": present,
                "subset": present < (j.get("episodes") or 0),
                "rewards": j.get("rewards", {}),
                "counts": j.get("counts", {}),
            }
        )
    return out


def overview(rs: list[dict]) -> dict:
    xs = [r["reward"] for r in rs if r["reward"] is not None]
    labels = Counter(r["label"] for r in rs)
    failed = Counter(c for r in rs for c in set(r["failed"]))
    return {
        "headline": {
            "total": len(rs),
            "scored": len(xs),
            **stats(xs),
            **{
                k: labels[k]
                for k in (
                    "success",
                    "partial",
                    "fail",
                    "masked",
                    "open",
                    "not graded",
                    "unreadable",
                )
            },
        },
        "groups": groups(rs),
        "failed_checks": [{"check": c, "episodes": n} for c, n in failed.most_common()],
        "archived": archived(rs),
    }


SETTINGS = ("version", "build", "limits")  # what can change a score besides the agent


def setting(r: dict, k: str):
    if k == "limits":
        return f"{r['max_steps']} steps, {r['deadline_s']} s" if r["max_steps"] else None
    return r[k]


def config(rs: list[dict]) -> dict:
    """Did the Episodes of each group (same task inputs, policy and model: the ones you compare) run on the
    same version, build and limits? Per group and setting: each value's Episode count and how many have none.
    A group of one Episode has nothing to compare with, so it is only counted (`single`)."""
    by: dict[str, list[dict]] = {}
    for r in rs:
        by.setdefault(r["group"], []).append(r)
    groups = []
    for gid, g in by.items():
        cells = {k: {"values": dict(Counter(v for r in g if (v := setting(r, k)) is not None).most_common()),
                     "missing": sum(setting(r, k) is None for r in g)} for k in SETTINGS}
        f = g[0]
        groups.append({"id": gid, "task": f["task"], "seed": f["seed"], "policy": f["policy"], "model": f["model"],
                       "n": len(g), "cells": cells, "mixed": [k for k in SETTINGS if len(cells[k]["values"]) > 1]})
    single = sum(g["n"] == 1 for g in groups)
    groups = sorted((g for g in groups if g["n"] > 1),
                    key=lambda g: (not g["mixed"], str(g["task"]), str(g["seed"]), str(g["policy"])))
    return {
        "groups": groups,
        "single": single,
        "mixed": {k: sum(k in g["mixed"] for g in groups) for k in SETTINGS},
        "missing": {k: sum(setting(r, k) is None for r in rs) for k in SETTINGS},
        "distinct": {k: len({setting(r, k) for r in rs} - {None}) for k in SETTINGS},
    }


def metrics(rs: list[dict]) -> dict:
    """bom report's numbers for the selected Episodes, with what each one counts and leaves out.

    Rewards and pass@k use scored Episodes only; phase times, throughput and cost each count the Episodes
    that have that measurement. Folders whose files cannot be read yet (open, unreadable) are left out of
    report() and counted as excluded."""
    from ..report import report

    usable = [r for r in rs if r["label"] not in ("open", "unreadable")]
    rep = report([Path(r["path"]) for r in usable]) if usable else None
    scored = [r["reward"] for r in rs if r["reward"] is not None]
    bins = {"zero": sum(x == 0 for x in scored), "partial": sum(0 < x < 1 for x in scored),
            "one": sum(x == 1 for x in scored)}
    conc = rep["concurrency"] if rep else {"groups": [], "episodes_per_hour": 0}
    spans = sum(r["stop"] is not None for r in usable)
    overlapped = sum(g["n"] for g in conc["groups"])
    costs = [a["cost_usd"] for a in (rep["agents"].values() if rep else []) if a["cost_usd"] is not None]
    return {
        "scope": {"selected": len(rs), "read": len(usable), "excluded": len(rs) - len(usable)},
        "rewards": {"scored": len(scored), **stats(scored), "bins": bins},
        "pass_at_k": [{"group": k, "n": v["n"], "c": v["c"],
                       "pass@k": {int(x.split("@")[1]): v[x] for x in v if x.startswith("pass@")}}
                      for k, v in (rep["pass_at_k"] if rep else {}).items()],
        "phases": [{"phase": k, "n": v["n"], "p50_s": v["p50"], "p95_s": v["p95"]}
                   for k, v in (rep["timings"] if rep else {}).items()],
        "throughput": {"episodes": overlapped, "busy_s": round(sum(g["span_s"] for g in conc["groups"]), 1),
                       "per_hour": conc["episodes_per_hour"] if overlapped else None,
                       "isolated": spans - overlapped},
        "cost": {"usd": round(sum(costs), 4), "known": len(costs), "selected": len(rs)},
    }


def _brief(kind: str, d: dict) -> str:
    if kind == "tool_call":
        a = d.get("args") or {}
        bits = [
            str(a[k])
            for k in ("coordinate", "text", "scroll_direction", "region", "duration")
            if k in a
        ]
        return f"{d.get('name')} {' '.join(bits)}".strip()[:160]
    if kind == "tool_result":
        return (
            "ok" + (f" → {d['shot']}" if d.get("shot") else "")
            if d.get("ok")
            else (d.get("error") or "error").partition("\n")[0][:160]
        )
    if kind == "episode_started":
        return f"{d.get('task')} seed {d.get('seed')} · {d.get('policy', 'agent')}"
    if kind == "ended":
        return str(d.get("reason"))
    return ", ".join(sorted(d))[:160]


def logs(folder: Path) -> dict:
    events, partial = lines(Path(folder) / "events.jsonl")
    t0 = events[0]["at"] if events else 0
    out, n = [], 0
    for e in events:
        d = e.get("data") or {}
        if e["kind"] == "tool_call":
            n += 1
        act = n if e["kind"] in ("tool_call", "tool_result") and n else None
        out.append(
            {
                "seq": e.get("seq"),
                "at": e["at"],
                "t": round(e["at"] - t0, 3),
                "kind": e["kind"],
                "summary": _brief(e["kind"], d),
                "ok": d.get("ok"),
                "error": d.get("error"),
                "action": act,
            }
        )
    end = next((e for e in events if e["kind"] == "ended"), None)
    return {
        "events": out,
        "stop": end["data"].get("reason") if end else None,
        "partial_line": partial,
    }
