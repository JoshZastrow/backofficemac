"""Grading: pure functions from evidence to a Grade. No I/O beyond reading the instance folder.

judge(task, instance, base, sub) -> Grade    # first match wins: sandbox_lost, tampered, unreadable, task.grade
score(correct, wrong, required) -> float     # clip((correct - wrong) / required, 0, 1)
norm_amount / norm_date / norm_text, by_key  # accept the forms Numbers writes when it re-exports a CSV
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATE_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
)


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class Grade:
    reward: float
    label: str  # success | partial | fail | tampered | sandbox_lost
    checks: tuple[Check, ...] = ()


@dataclass(frozen=True)
class Baseline:
    """Taken at setup, before the agent acts."""

    hashes: dict[str, str] = field(default_factory=dict)  # guest path -> sha256


@dataclass(frozen=True)
class Submission:
    """What collect() took from the VM after the agent's last action."""

    alive: bool
    rows: list[dict[str, str]] | None = (
        None  # the exported OUTPUT table, or None if unreadable
    )
    hashes: dict[str, str] = field(
        default_factory=dict
    )  # guest path -> sha256 ("" if missing)
    error: str = ""


def score(correct: int, wrong: int, required: int) -> float:
    return max(0.0, min(1.0, (correct - wrong) / required)) if required else 0.0


def label(reward: float) -> str:
    return "success" if reward >= 1.0 else "partial" if reward > 0 else "fail"


def judge(task, instance: Path, base: Baseline, sub: Submission) -> Grade:
    if not sub.alive:
        return Grade(0.0, "sandbox_lost", (Check("sandbox alive", False, sub.error),))
    changed = sorted(p for p, h in base.hashes.items() if sub.hashes.get(p) != h)
    if changed:
        return Grade(
            0.0, "tampered", tuple(Check(f"unchanged {p}", False) for p in changed)
        )
    if sub.rows is None:
        return Grade(0.0, "fail", (Check("output readable", False, sub.error),))
    return task.grade(instance, sub.rows)


def norm_text(s: str) -> str:
    return " ".join((s or "").split()).casefold()


def norm_amount(s: str) -> str:
    """'$1,234.50', '1234.5', ' 1,234.50 ' -> '1234.50'; blank -> ''; unparsable -> norm_text."""
    t = (s or "").replace("$", "").replace(",", "").replace(" ", "")
    if not t:
        return ""
    try:
        return f"{Decimal(t):.2f}"
    except InvalidOperation:
        return norm_text(s)


def norm_date(s: str) -> str:
    """'2026-03-04', '3/4/2026', '03/04/26', 'Mar 4, 2026', '4 Mar 2026' -> '2026-03-04'."""
    t = norm_text(s)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    return t


def by_key(
    rows: list[dict[str, str]], key: str
) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Index rows by norm_text(row[key]), with header names stripped; empty rows are dropped.
    Also returns the extra rows: a key seen twice leaves the index (neither copy counts)."""
    out, seen, extra = {}, set(), []
    for row in rows:
        row = {k.strip(): v or "" for k, v in row.items() if k is not None}
        k = norm_text(row.get(key, ""))
        if k in seen:
            out.pop(k, None)
            extra.append(f"duplicate {row[key].strip()}")
        elif k:
            seen.add(k)
            out[k] = row
        elif any(map(norm_text, row.values())):
            extra.append(f"row without {key}")
    return out, extra
