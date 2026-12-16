---
id: adrs-adr0026
title: 'ADR0026: Apps are seeded once, by hand, into the golden image, and that is our scaling bottleneck'
description: Architecture Decision Record (ADR) for how App Store apps like Numbers reach the VMs, and what that costs at fleet scale
status: Complete
---

## Context

Every episode needs two kinds of assets in the VM:

- **Task files**, like the ledger CSV, invoice PDFs and fund emails. They change with every seed. Setup uploads them from the instance folder over the control plane (ADR0006). That's a few KB to a few MB per episode, fully automatic, and it scales with nothing but bandwidth.
- **Apps**, like Numbers today, plus Preview, TextEdit and Finder, which ship with macOS. Plus whatever one-time state each app needs before an agent can use it: licence accepted, welcome screens dismissed, macOS privacy prompts answered.

Apps are the hard part, because the app we need comes from the App Store and macOS guards its first run. What we ran into building the first golden VM (ADR0015, ADR0017, ADR0025):

- **The App Store won't sign in inside a macOS VM on Apple Silicon.** That's Apple's rule, so nothing can be installed from the App Store in a VM, by a person or a script. Numbers only comes from the App Store. So `bom install` copies the build Mac's own Numbers in as one archive of about 850 MB (ADR0017).
- **First run needs a person.** Building the golden VM takes about five clicks inside it:
  - Allow screen access for the guest service. macOS keeps this approval for 30 days, so the current image expires on 2027-01-14.
  - Continue on Numbers' two welcome screens. The second one accepts the Numbers licence.
  - Allow on "Cua Spacesd wants access to control Numbers". This one is permanent and clones inherit it.
  - Every extra app adds its own. Mail added one more automation prompt, and on top of that it won't stay open without an account, which can't be added without a typed password (ADR0025).
- **Each app has quirks we only find on a real VM.** Numbers is sandboxed and only reads files opened through Launch Services. A Numbers launched just after boot never answers about its documents. Both were found in VM runs, not unit tests (ADR0017).

Options we weighed:

1. **Install apps per episode.** Impossible, since there's no App Store in the VM, and it would add minutes to every episode anyway.
2. **Switch to apps with a direct download** (LibreOffice instead of Numbers). This changes the product (ADR0002).
3. **Cloud Macs with the App Store working.** Already turned down in ADR0003.
4. **Build the apps into one golden image, by hand, once per image, and clone it for every episode.**

## Decision

We will seed apps, and all their one-time first-run state, only into the golden image. That's option 4.

- A person builds the image on one build Mac with `bom install`, which copies the App Store apps from that Mac and walks them through the prompts.
- The build checks itself (the CSV round trip, then `pytest -m vm`) before the image is kept.
- From then on it's cattle: every episode clones the image, setup uploads only task files, and the clone is deleted (ADR0003).
- An episode never installs, updates or configures an app.
- At fleet scale, the image is tagged and distributed with `lume push` / `lume pull` (ADR0021, `0005-scaling.md`). A score should name the image it ran on.

## Consequences

Good:

- Per-episode setup stays cheap and fully automatic: clone, boot, upload a few files. That's the part that runs thousands of times.
- The manual work happens once per image, not once per episode or per host.
- Everything app-specific is in one place you can check: `bom install` and its build check.

Bad: this is the scaling bottleneck, and it gets worse with each app we add.

- **A person is in the loop for every image build.** No build runs unattended, so neither CI nor a fleet controller can make a new image alone.
- **The image expires.** The 30-day screen-access approval means a rebuild at least monthly. Every clone of one image carries the same approval date, so the whole fleet hits the prompt on the same day. Episodes would then fail, or at best be masked, until a new image is pushed (ADR0015 open item: no reliable signal yet to mask them).
- **The apps are only as reproducible as the build Mac.** The image gets whatever Numbers that Mac has, and Numbers in the VM never updates itself. Two build Macs can make two different images. The image tag, not the app version, has to be the unit we pin and report.
- **The manual steps grow with each app.** Each new app (Mail, Pages, Keynote, a browser with a login) brings its own licence screen, automation prompt, sandbox rules and maybe an account. Mail already showed that an app can be unusable without state we can't seed safely.
- **Licensing is unchecked.** A copy of the customer's Numbers on their own Mac is probably fine. Pushing an image containing it to many hosts may not be (assumptions A8). Same for macOS VMs used for RL training (A6).
- **Size.** Each host pulls the full image, and Numbers alone is about 850 MB of it. Per-clone disk cost is unmeasured (WP-3d).

Mitigations and open items:

- Build check, already in place: the build's CSV round trip plus `pytest -m vm`. An image that fails is not kept.
- Not built: put the image tag in `reward.json`, and alert before the screen approval's expiry date. The date is readable from the VM's `ScreenCaptureApprovals.plist`.
- Not built: a check in setup that spots a system prompt in front and masks the episode (ADR0015).
- Worth investigating, all unverified for VMs:
  - Apple Business Manager with device-assigned app licences pushed by an MDM server, which installs App Store apps without an Apple Account sign-in.
  - Privacy (PPPC) configuration profiles to pre-approve automation prompts. We believe these can't pre-grant screen recording.
  - Either would remove some of the clicks, not all of them.
- For each new app, write down its first-run steps and quirks in an ADR before a task depends on it, the way ADR0017 and ADR0025 do for Numbers and Mail.

## Verification

- The golden VM was built this way on 2026-12-15 through `cli.install`. The build's CSV round trip passed, and the person's clicks were the ones listed in Context.
- On that image: `uv run pytest -m vm` passed 8/8 twice. The invoice oracle scored 1.0 and noop scored 0.0.
- Not verified: distributing the image to a second host, an image rebuild on a different build Mac, the fleet-wide expiry, MDM or PPPC, and licensing. Status stays WIP until the image tag is recorded and the first rebuild is done before the approval runs out.
- Revisited (2026-12-16): both are done. Golden build 2 replaced build 1 on 2026-12-15 (ADR0029), and each Episode's `episode_started` records the image as `build` ("build 2 @ <time>"), which `bom report` counts under `versions`. Status is Complete. Still not built: a warning before the approval expires, and masking a system prompt (ADR0015).
