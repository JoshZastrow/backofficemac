---
id: adrs-adr0001
title: 'ADR0001: Simple Unix rules for the code'
description: Architecture Decision Record (ADR) for the design rules every module follows
status: Complete
---

## Context

We wanted a team of agents building pieces in parallel, and we wanted to trust the rewards. Both get hard fast if modules reach into each other or if you need a real Mac VM just to test a grader. A VM takes a minute to boot, so any test that needs one basically never gets run.

## Decision

We will follow a short set of Unix-style rules, written down in `CLAUDE.md`:

- An episode is a folder, and text is the record: TOML, CSV, JSONL, JSON.
- Pure core, thin shell. Only `setup`, `act` and `collect` ever touch the VM, so every reward path is testable without one.
- Two planes that never cross (ADR0006).
- Cattle, not pets: clone a VM, use it, delete it. Never repair one.
- Offload, don't build. We own the interfaces, not the plumbing.
- Keep it small: the core stays under 800 lines, and a test checks that.

## Consequences

- The fast test suite covers grading, limits, masking and tampering with no VM at all. That's paid off every day.
- The rules do cost something. A hard line cap can make you hesitate before a fix you actually need, and a strict rule like the event-log fold (ADR0010) costs a bit of speed.
- We kept the cap honest by drawing the line around the environment itself: task templates, the repo's own rubric grader and the MCP adapter live outside it. Tests enforce the import rules and the cap, so the rules don't quietly rot.
