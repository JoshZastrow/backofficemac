# Spike: risks and measurements (WP-3, WP-3d)

The spike's open questions, moved here from the spec (v7). Measured numbers are added by WP-3d from `bom report` output (ADR0024), never by hand.

## Risks

1. The path from golden to episode VM. Answered in `sandbox.py`: Lume HTTP clone + run with the token share, then cua-spacesd over gRPC (v4).
2. Numbers launches without an App Store sign-in in the VM. Answered (v5): App Store sign-in doesn't work in a VM, and a copy of the host's Numbers runs. It needs macOS 26, so the base image is `ghcr.io/trycua/macos:26`.
3. AppleScript CSV↔Numbers works via `shell.run` (Automation permission).
4. AgentMail: the API shows a self-sent message as received 7–10 s after sending (2 sends). Clearing needs `message_delete`; sender names need `inbox_update` (a custom `From` header is dropped). Retired by ADR0025: the emails are now files in the VM, and AgentMail is gone.
5. Screenshot size. Measured 1024x768 with no Retina scaling on the macOS 15 image, and again on macOS 26.5.2 (scale 1.0).
6. Fork+boot time, and whether a stopped VM frees its slot.

## Measurements

Source: `results/2026-12-15-invoice/run.json` (`bom report`, 19 invoice Episodes on one host, 2026-12-15), plus `bom report` on subsets of the same folders. Seconds, p50 / p95. Analysis: `results/analysis.md`.

| phase | all 19 (run.json) | 12 oracle/noop, one at a time | 2 oracles at once | 3 Claude Code agents |
|---|---|---|---|---|
| fork + boot (`provision_s`) | 28.7 / 56.8 | 28.1 / 30.9 | 56.1 / 56.8 | 33.4 / 50.1 |
| setup (`setup_s`) | 28.9 / 32.0 | 29.1 / 32.0 | 8.8 / 30.7 | 7.0 / 29.6 |
| agent (`agent_s`) | 1.4 / 111.6 | 1.2 / 2.1 | 2.0 / 3.1 | 77.5 / 111.6 |
| collect: export + judge (`collect_s`) | 4.6 / 181.2 | 4.5 / 5.0 | 4.6 / 6.8 | 5.4 / 5.6 |

- Setup falls into two clusters, 6.4–9.2 s and 28.9–32.0 s. The slow one is a cold first Numbers launch: one attempt that takes about 24 s. An earlier reading here, a failed launch plus one retry, was wrong (assumption A22, `results/analysis.md`).
- Collect's p95 is the two tamper Episodes (181 s and 131 s). Every other collect took at most 6.8 s.
- Teardown (VM stop + delete, after `ended`), from `bom episode`'s output: 7.5 / 8.3 (n=13).
- Wall per Episode, from the same output: 71.2 / 74.2 for 12 one at a time.
- Two VMs at once: 2 Episodes in 105 s, 1.35× one slot. Each boot slowed to 56 s.
- Masked: 0 of 19.
- Risk 6 is half answered: fork + boot takes 28 s alone and 56 s when two boot together. Whether a stopped clone holds a slot is still unmeasured.
