"""The submission a judge reads: the repository as text."""

from __future__ import annotations

import subprocess
from pathlib import Path

SKIP_SUFFIXES = {".png", ".jpg", ".pdf", ".numbers", ".lock"}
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
    (ADR0027): every file is read, and one longer than `per_file` is cut with a visible note."""
    out = subprocess.run(
        ["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout
    names = [n for n in out.split() if not n.startswith(SKIP_DIRS)]
    parts = ["Tracked files:\n" + "\n".join(names)]
    for name in sorted(names, key=_rank):
        path = repo / name
        if path.suffix not in SKIP_SUFFIXES and path.is_file():
            text = path.read_text(errors="replace")
            cut = CUT.format(per_file) if len(text) > per_file else ""
            parts.append(f"\n===== {name} =====\n{text[:per_file]}{cut}")
    return "".join(parts)
