"""AgentMail: fill the slot inbox that Mail in the VM reads (spec C1 mail.json, A4).

    await seed(inbox, emails)   # delete every message, then send each {from_name, subject, text}
The inbox mails itself; the sender name lives on the inbox, so it is set before each send.
"""

from __future__ import annotations

import os

from agentmail import AsyncAgentMail

NO_KEY = "AGENTMAIL_API_KEY is not set (Claude Desktop does not load ~/.zshrc)"


async def seed(inbox: str, emails: list[dict]) -> None:
    if not (key := os.environ.get("AGENTMAIL_API_KEY")):
        raise RuntimeError(NO_KEY)
    am = AsyncAgentMail(api_key=key).inboxes
    for m in (await am.messages.list(inbox, limit=100)).messages:
        await am.messages.delete(inbox, m.message_id)
    for e in emails:
        await am.update(inbox, display_name=e["from_name"])
        await am.messages.send(inbox, to=inbox, subject=e["subject"], text=e["text"])
