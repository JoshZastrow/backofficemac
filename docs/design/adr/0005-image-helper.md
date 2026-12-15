---
id: adrs-adr0005
title: "ADR0005: Talk to whatever helper the base image ships"
description: Architecture Decision Record (ADR) for how sandbox.py reaches inside the VM, and how we got it wrong once
status: Complete
---

## Context

To screenshot and click inside macOS, a program needs the screen-recording and accessibility permissions, and macOS only grants those through dialogs a person clicks. cua's base images come with a small helper already running in the desktop session with both permissions granted. We didn't write it and don't want to. The catch is that the helper belongs to the image, not to us.

Here's what actually happened, because the first version of this ADR told it wrong:

1. **The docs said one thing.** Before we booted anything, cua's docs said the old helper, `computer-server` (WebSocket, port 8000), was removed in October 2026 in favour of `cua-spacesd` (gRPC, port 3211). So the first `sandbox.py` draft used `cua-spacesd` through cua's SDK.
2. **The macOS 15 image said another.** When the spike booted a real VM, the macOS 15 image was still running `computer-server` on port 8000, and the SDK no longer spoke that protocol. So we dropped the SDK and wrote a small WebSocket client for port 8000. We didn't pick it on its merits. It was simply what that image ran.
3. **The image change pulled the rug.** We moved to macOS 26 for Numbers (ADR0004) and never re-checked the helper. The macOS 26 image doesn't have `computer-server`. Port 8000 is closed, and the only cua service is `cua-spacesd` on 3211, which also wants a bearer token before it'll answer. `bom install` sat waiting for port 8000 for five minutes and gave up. A throwaway VM confirmed all of this.

The first version of this ADR said we skipped the SDK because it was "a larger dependency and one more layer". That reason was written after the fact. The real one was step 2.

## Decision

We will talk to whatever helper the base image ships, and only from `sandbox.py`. On the macOS 26 image that's `cua-spacesd` over gRPC on port 3211, through cua's own client (`cua`, pinned to 0.31.x). When we boot a clone, we generate a fresh token and hand it to the guest through a shared folder that the guest's start script reads, then connect with it. VM lifecycle (clone, run, stop, delete) stays on Lume's local HTTP API.

## Consequences

- No one clicks permission dialogs, and we still write no in-guest code. That's the "offload, don't build" rule doing its job.
- We dropped our own WebSocket client. It worked on macOS 15 and on nothing newer.
- Now we depend on cua's SDK and on its token handshake. An SDK release can break us, so the version is pinned to 0.31.x.
- The bigger lesson: **the base image decides which helper we talk to.** Any time the image changes, run the VM tests (`uv run pytest -m vm`) before anything else. They boot a clone and check that the helper answers, using a tiny TextEdit task that needs no Numbers.
- The blast radius stays small: only `sandbox.py` talks to the VM (contract C4), and the fast tests use a fake sandbox backed by a folder. The `cua-spacesd` port changed that one file and nothing customer-facing.
- The port is on `main` (commit `e47b6fb`). The decisions underneath it have their own ADRs: the token handoff (ADR0013), click delivery (ADR0014), the screen-access prompt (ADR0015) and the tests (ADR0016).
