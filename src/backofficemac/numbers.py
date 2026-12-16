"""Numbers: CSV <-> .numbers through AppleScript, run over the control plane (sb.run).

    await seed_table(sb, csv_remote, dst_remote)    # open the CSV in Numbers, save as dst (.numbers), remove the CSV
    await export_table(sb, src_remote, csv_remote)  # quit Numbers, open src, export its table as CSV
    await contacts_answered(sb)                     # the VM has a Contacts decision for Numbers (ADR0029)
Remote paths are relative to the guest home (~). seed_table and export_table raise RuntimeError on failure.
"""

from __future__ import annotations

import shlex

# Numbers is sandboxed: it may only read files the user opened. An AppleScript `open` doesn't count
# and is denied, but opening through Launch Services (`open -b`) does, so files go in that way and
# the script works on the document that opened.
WAIT = """on run argv
    tell application "Numbers"
        repeat 40 times
            try -- a Numbers that is still launching doesn't answer yet
                if (count documents) > 0 then exit repeat
            end try
            delay 0.5
        end repeat
        set d to document 1
"""

SEED = WAIT + """        save d in (POSIX file (item 1 of argv))
        close d saving no
    end tell
end run"""

EXPORT = WAIT + """        export d to (POSIX file (item 1 of argv)) as CSV
        close d saving no
    end tell
end run"""


async def _osascript(sb, script: str, src: str, dst: str) -> None:
    src, dst = (f'"$HOME"/{shlex.quote(p)}' for p in (src, dst))
    # A Numbers launched right after boot can open the file yet never answer about documents
    # (-1708/-1728) for its whole life: quit it and try again, up to 3 times.
    run = f"open -b com.apple.Numbers {src} && osascript -e {shlex.quote(script)} {dst} && exit 0"
    code, out = await sb.run(f"for i in 1 2 3; do {run}; killall Numbers; sleep 2; done; exit 1", timeout=180)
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


async def contacts_answered(sb) -> bool:
    """Numbers asks for Contacts the first time it opens a document. Unanswered, that prompt covers
    the agent's first document and the agent can't click it, so the golden VM answers it (ADR0029)."""
    db = '"$HOME/Library/Application Support/com.apple.TCC/TCC.db"'
    q = "select count(*) from access where service='kTCCServiceAddressBook' and client='com.apple.Numbers'"
    _, out = await sb.run(f'sqlite3 {db} "{q}"')
    return out.strip() == "1"
