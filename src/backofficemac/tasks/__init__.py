"""Task modules (contract C2 in docs/design/implementation-spec.md).

make(name, seed, out) -> out    # the task's make, then meta.json {"task", "seed", "digest"} (C1, A2)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import fund_update, invoice

TASKS = {"invoice": invoice, "fund_update": fund_update}


def make(name: str, seed: int, out: Path) -> Path:
    out = Path(out)
    TASKS[name].make(seed, out)
    h = hashlib.sha256((out / "instruction.md").read_bytes())
    guest = out / "guest"
    for p in sorted(p for p in guest.rglob("*") if p.is_file()):
        h.update(p.relative_to(guest).as_posix().encode() + b"\0" + p.read_bytes())
    for extra in ("mail.json", "answer.json"):  # mail is part of what the agent sees
        if (out / extra).is_file():
            h.update((out / extra).read_bytes())
    meta = {"task": name, "seed": seed, "digest": h.hexdigest()}
    (out / "meta.json").write_text(json.dumps(meta) + "\n")
    return out
