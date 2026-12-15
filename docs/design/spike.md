# Spike: risks and measurements (WP-3, WP-3d)

The spike's open questions, moved here from the spec (v7). Measured numbers are added by WP-3d from `bom report` output (ADR0024), never by hand.

## Risks

1. The path from golden to episode VM. Answered in `sandbox.py`: Lume HTTP clone + run with the token share, then cua-spacesd over gRPC (v4).
2. Numbers launches without an App Store sign-in in the VM. Answered (v5): App Store sign-in doesn't work in a VM, and a copy of the host's Numbers runs. It needs macOS 26, so the base image is `ghcr.io/trycua/macos:26`.
3. AppleScript CSV↔Numbers works via `shell.run` (Automation permission).
4. AgentMail: the API shows a self-sent message as received 7–10 s after sending (2 sends). Clearing needs `message_delete`; sender names need `inbox_update` (a custom `From` header is dropped). Still to measure: how quickly Mail in the VM shows it.
5. Screenshot size. Measured 1024x768 with no Retina scaling on the macOS 15 image, and again on macOS 26.5.2 (scale 1.0).
6. Fork+boot time, and whether a stopped VM frees its slot.

## Measurements

Pending: WP-3d (spec, Evidence plan E3).
