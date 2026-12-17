"""Design rules 2 and 9: import boundaries, and the core package stays small."""

import re
from pathlib import Path

PKG = Path(__file__).parents[1] / "src" / "backofficemac"


def importers(module: str) -> set[str]:
    pat = re.compile(rf"^\s*(import|from)\s+{module}\b", re.MULTILINE)
    return {p.name for p in PKG.rglob("*.py") if pat.search(p.read_text())}


def test_only_sandbox_talks_to_the_vm():
    assert importers("cua") <= {"sandbox.py"}


def test_the_environment_never_imports_the_rubrics():
    assert importers(r"(\.|backofficemac\.)rubrics") <= {"cli.py"}


def test_core_is_at_most_800_lines():
    """Core is the environment. Not part of it (ADR0022): task templates, the repo's own rubrics,
    the front ends that drive MacEnv like a harness does: mcp.py (`bom mcp`) and cli.py (install,
    the golden build, `bom episode`), and report.py, which folds finished Episode folders into
    run.json and never drives MacEnv, and viewer/ (`bom view`), which only reads Episode folders."""
    outside = {"tasks", "rubrics", "mcp.py", "cli.py", "report.py", "viewer"}
    core = [p for p in PKG.rglob("*.py") if not outside & set(p.relative_to(PKG).parts)]
    lines = sum(1 for p in core for line in p.read_text().splitlines() if line.strip())
    assert lines <= 800, lines
