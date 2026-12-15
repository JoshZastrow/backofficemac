---
id: adrs-adr0017
title: "ADR0017: Numbers is copied into the golden VM from the customer's Mac"
description: Architecture Decision Record (ADR) for getting Numbers into a VM when the App Store won't sign in there
status: Complete
---

## Context

The plan (ADR0003) was that a person signs in to the App Store inside the golden VM and installs Numbers once. On the first real try the sign-in just failed. That's Apple's rule, not a bug: since macOS 15, a VM on Apple Silicon can sign in to an Apple Account, but not to the App Store, even with macOS 26 on both sides. Parallels documents the same limit and says VM software can't get around it. So no customer could ever finish our install.

Numbers only comes from the App Store. The customer's own Mac can get it there, though. Apple now ships it as "Numbers Creator Studio" (Numbers 16.0, same bundle id `com.apple.Numbers`, needs macOS 26.0 or later).

We looked at three ways forward: copy the Mac's Numbers into the VM, switch to a spreadsheet app with a direct download (LibreOffice Calc), or move to cloud Macs where the App Store works. Swapping the app changes the product (ADR0002), and cloud Macs were already turned down in ADR0003. So we tested the copy on a throwaway VM:

- A shared folder garbles the symlinks inside app frameworks ("Too many levels of symbolic links"), and the copied app came out invalid.
- One archive file (`ditto -c` on the host, `ditto -x` in the VM) arrives intact. Numbers then opens to its welcome screen and stays running, with no App Store sign-in.

## Decision

We will have the customer install Numbers on their Mac from the App Store, as step 1 of the install guide. `bom install` finds it in `/Applications` and packs it into one archive in a temp folder. It shares that folder read-only with the new golden VM (`provision`'s `share` argument, next to the token share from ADR0013), unpacks it to `/Applications/Numbers.app` and opens it. The person then clicks Allow for screen access (ADR0015) and Continue in Numbers, quits it, and presses Return. The CSV round trip proves it works before the golden VM is kept.

## Consequences

- The install works for a new customer, with no App Store step inside the VM. It's also shorter: no sign-in, and no code on a phone.
- Installing it as `Numbers.app` means the AppleScript (`tell application "Numbers"`), `killall Numbers` and the setup checks don't change.
- The customer needs Numbers on their own Mac first, and the guide says so up front. `bom install` stops with that instruction if it's missing.
- Our copy only matches what's on their Mac. Numbers in the golden VM never updates itself; rebuilding the golden VM picks up a newer one.
- The archive is about 850 MB and lives in a temp folder only while the golden VM is built.
- Apps reach the VM only through the hand-built golden image. ADR0026 records that choice and why it's the scaling bottleneck.
- Licensing: the App Store's terms cover Apple devices the customer owns or controls. We believe a VM on their own Mac counts, but nobody has checked that properly yet.
- The copied Numbers is still sandboxed. It may only read files a user opened, and an AppleScript `open` doesn't count: the kernel log shows `deny(1) file-read-data`, and Numbers says the CSV "can't be imported". Opening the file through Launch Services (`open -b com.apple.Numbers FILE`) does count, so `numbers.py` opens files that way and then scripts `document 1`. Save As and CSV export to other folders, `~/Documents` included, work after that.
- Numbers has two welcome screens on first launch. The second one's Continue accepts the Numbers Software License Agreement, so the person building the golden VM accepts it there. Until both are dismissed, a scripted `open` gets nothing back.
- The first golden VM built this way (2026-12-15) passed the build's own CSV → Numbers → CSV check, the eight VM tests, and an invoice oracle episode (1.0) and noop episode (0.0).
- A Numbers launched within about 20 seconds of boot can open the file, yet never answer questions about its documents or windows for the rest of its life (-1708, -1728), even though `version` answers. Episode setup hit this every time. So `numbers.py` quits Numbers and tries again, up to three times. The first retry fixes it.
