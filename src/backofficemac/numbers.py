"""Numbers: CSV <-> .numbers through AppleScript, run over the control plane (sb.run).

    await seed_table(sb, csv_remote, dst_remote)    # open the CSV in Numbers, save as dst (.numbers), remove the CSV
    await export_table(sb, src_remote, csv_remote)  # quit Numbers, open src, export its table as CSV
Remote paths are relative to the guest home (~). Both raise RuntimeError on failure.
"""

from __future__ import annotations

import shlex

SEED = """on run argv
    tell application "Numbers"
        set d to open (POSIX file (item 1 of argv))
        save d in (POSIX file (item 2 of argv))
        close d saving no
    end tell
end run"""

EXPORT = """on run argv
    tell application "Numbers"
        set d to open (POSIX file (item 1 of argv))
        export d to (POSIX file (item 2 of argv)) as CSV
        close d saving no
    end tell
end run"""


async def _osascript(sb, script: str, *paths: str) -> None:
    args = " ".join(f'"$HOME"/{shlex.quote(p)}' for p in paths)
    code, out = await sb.run(f"osascript -e {shlex.quote(script)} {args}", timeout=120)
    if code != 0:
        raise RuntimeError(f"osascript failed ({code}): {out.strip()}")


async def seed_table(sb, csv_remote: str, dst_remote: str) -> None:
    await _osascript(sb, SEED, csv_remote, dst_remote)
    await sb.run(f'rm -f "$HOME"/{shlex.quote(csv_remote)}')


async def export_table(sb, src_remote: str, csv_remote: str) -> None:
    # Quit first so no dialog or unsaved state the agent left can block the export.
    await sb.run("killall Numbers; sleep 1")
    await sb.run(f'mkdir -p "$(dirname "$HOME"/{shlex.quote(csv_remote)})"')
    await _osascript(sb, EXPORT, src_remote, csv_remote)
