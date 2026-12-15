---
id: adrs-adr0029
title: 'ADR0029: The golden VM answers Numbers’ Contacts prompt'
description: Architecture Decision Record (ADR) for answering Numbers' Contacts permission prompt once, by hand, in the golden image
status: WIP
---

## Context

In UAT 2 (episode `invoice-0-798ff663`), the agent opened `Ledger.numbers` and macOS showed "Numbers would like to access your Contacts", which Numbers uses for its participant list. The agent tried three clicks on Don't Allow, and cua-spacesd refused each one: the point is over Numbers' window, and Numbers isn't the front app. Escape and Return did nothing either, so the agent never submitted. That breaks design rule 6, because the agent was scored for something it couldn't cause. The two tamper episodes took 131 s and 181 s to collect, and the second hit the 180 s export limit. That fits an AppleEvent waiting behind the same prompt, but collect takes no screenshot, so it isn't proven.

What a clone of `bom-golden` showed (2026-12-15, Numbers 16.0, macOS 26.5):

- The golden VM's user TCC database has no `kTCCServiceAddressBook` row for `com.apple.Numbers`. It does have the screen and automation approvals.
- **The prompt shows up the first time Numbers opens any document**, even the CSV that setup seeds. In the probe it blocked `seed_table` itself, which failed with no output.
- Its owner is UserNotificationCenter, which becomes the front app. cua-spacesd still refuses clicks over it, because it sees Numbers' window under the point (the same as the screen-access prompt in ADR0015).
- **Space answers it, because Don't Allow has the focus.** TCC then records `kTCCServiceAddressBook | com.apple.Numbers | auth_value 0 (denied) | auth_reason 2 (user choice)`, and the prompt doesn't come back. After that, seed took 3.1 s, opening the document showed no prompt, and export took 3.8 s.
- The control plane can read both TCC databases with `sqlite3`, so a check needs no agent and no screenshot.
- The golden build never hit this prompt, because it opened Numbers without a document and the round trip ran after the person was done.

## Decision

The golden build opens a document (`bom/t.csv`) instead of the bare app, so the prompt shows up while the person is at the screen. `bom install`'s steps and the manual add: "When Numbers asks to access your Contacts, click Don't Allow." Before its round trip, the build checks TCC with `numbers.contacts_answered(sb)` and stops with "Run bom install again" if there's no decision. That deletes the half-built golden VM, as for any failed build. `pytest -m vm` gets `test_golden_has_answered_numbers_contacts_prompt`, so a golden image without the decision fails before any episode runs.

We chose Don't Allow because nothing in the tasks needs Contacts. A denial is also the privacy-preserving answer.

We rejected two alternatives:
- **Pressing Space from the control plane during setup or the build.** It works, but it has to guess which prompt is in front. Space on the automation prompt would pick Don't Allow and break every episode.
- **Writing the TCC row directly.** The user TCC database is protected, and writing it is the kind of security change we leave to a person.

## Consequences

- One more manual click at each golden build, the fifth for Numbers (ADR0026 tracks how these add up).
- The decision lives in the golden image and every clone inherits it, so episodes never see the prompt.
- Today's `bom-golden` doesn't have it: the new VM test fails on it until the next rebuild, which is due before 2027-01-14 anyway (ADR0015).
- `bom install` used to skip the build whenever a golden VM existed, so an image from before this step would have passed silently. Now a passing build writes its build number (`GOLDEN_BUILD`, now 2) to `~/BackOfficeMac/<golden>.build` on the host. When the golden VM exists but that file is missing or older, install says the image is out of date and, after the person presses Return, deletes only that VM and rebuilds it. That check needs no boot. Bump `GOLDEN_BUILD` whenever the build gains a step an existing image lacks. It can't see changes made inside the VM by hand.
- Still open: masking an episode when any system prompt is in front (ADR0015's open item). A new macOS or Numbers version could add another prompt, and this check only covers this one.

## Verification

- `uv run pytest`: 158 passed, VM tests deselected. `tests/test_install.py` runs the build and install against fakes: an unanswered prompt stops the build and deletes the half-built golden VM, a passing build writes the marker, an unmarked golden VM is rebuilt after Return, and a current one is left alone.
- Probe on a clone (above): the prompt reproduced, Space answered it, the TCC row appeared, and the prompt didn't come back for seed, open and export.
- Not yet run: a golden rebuild with the new step, then `pytest -m vm` on it. Status stays WIP until both pass.
