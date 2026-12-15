# Status

As of commit `e3fdfb0`, 2026-12-15. "Verified" means a test or a run we can point to. The fast suite gives 118 passed and 8 VM tests deselected (`uv run pytest`, run at this commit).

| Component | State | Evidence | How the rest gets done |
|---|---|---|---|
| Tasks and graders (invoice, fund_update) | Works, verified without a VM, including added rows and duplicate keys (ADR0019). Not yet run on real Numbers exports. | `test_graders`, `test_judge`, `test_contract`; ADR0007, ADR0019 | Grade the real-VM episodes (WP-4). |
| Episode log, MacEnv, OpenEnv server | Works, verified with the folder sandbox. | `test_episode`, `test_env` | Covered by real-VM episodes below. |
| `sandbox.py` on cua-spacesd | Built. 6 of 8 VM tests pass on a `bom-base` clone. The 2 typing tests wait on a golden VM. | `test_sandbox`, `test_vm`; ADR0005, ADR0016 | `uv run pytest -m vm` on the new golden VM. |
| Per-VM token | Works, verified. | `test_sandbox`, `test_vm`; ADR0013 | — |
| Foreground clicks | Built, not verified on a VM. | ADR0014 | Same VM test run. |
| Golden build (Numbers copied from host) | Built, not verified end to end. Needs a person at the VM. | `cli.py install`; ADR0015, ADR0017 | Run `bom install` with a person present, then `pytest -m vm`. |
| Numbers seed/export (AppleScript) | Built, not verified on macOS 26. | `numbers.py`; spike risk 3 | First oracle episode. |
| Real-VM episodes (WP-4) | Not done. | — | `bom episode invoice 0 --policy oracle` → 1.0, `noop` → 0.0. |
| fund_update email | Built and unit-tested; live sends work (7–10 s). Episodes still mask: the current key can't delete messages or set the sender name. | `mail.py`, `test_mail.py`; ADR0018 | Swap in a key with `message_delete` and `inbox_update`, rerun the smoke test, then check Mail in the VM. Solve one inbox per slot (scaling.md). |
| `bom mcp` | Works, verified against the fake sandbox. | `test_mcp`; ADR0011 | Real-VM check: WP-7 check 1. |
| Claude Code rollout | Not done. This is the rollout deliverable. | — | WP-7 check 1 on the golden VM, `--tools ""`. Grade must match `reward.json`. |
| `results/` and failure analysis | Not built. | No `results/` folder | Commit rollout episodes plus `analysis.md` (ended reason × label × failed checks). |
| Screen-prompt masking | Not built. | ADR0015 | After the first screenshot, check whether `UserNotificationCenter` is in front. If it is, mask the episode. |
| Scaling measurements (WP-3d) | Not measured. | — | Time clone→first frame, episode and teardown from `events.jsonl` over 10+ episodes. |
| Scaling design | Written, not tested. | scaling.md; ADR0021 | Fill in the inputs from WP-3d. |
| Claude Desktop extension (optional) | Not built. | WP-7 check 2 | MCPB bundle around `bom mcp`. |
| `backofficemac` VM account | Deferred by decision: keep `lume` for the take-home. | ADR0012 | Create the account in the golden build, move auto-login and the CUA service to it, delete `lume`, reboot once. |
| `examples/claude_harness.py` | Dropped. Claude Code through `bom mcp` is the rollout. | ADR0011 | Nothing: spec v6 removed it. A customer harness uses the OpenEnv client shown in the manual. |

## Numbers

| Quantity | Value | Source |
|---|---|---|
| Screenshot | 1024x768 PNG, scale 1.0 | Measured (spec v4) |
| Base image download | about 24 GB | ADR0003 |
| Numbers archive | about 850 MB | ADR0017 |
| VM test run | about 3 min, 3 clones | ADR0016 |
| Clone → first frame | pending: WP-3d | — |
| Episode duration | pending: WP-3d (capped at 1200 s by `environment.toml`) | — |
| Teardown | pending: WP-3d | — |
| Mask rate | pending: WP-3d | — |
| PNG size per step | pending: WP-3d | — |
