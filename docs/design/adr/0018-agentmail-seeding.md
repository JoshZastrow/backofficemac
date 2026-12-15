---
id: adrs-adr0018
title: 'ADR0018: The slot inbox mails itself the fund emails'
description: Architecture Decision Record (ADR) for how mail.py fills the AgentMail inbox before a fund_update episode
status: WIP
---

Superseded by ADR0025: the emails are now files in the VM, and AgentMail is gone.

## Context

fund_update needs its 4 to 6 fund emails, plus one correction, waiting in Mail when the agent starts. ADR0002 chose AgentMail with one slot inbox per server, `backofficemac@agentmail.to`. MacEnv already calls `seed_mail(inbox, emails)` during reset, and a failure there masks the episode. Nothing filled that slot yet, so every fund_update episode was masked.

## Decision

We will have `mail.seed` delete every message in the inbox, then send each email from the inbox to itself. AgentMail takes the sender name from the inbox, not from the message, so before each send we set the inbox's display name to that email's `from_name`. MacEnv now uses this seeder by default. The key comes only from `AGENTMAIL_API_KEY` on the host. If it's missing, the error names the variable, never a value, and says that Claude Desktop doesn't load `~/.zshrc`.

## Consequences

- Good: 13 lines, and `agentmail` (pinned `>=2.0.31,<3`) is imported only by `mail.py`. The tests use a fake client, so they never touch the network.
- Bad: the key we have can list, read and send, but it can't delete messages or threads, relabel them, or rename the inbox. Each of those returns 403 `missing_permission`. So for now `seed` fails at the clear step, and fund_update episodes are still masked. They're masked, not scored 0, which is correct for a host failure. The fix is a key with `message_delete` and `inbox_update`, and no code change.
- Without `inbox_update`, every email shows as "AgentMail". The API accepts a custom `From` header but drops it from the message it sends. The fund name is in every subject and body, so the task still works.
- Because the name lives on the inbox, sends must run one at a time, with one server per inbox. That's fine, since MacEnv runs one session.
- My probes left 3 test messages that this key can't delete. The first seed with a proper key clears them.
- Still open: a full clear, send and read-back round trip with the new key, whether the per-send name survives, Mail in the VM reading the inbox over IMAP, and how quickly Mail shows new mail.

## Verification

- `uv run pytest`: 121 passed and 8 VM tests deselected. The core is at its 800-line limit.
- Live send to itself: accepted, and the message was labelled `received` 7.2 s and 9.7 s after sending (two sends).
- Live: inbox rename and message delete returned 403. A custom `From` came back as `AgentMail <backofficemac@agentmail.to>` in the raw MIME.
- Live `mail.seed`: stopped at the first delete with a 403, sent nothing, and the key wasn't in the error text. With the variable unset, the error names `AGENTMAIL_API_KEY`.
- Not passed: the clear, send, read back, clear smoke test. Status stays WIP.
