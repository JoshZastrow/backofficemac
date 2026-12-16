---
id: adrs-adr0002
title: 'ADR0002: Two tasks that end in one Numbers table'
description: Architecture Decision Record (ADR) for choosing invoice reconciliation and the quarterly fund update
status: Complete
---

The email part is superseded by ADR0025: the emails are files in the VM, and AgentMail is gone.

## Context

We needed two original tasks that look like real private-equity back-office work, with partial credit and seeds that actually change the problem. We had three candidates: invoice reconciliation, a quarterly fund update and a KYC checklist in Reminders. The KYC one was tempting because it only uses built-in apps, but realistic client files are painful to fake, and grading reminders is fuzzy.

## Decision

We will build invoice reconciliation and the quarterly fund update. Both end in a single Numbers table, so one export path and one grader core serve both.

- A seeded generator makes the files and the answer key together, so they can't disagree.
- Invoice: the seed changes the invoices, vendors, PDF layout, and which 3 to 5 ledger rows are wrong.
- Fund update: the seed changes the fund emails, and one email corrects an earlier one.
- For email we will use AgentMail. Each VM slot gets one inbox. Before every episode `mail.py` clears it and sends that instance's emails, and Mail in the golden VM reads it over IMAP. The inbox is added to Mail once, when the golden VM is built.

## Consequences

- Sharing one app means less app variety than three different apps would give. We traded that for one grader we can trust.
- AgentMail means an API key, and Mail takes a moment to pick up new messages.
- We looked at a personal mailbox like iCloud, but that puts an Apple ID password in the VM and every customer would need their own. We also looked at fund notices as files in Preview. That drops email entirely, but then the agent never touches Mail.
- Still open: `mail.py` is built (ADR0018), but the current key can't delete messages or set the sender name, so a real fund update episode is still masked until the key gets those permissions. Mail in the VM reading the inbox, and how fast it shows new mail, are unchecked VM items.
- Revisited 2026-12-15: ADR0025 closed the item above. The emails are files, AgentMail is gone, and fund_update is no longer masked. It ran on real VMs: oracle, noop and partial on seeds 0–2, and Claude Code at 1.0 on seeds 0–2 (`results/analysis.md`).
- Revisited (2026-12-16): both tasks are built and run on real VMs, so the status is Complete; the email part stays superseded. A third task, `invoice_hard`, ends in the same Numbers table and uses the same grader core (`grading.py`).
