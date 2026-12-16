"""The submission a judge reads: the repository as text."""

from __future__ import annotations

import subprocess
from pathlib import Path

SKIP_SUFFIXES = {".png", ".jpg", ".pdf", ".numbers", ".lock"}
LISTED_ONLY = {".jsonl"}  # Episode logs: named in the file list like a binary, body read only by store.py
SKIP_DIRS = (
    "rubrics/",
)  # the grader's own files are not part of the work being graded


def _rank(name: str) -> tuple[int, str]:
    """Docs first, then results, then everything else: the judge reads the argument before the code."""
    return (
        0
        if name.startswith(("README", "docs/"))
        else 1
        if name.startswith("results/")
        else 2,
        name,
    )


CUT = "\n[cut: this file is longer than {:,} characters]"


def collect(repo: Path, per_file: int = 20_000) -> str:
    """Tracked files only, so ignored and private files never reach the judge. No total limit
    (ADR0027): every text file but the .jsonl logs is read, and one longer than `per_file` is cut
    with a visible note."""
    names = tracked(repo)
    parts = ["Tracked files:\n" + "\n".join(names)]
    for name, text in texts(repo, names):
        if Path(name).suffix in LISTED_ONLY:
            continue
        cut = CUT.format(per_file) if len(text) > per_file else ""
        parts.append(f"\n===== {name} =====\n{text[:per_file]}{cut}")
    return "".join(parts)


def tracked(repo: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout
    return [n for n in out.split() if not n.startswith(SKIP_DIRS)]


def texts(repo: Path, names: list[str]) -> list[tuple[str, str]]:
    """The text files the judge reads, docs first."""
    return [
        (n, (repo / n).read_text(errors="replace"))
        for n in sorted(names, key=_rank)
        if Path(n).suffix not in SKIP_SUFFIXES and (repo / n).is_file()
    ]
