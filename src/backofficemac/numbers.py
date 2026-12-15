"""Numbers: CSV <-> .numbers through AppleScript, run over the control plane (sb.run).

    await seed_table(sb, csv_remote, dst_remote)    # open the CSV in Numbers, save as dst (.numbers), remove the CSV
    await export_table(sb, src_remote, csv_remote)  # quit Numbers, open src, export the first table as CSV
Remote paths are relative to the guest home (~).
"""

from __future__ import annotations


async def seed_table(sb, csv_remote: str, dst_remote: str) -> None:
    raise NotImplementedError("WP-3")


async def export_table(sb, src_remote: str, csv_remote: str) -> None:
    raise NotImplementedError("WP-3")
