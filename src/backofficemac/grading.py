"""Grading: pure functions from evidence to a Grade. No I/O beyond reading the instance folder.

judge(task, instance, base, sub) -> Grade    # first match wins: sandbox_lost, tampered, unreadable, task.grade
score(correct, wrong, required) -> float     # clip((correct - wrong) / required, 0, 1)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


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
