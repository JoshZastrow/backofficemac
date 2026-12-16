---
id: adrs-adr0029
title: 'ADR0029: The golden VM answers Numbers’ Contacts prompt'
description: Architecture Decision Record (ADR) for answering Numbers' Contacts permission prompt once, by hand, in the golden image
status: Complete
---

## Context

In UAT 2 (episode `invoice-0-798ff663`), the agent opened `Ledger.numbers` and macOS showed "Numbers would like to access your Contacts", which Numbers uses for its participant list. The agent tried three clicks on Don't Allow, and cua-spacesd refused each one: the point is over Numbers' window, and Numbers isn't the front app. Escape and Return did nothing either, so the agent never submitted. That breaks design rule 6, because the agent was scored for something it couldn't cause. The two tamper episodes took 131 s and 181 s to collect, and the second hit the 180 s export limit. That fits an AppleEvent waiting behind the same prompt, but collect takes no screenshot, so it isn't proven.

What a clone of `bom-golden` showed (2026-12-15, Numbers 16.0, macOS 26.5):

- The golden VM's user TCC database has no `kTCCServiceAddressBook` row for `com.apple.Numbers`. It does have the screen and automation approvals.
- **The prompt shows up the first time Numbers saves a document or opens a `.numbers` file**, for example during setup's `seed_table` (open a CSV, save it as `.numbers`), which it blocked in the probe. Only opening a CSV doesn't trigger it (seen in the rebuild).
- Its owner is UserNotificationCenter, which becomes the front app. cua-spacesd still refuses clicks over it, because it sees Numbers' window under the point (the same as the screen-access prompt in ADR0015).
- **Space answers it, because Don't Allow has the focus.** TCC then records `kTCCServiceAddressBook | com.apple.Numbers | auth_value 0 (denied) | auth_reason 2 (user choice)`, and the prompt doesn't come back. After that, seed took 3.1 s, opening the document showed no prompt, and export took 3.8 s.
- The control plane can read both TCC databases with `sqlite3`, so a check needs no agent and no screenshot.
- The golden build never hit this prompt, because it opened Numbers without a document and the round trip ran after the person was done.

## Decision

After the person presses Return, the golden build saves a test document in Numbers, which brings up the prompt while the person is still at the window. `bom install` and the manual say: "When Numbers asks to access your Contacts, click Don't Allow." The build checks TCC with `numbers.contacts_answered(sb)` every 2 s for up to 5 minutes. Once there's a decision, it quits Numbers and runs its round trip on a fresh CSV. With no decision, it stops with "Run bom install again". That deletes the half-built golden VM, as for any failed build. `pytest -m vm` gets `test_golden_has_answered_numbers_contacts_prompt`, so a golden image without the decision fails before any episode runs.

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
- Golden rebuild, 2026-12-15, with the user at the window. It took three attempts, each with a lesson:
  1. `open -b com.apple.Numbers` right after unpacking Numbers failed: Launch Services hadn't registered the app yet. The build now opens it by path.
  2. Opening the CSV with the app didn't bring up the prompt, so the person never saw it. I then triggered it by hand (a save and a reopen) and deleted my extra file. The build's round trip then failed three times with "Can't get document 1" (-1728), and the half-built golden was deleted. My own steps in the VM most likely left Numbers in a bad state. That's why the build now triggers the prompt itself and waits for the answer.
  3. As described above: the person clicked Allow (screen access) and Don't Allow (Contacts), install printed "ready", and `~/BackOfficeMac/bom-golden.build` reads 2.
- `uv run pytest -m vm tests/test_vm.py` on the new golden: 9 passed in 153 s, including `test_golden_has_answered_numbers_contacts_prompt`.
- The new golden's screen-access approval runs out 30 days after the build, around 2027-01-14 (ADR0015).
- Revisited (2026-12-16): the sweep on build 2 confirms the fix. 9 Episodes, including 6 Claude Code runs on invoice and fund_update seeds 0–2, met no Contacts prompt, and every collect took at most 5.5 s, against four of 129–181 s before (`results/2026-12-15-agent-sweep/run.json`, `results/analysis.md`).
