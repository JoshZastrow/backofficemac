---
id: adrs-adr0016
title: 'ADR0016: Mock tests always, real-VM tests on request'
description: Architecture Decision Record (ADR) for how we test sandbox.py and the path from tool call to grade
status: Complete
---

## Context

The design rules say a reward path that needs a VM to test is a design bug, and the fast suite holds to that: it runs everything against a sandbox backed by a folder. But the port to `cua-spacesd` (ADR0005) changed the one file that the folder sandbox stands in for. The fake can't tell us whether real requests do the right thing in a real guest, and the last two bugs we found both lived exactly there: the refused click (ADR0014) and the screen prompt (ADR0015).

We also wanted to answer a direct question: can the same grader that scores tasks check the VM's state after a known sequence of tool calls?

## Decision

We will keep two layers.

1. **Mock tests (`tests/test_sandbox.py`), always on.** A fake guest records every call. The tests pin the exact request each `MacSandbox` method sends: the pointer JSON, key names, timeouts, uploads. They also cover `provision`'s token handling against a fake Lume. No VM, about a second.
2. **VM tests (`tests/test_vm.py`), marked `vm` and left out of a plain `uv run pytest`.** `uv run pytest -m vm` boots clones of `bom-golden`, or `bom-base` if there's no golden yet. It skips cleanly if Lume isn't running. It checks every sandbox operation on a live clone, then starts the real OpenEnv server and drives it with OpenEnv's own client. A stand-in task types a line into TextEdit and saves it, and `judge()`, the grader every task uses, scores the result from the VM's final state: 1.0 when the text is saved, 0.0 for a submit with no actions.

The stand-in task swaps Numbers for TextEdit through the same injection points the fast tests use (`seed_table`, `export_table`). That way it runs before anyone has installed Numbers. The test env also injects a sweep that does nothing, so a test run never deletes someone's VMs.

## Consequences

- The answer to the question is yes: the server test is exactly that, tool calls in and a grade judged from the VM out.
- The fast suite stays fast and VM-free, as the rules ask.
- The VM tests are slow (about three minutes, three clones) and need a Mac with Lume, so they don't run in CI. Run them after any change to `sandbox.py` and after any image change (ADR0005).
- Timing in a cold VM is uneven: TextEdit's first launch and first save can each take seconds. The tests poll for state ("is TextEdit in front?", "is the file non-empty?") instead of sleeping a fixed time.
- They don't cover Numbers. With a golden VM, `bom episode invoice 0 --policy oracle` (and `noop`) does, through the same `judge()`.
- On the first `bom-golden` (2026-12-15), all eight pass, twice in a row, about three minutes each run.
- The tests found one more trap, which is the test's own problem, not the agent's. TextEdit becomes the front app a moment before its window is drawn. A click in that moment lands on the wallpaper, macOS 26 then hides every window ("Click Wallpaper to Show Desktop Items"), and the keys typed next are lost. An agent looks at a screenshot before it clicks, so it never meets this. The direct tests now wait for the screen to change, then a few seconds more.
- With a golden VM: `bom episode invoice 0 --policy oracle` scores 1.0 and `--policy noop` scores 0.0, each in under 80 seconds (runs `invoice-0-0f86908e` and `invoice-0-7c455d72`).
