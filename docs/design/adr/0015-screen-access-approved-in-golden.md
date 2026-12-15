---
id: adrs-adr0015
title: 'ADR0015: A person approves screen access once, in the golden VM'
description: Architecture Decision Record (ADR) for the macOS screen-access prompt that took the agent's input
status: Complete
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
- Measured on the first real golden build: the approval lasts 30 days. macOS keeps it in `~/Library/Group Containers/group.com.apple.replayd/ScreenCaptureApprovals.plist` under `com.trycua.cua-env-driver`, with `kScreenCapturePrivacyHintPolicy` = 2,592,000 seconds. Clones copy that file, so **`bom-golden` has to be rebuilt every 30 days**, or every episode meets the prompt again.
- The prompt doesn't always come right away. In that build it showed up minutes after the first screenshot, behind Numbers' welcome screens. The steps now say "whenever a box asks…", not "first".
- Answering it by hand: when the prompt is the front app, Return picks Allow. When another app is in front, a click on Allow works.
- The golden build also brings a second macOS prompt, "Cua Spacesd wants access to control Numbers", when the AppleScript first runs. It's a permanent approval (in the TCC database), and clones inherit it too. Allow is the default button there, but the keyboard focus sits on Don't Allow, so Space would refuse it.
- Still open: an episode that hits the prompt is a host failure, not the agent's fault, so by ADR0008 it should be masked, not scored 0. Today nothing detects it. The cheap check we had in mind (is the front app `UserNotificationCenter` right after the first screenshot?) would miss it, since the prompt can come minutes later. And the plist's hint date is written before anyone answers, so it doesn't prove approval either. Until there's a reliable signal, the 30-day rebuild is the guard. `bom install` could warn when `bom-golden` is older than about 25 days.
- The status moves to Complete once a golden VM built this way passes `uv run pytest -m vm`.
