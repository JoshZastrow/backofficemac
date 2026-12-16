"""Task modules (contract C2 in docs/design/specs/0002-implementation-spec.md).

make(name, seed, out) -> out    # the task's make, then meta.json {"task", "seed", "digest"} (C1, A2)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import fund_update, invoice, invoice_hard

TASKS = {"invoice": invoice, "invoice_hard": invoice_hard, "fund_update": fund_update}


def make(name: str, seed: int, out: Path) -> Path:
    out = Path(out)
    TASKS[name].make(seed, out)
    h = hashlib.sha256((out / "instruction.md").read_bytes())
    guest = out / "guest"
    for p in sorted(p for p in guest.rglob("*") if p.is_file()):
        h.update(p.relative_to(guest).as_posix().encode() + b"\0" + p.read_bytes())
    if (out / "answer.json").is_file():
        h.update((out / "answer.json").read_bytes())
    meta = {"task": name, "seed": seed, "digest": h.hexdigest()}
    (out / "meta.json").write_text(json.dumps(meta) + "\n")
    return out
