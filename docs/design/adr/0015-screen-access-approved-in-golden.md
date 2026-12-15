---
id: adrs-adr0015
title: 'ADR0015: A person approves screen access once, in the golden VM'
description: Architecture Decision Record (ADR) for the macOS screen-access prompt that took the agent's input
status: WIP
---

## Context

Even with the click fix in ADR0014, typed text never reached TextEdit on a fresh clone of `bom-base`. Screenshots after each step showed why. The first screenshot makes macOS 26 ask whether "Cua Spacesd" may skip the system's window picker and record the screen directly. That dialog comes to the front and takes every click and keystroke until someone answers it. Nobody ever answered it in `bom-base`, so every clone asks again, mid-episode, with no person there.

`bom install` made this worse, quietly: the golden build never took a screenshot, so the prompt never showed up while a person was at the VM window. The golden VM would have shipped with the same problem.

We considered:

1. **Approve it by script**, by editing the privacy databases. They're protected by System Integrity Protection, and it's exactly the kind of hack we said no to.
2. **Have the sandbox click Allow itself.** That's our own process approving its own permission prompt with synthetic clicks. macOS may well block it, and if it didn't, we'd have built a way around a privacy control.
3. **Ask the person who builds the golden VM to click Allow.** They're already there for the App Store sign-in.

## Decision

We will take option 3. `build_image` takes a screenshot as soon as the golden VM boots, so macOS asks right then. The first of the on-screen steps (and step 4.2 in the manual) says: if a box asks to let Cua Spacesd access your screen, click Allow. Clones of `bom-golden` inherit the approval.

## Consequences

- One more click in the install guide, at the moment the person is already at the VM window.
- Nothing in our code gets around a macOS privacy prompt.
- Still open, and not checked: we believe recent macOS versions ask again for this kind of access every few weeks. Clones copy the approval date, so the golden VM might need rebuilding about monthly. The VM tests are how we'd notice.
- Still open: an episode that hits the prompt is a host failure, not the agent's fault, so by ADR0008 it should be masked, not scored 0. Today nothing detects it. A cheap check after the first screenshot in `reset` would be to ask whether the front app is `UserNotificationCenter`.
- The status moves to Complete once a golden VM built this way passes `uv run pytest -m vm`.
