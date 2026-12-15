---
id: adrs-adr0025
title: 'ADR0025: Task emails in the VM without a credential (fallback for fund_update)'
description: Architecture Decision Record (ADR) for how Mail in the VM could show fund_update's emails with no account
status: Pending
---

## Context

`fund_update` asks the agent to read emails in Mail. ADR0018 seeds them into an AgentMail inbox from the host, and the plan was for Mail in the VM to read that inbox over IMAP. But IMAP needs a password inside the VM, and for AgentMail that password is an API key. Nobody, human or agent, should script a credential into Mail. And the user has to type it in by hand during every golden rebuild, which is now monthly (ADR0015). The preferred fix is the user's call: a separate read-only key scoped to that inbox, typed into Mail by the user (option 1' in ADR0018), or this fallback, which needs no account at all. The original spec already named this kind of fallback: "emails as files, recorded as a limit".

What a throwaway clone of `bom-golden` showed (2026-12-15, macOS 26.5, Mail 16.0):

- `open -a Mail ~/Mail/q3.eml` on a plain RFC 822 file (From with a display name, Subject, Date, text body) launches Mail and brings it to the front.
- With no account, Mail opens its main window as "Inbox (Read Only)", with an **Add Account** sheet over it (an email field, "choose from a list", Cancel) and a "Mail Notifications" banner. The `.eml` viewer window wasn't visible behind the sheet. We didn't dismiss the sheet to check.
- Mail's data lives in `~/Library/Mail/V10` (`MailData/Envelope Index`). There's no `Mailboxes` folder until a local mailbox exists. The control-plane shell can write there, so there's no privacy block for setup.

## Decision

Pending. If the user picks this fallback, here's the proposal. Setup writes each email in `mail.json` as an `.eml` file to a folder in the VM, then imports them into a local "On My Mac" mailbox. That could be Mail's AppleScript `import Mail mailbox` from an mbox, or opening each file with `open -a Mail` as a last resort. Either way, the agent finds them in Mail like normal mail. The golden build adds one step: open Mail once, click Cancel on Add Account, and answer the notifications banner. The grader doesn't change. `mail.py` (the other session's file) would gain an `.eml` writer next to the AgentMail seeder, chosen by config.

## Consequences

- No credential anywhere, no network, and the same emails every run. Episodes stop depending on AgentMail's permissions and delivery delay.
- It stops testing real mail delivery, the very thing the AgentMail design was for. We'd record that as a limit.
- The person building the golden VM does one more step in Mail.
- Still to test before any code: whether Mail keeps working with no account across launches, whether an mbox import lands in "On My Mac" and shows sender names, and whether the opened `.eml` windows survive the first-run sheet.
