"""mail.seed against a fake AgentMail client: no network, no key."""

import asyncio
import json
import types

import pytest

from backofficemac import mail
from backofficemac.tasks import fund_update

INBOX = "slot@agentmail.to"


class FakeAgentMail:
    """Records every call in order; the inbox starts with two old messages."""

    calls: list = []

    def __init__(self, api_key):
        self.key = api_key
        self.inboxes = self
        self.messages = types.SimpleNamespace(
            list=self.list, delete=self.delete, send=self.send
        )

    async def list(self, inbox, limit=None):
        self.calls.append(("list", inbox))
        old = [types.SimpleNamespace(message_id=i) for i in ("m1", "m2")]
        return types.SimpleNamespace(messages=old)

    async def delete(self, inbox, message_id):
        self.calls.append(("delete", message_id))

    async def update(self, inbox, display_name):
        self.calls.append(("name", display_name))

    async def send(self, inbox, to, subject, text):
        assert inbox == to == INBOX
        self.calls.append(("send", subject, text))


@pytest.fixture
def fake(monkeypatch):
    FakeAgentMail.calls = []
    monkeypatch.setattr(mail, "AsyncAgentMail", FakeAgentMail)
    monkeypatch.setenv("AGENTMAIL_API_KEY", "sk-test-not-real")
    return FakeAgentMail.calls


def emails(tmp_path):
    fund_update.make(0, tmp_path)
    return json.loads((tmp_path / "mail.json").read_text())


def test_clears_then_sends_each_email_under_its_sender_name(fake, tmp_path):
    mails = emails(tmp_path)
    asyncio.run(mail.seed(INBOX, mails))
    sends = [
        call
        for e in mails
        for call in [("name", e["from_name"]), ("send", e["subject"], e["text"])]
    ]
    assert fake == [("list", INBOX), ("delete", "m1"), ("delete", "m2"), *sends]
    assert all(name.endswith(" IR") for _, name in fake[3::2])


def test_the_correction_is_sent_last(fake, tmp_path):
    asyncio.run(mail.seed(INBOX, emails(tmp_path)))
    assert fake[-1][1].startswith("Correction:")


def test_missing_key_names_the_variable_not_a_value(fake, monkeypatch):
    monkeypatch.delenv("AGENTMAIL_API_KEY")
    with pytest.raises(RuntimeError) as e:
        asyncio.run(mail.seed(INBOX, []))
    assert str(e.value) == mail.NO_KEY
    assert "AGENTMAIL_API_KEY" in str(e.value) and "~/.zshrc" in str(e.value)
    assert "sk-" not in str(e.value) and fake == []
