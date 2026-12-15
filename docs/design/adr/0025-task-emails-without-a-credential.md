---
id: adrs-adr0025
title: 'ADR0025: How Mail in the VM gets fund_update’s emails'
description: Architecture Decision Record (ADR) for choosing between a scoped read-only key and local email files
status: Pending
---

## Context

`fund_update` asks the agent to read emails in Mail. ADR0018 seeds them into an AgentMail inbox from the host, and the plan was for Mail in the VM to read that inbox over IMAP. But IMAP needs a password inside the VM, and for AgentMail that password is an API key. Nobody, human or agent, should script a credential into Mail. And the user has to type it in by hand during every golden rebuild, which is now monthly (ADR0015). The preferred fix is the user's call: a separate read-only key scoped to that inbox, typed into Mail by the user (option 1' in ADR0018), or this fallback, which needs no account at all. The original spec already named this kind of fallback: "emails as files, recorded as a limit".

What a throwaway clone of `bom-golden` showed (2026-12-15, macOS 26.5, Mail 16.0):

- `open -a Mail ~/Mail/q3.eml` on a plain RFC 822 file (From with a display name, Subject, Date, text body) launches Mail and brings it to the front.
- With no account, Mail opens its main window as "Inbox (Read Only)", with an **Add Account** sheet over it (an email field, "choose from a list", Cancel) and a "Mail Notifications" banner. The `.eml` viewer window wasn't visible behind the sheet. We didn't dismiss the sheet to check.
- Mail's data lives in `~/Library/Mail/V10` (`MailData/Envelope Index`). There's no `Mailboxes` folder until a local mailbox exists. The control-plane shell can write there, so there's no privacy block for setup.

## Decision

Pending: the user picks one. Neither has been built.

**Option 1': a read-only key scoped to the inbox, typed in by hand.** The user creates a second AgentMail key that can only read `backofficemac@agentmail.to`. During each golden rebuild, the user adds that inbox to Mail as an IMAP account, typing the key in as its password. The host key stays on the host and still does the seeding (ADR0018). The golden build gains one manual step, and the manual has to say so.

**Option 2: local email files, no account.** Setup writes each email in `mail.json` as an `.eml` file in the VM, then gets it into a local "On My Mac" mailbox. That could be Mail's AppleScript `import Mail mailbox` from an mbox, or, as a last resort, opening each file with `open -a Mail`. The golden build gains one step: open Mail once, click Cancel on Add Account, and answer the notifications banner. `mail.py` (the other session's file) would gain an `.eml` writer next to the AgentMail seeder, chosen by config.

The grader doesn't change under either option.

## Consequences

Option 1':
- It tests real delivery over IMAP, which is what the AgentMail design was for.
- The read-only key ends up in the VM, where an agent could find it. It only opens the inbox the task already asks the agent to read, and grading labels are never in mail, so the two planes (ADR0006) still hold.
- The user types a credential at every golden rebuild, which is now monthly (ADR0015). Episodes also depend on AgentMail's permissions (today's key can't delete, per ADR0018) and on how fast mail arrives.
- Not yet measured: whether Mail reads AgentMail over IMAP at all, how quickly new mail shows up, and whether the per-send sender name survives.

Option 2:
- No credential anywhere, no network, and the same emails every run.
- It stops testing real delivery. We'd record that as a limit.
- Still to test before any code: whether Mail keeps working with no account across launches, whether an mbox import lands in "On My Mac" with sender names, and whether opened `.eml` windows survive the first-run sheet.
