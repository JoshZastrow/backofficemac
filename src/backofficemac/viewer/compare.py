"""Two Episodes of one Instance side by side: whether they can be compared, and where they first differ.

Pure: it takes what records.load returns. Actions are matched by their order in the event log
(wait and submit count), never by frame number, client turn or time."""

from __future__ import annotations

import json


def pair(a: dict, b: dict) -> str | None:
    """Why Episodes a and b (each with name, started_at and header) cannot be compared; None if they can."""
    if (a["name"], a["started_at"]) == (b["name"], b["started_at"]):
        return "the same Episode twice"
    da, db = a["header"].get("digest"), b["header"].get("digest")
    if not da or not db:
        return "an Episode has no task digest, so its task inputs are unknown"
    if da != db:
        return f"different task inputs (digest {da[:12]} and {db[:12]})"
    return None


def key(a: dict) -> tuple[str, str]:
    """What an action did: its tool and its arguments, with object keys sorted at every level."""
    return a["name"], json.dumps(a.get("args") or {}, sort_keys=True)


def first_action(a: dict, b: dict) -> int | None:
    """The first action number where a and b did different things. When one ended before the other, the
    first extra action. None when they are the same so far, or when the shorter one may still go on."""
    xa, xb = a["actions"], b["actions"]
    for i, (p, q) in enumerate(zip(xa, xb), 1):
        if key(p) != key(q):
            return i
    if len(xa) == len(xb):
        return None
    shorter = a if len(xa) < len(xb) else b
    return min(len(xa), len(xb)) + 1 if shorter["end"] else None


def checks(ra: dict, rb: dict) -> list[dict]:
    """Each check by name, in a's order and then b's: its result in a and in b (a check dict, None when
    missing, or "ambiguous" when the name repeats), and whether they differ. Empty until both have checks."""
    ca, cb = ra.get("checks") or [], rb.get("checks") or []
    if not ca or not cb:
        return []

    def by_name(cs):
        out = {}
        for c in cs:
            out[c["name"]] = "ambiguous" if c["name"] in out else c
        return out

    ma, mb = by_name(ca), by_name(cb)
    names = list(dict.fromkeys([c["name"] for c in ca] + [c["name"] for c in cb]))

    def same(x, y):
        return isinstance(x, dict) and isinstance(y, dict) and (x["ok"], x.get("detail")) == (y["ok"], y.get("detail"))

    return [{"name": n, "a": ma.get(n), "b": mb.get(n), "differ": not same(ma.get(n), mb.get(n))} for n in names]


def first_check(ra: dict, rb: dict) -> str | None:
    """The name of the first check whose presence, result or detail differs; None if none does."""
    return next((c["name"] for c in checks(ra, rb) if c["differ"]), None)


def mixed(a: dict, b: dict) -> list[str]:
    """What differs in how the two ran: the package version and the image build."""
    return [k for k in ("version", "build") if a["header"].get(k) != b["header"].get(k)]
