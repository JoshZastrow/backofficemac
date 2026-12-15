---
id: adrs-adr0025
title: 'ADR0025: fund_update’s emails are files in the VM'
description: Architecture Decision Record (ADR) for giving fund_update its emails as files instead of an AgentMail inbox
status: Complete
---

## Context

`fund_update` asks the agent to read fund emails and copy their Q3 values into Numbers. ADR0018 sent those emails to an AgentMail inbox from the host, and the plan was for Mail in the VM to read that inbox over IMAP. That has three problems:

- IMAP needs a password inside the VM, and for AgentMail the password is an API key. We don't script a credential into Mail, so a person would type it in at every golden rebuild, which is now monthly (ADR0015).
- There's one inbox for every VM. Two `fund_update` episodes at once would clear each other's mail.
- Our key can't delete messages (ADR0018), so every episode was masked.

We weighed two ways out: (1') a read-only key scoped to the inbox, typed in by hand, or (2) the emails as local files with no account. The user picked the local files, then the smallest version of it, given the deadline.

What a throwaway clone of `bom-golden` showed (2026-12-15, macOS 26.5, Mail 16.0):

- **Importing works.** A plain mbox at `~/bom/Funds.mbox/mbox`, imported with `tell application "Mail" to import Mail mailbox at POSIX file …`, lands under On My Mac → Import → Funds. Sender names and subjects are intact, and the messages are stored as `.emlx` under `~/Library/Mail/V10/<uuid>/Import.mbox/`. It needs a one-time "Cua Spacesd wants access to control Mail" approval.
- **Mail won't stay open without an account.** With no account, Mail shows the Add Account sheet at every launch. Cancel or Escape quits Mail, so an agent never gets to the imported mail.
- **An account can't be added without a password.** Mail's AppleScript can't create one (`make new imap account` fails with -10000). The sheet's "Other Mail Account" form needs a name, an address and a password, and its Continue stays disabled for an address it can't look up. We stopped there: we don't type passwords, not even made-up ones.
- **Quick Look can't show an `.eml`.** On a second clone, Space on an `.eml` in Finder spun for over 20 seconds without rendering. Its previewer is presumably Mail's. A double-click opens Mail, which stops at Add Account. The same bytes saved as `.txt` show at once in Quick Look, and a double-click opens them in TextEdit.

## Decision

`fund_update`'s `make` writes each email as an RFC 822 message (headers and body) to `guest/Documents/Mail/`, saved as `.txt` so Quick Look and TextEdit both show it. The files are named in arrival order (`01 Northwind Growth Fund - Q3 update.txt` … `06 Correction - … Q3.txt`). Each has a `Date` five hours after the one before, the correction is last, and the body is plain 7-bit text so any viewer shows it as is. The setup step that already uploads every guest file carries them into the VM. The instruction tells the agent to select an email in Finder and press Space (Quick Look), or open it in TextEdit. Senders use the reserved `.example` domain.

AgentMail is gone: `mail.py`, its tests, `mail.json`, `seed_mail` in MacEnv, `[mail]` in `environment.toml`, the `agentmail` dependency and the boundary test that guarded it. The results leak scan skips `.example` addresses, because committed `fund_update` episodes carry the emails in `instance/`.

## Consequences

- No credential anywhere, no network and no shared inbox. The same seed gives the same emails, and they're covered by the instance digest like any guest file.
- Setup is no longer an effect of its own, so `fund_update` episodes stop being masked for mail.
- Recorded as a limit: the task tests reading emails and a correction, not using Mail. The emails are text files, not messages in a mail app; the agent sees the raw headers.
- To bring Mail back later: the person building the golden VM adds an offline placeholder account by hand, setup imports an mbox as above, and the instruction says Mail again. Still untested: whether Mail accepts an account it can't verify.
- The core shrinks by about 25 lines.

## Verification

- `uv run pytest`: 151 passed, 9 VM tests deselected. New: `test_fund_update_emails_are_text_files_with_the_correction_last` (seeds 0–2).
- `fund_update` 0 through MacEnv on the folder sandbox: oracle 1.0 (success), noop 0.0 (fail).
- Golden VM: `bom episode fund_update 0 --policy oracle` scored 1.0 (fund_update-0-3d6e09c7). That covers the upload, the seeding of Portfolio.numbers, the export and grading on a real VM.
- Golden VM clone: the uploaded files land in `~/Documents/Mail`. Quick Look of the correction saved as `.txt` shows its headers and "$48,836,000"; TextEdit shows the full email too.
