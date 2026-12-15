"""The golden build's checks, against a fake VM: it stops, and deletes the half-built golden, when
Numbers' Contacts prompt went unanswered (ADR0029)."""

import asyncio

import pytest

from backofficemac import cli, numbers


class FakeVM:
    def __init__(self, contacts: str):
        self.contacts, self.cmds, self.kept = contacts, [], None

    async def run(self, cmd, timeout=None):
        self.cmds.append(cmd)
        if "TCC.db" in cmd:
            return 0, self.contacts
        return 0, "a,b\n1,2\n" if cmd.startswith("cat ") else ""

    async def screenshot(self):
        return b""

    async def stop(self, keep=False):
        self.kept = keep


built: list = []


@pytest.fixture
def build(monkeypatch, tmp_path):
    async def nothing(*a, **k):
        pass

    def run(contacts: str) -> FakeVM:
        vm = FakeVM(contacts)
        built.append(vm)

        async def provision(*a, **k):
            return vm

        monkeypatch.setattr(cli, "host_numbers", lambda: tmp_path / "Numbers.app")
        monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: None)
        monkeypatch.setattr(cli.sandbox, "provision", provision)
        monkeypatch.setattr(numbers, "seed_table", nothing)
        monkeypatch.setattr(numbers, "export_table", nothing)
        monkeypatch.setattr("builtins.input", lambda *a: "")
        asyncio.run(cli.build_image("bom-base", "bom-golden"))
        return vm

    return run


def test_build_opens_a_document_so_the_contacts_prompt_comes_while_a_person_is_there(
    build,
):
    vm = build("1\n")
    assert "open -b com.apple.Numbers bom/t.csv" in vm.cmds[0]
    assert vm.kept is True


def test_build_stops_and_deletes_the_half_built_golden_when_contacts_went_unanswered(build):
    with pytest.raises(SystemExit, match="Contacts. Run bom install again") as e:
        build("0\n")
    assert e.value.__context__ is None  # stopped by the check, not by a later step
    assert built[-1].kept is False
