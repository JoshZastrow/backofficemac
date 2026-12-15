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
        monkeypatch.setattr(cli, "golden_marker", lambda g: tmp_path / f"{g}.build")
        monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: None)
        monkeypatch.setattr(cli.sandbox, "provision", provision)
        monkeypatch.setattr(numbers, "seed_table", nothing)
        monkeypatch.setattr(numbers, "export_table", nothing)
        monkeypatch.setattr("builtins.input", lambda *a: "")
        monkeypatch.setattr(cli.asyncio, "sleep", nothing)
        asyncio.run(cli.build_image("bom-base", "bom-golden"))
        return vm

    return run


def test_build_checks_contacts_then_keeps_the_golden_and_writes_its_marker(
    build,
):
    vm = build("1\n")
    assert any("TCC.db" in c for c in vm.cmds)
    assert vm.kept is True
    assert cli.golden_marker("bom-golden").read_text() == f"{cli.GOLDEN_BUILD}\n"


def test_build_stops_and_deletes_the_half_built_golden_when_contacts_went_unanswered(build):
    with pytest.raises(SystemExit, match="Contacts. Run bom install again") as e:
        build("0\n")
    assert e.value.__context__ is None  # stopped by the check, not by a later step
    assert built[-1].kept is False
    assert not cli.golden_marker("bom-golden").exists()


@pytest.fixture
def install(monkeypatch, tmp_path):
    """install() with Homebrew, the VM service and the base image in place; records what it does."""
    log, have = [], {"bom-base", "bom-golden"}

    class Done:
        returncode, stdout = 0, ""

    async def vms():
        return sorted(have)

    async def up():
        return True

    async def sweep(keep):
        gone = [n for n in sorted(have) if not keep(n)]
        have.difference_update(gone)
        log.append(("deleted", gone))
        return gone

    async def build_image(base, golden):
        have.add(golden)
        log.append(("built", golden))

    monkeypatch.setattr(cli, "golden_marker", lambda g: tmp_path / f"{g}.build")
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/opt/homebrew/bin/brew")
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: Done())
    monkeypatch.setattr(cli.sandbox, "vms", vms)
    monkeypatch.setattr(cli.sandbox, "up", up)
    monkeypatch.setattr(cli.sandbox, "sweep", sweep)
    monkeypatch.setattr(cli, "build_image", build_image)
    monkeypatch.setattr("builtins.input", lambda *a: log.append(("asked",)) or "")
    return lambda: cli.install("bom-base", "bom-golden") or log


def test_install_rebuilds_a_golden_from_before_the_contacts_step(install, capsys):
    assert install() == [("asked",), ("deleted", ["bom-golden"]), ("built", "bom-golden")]
    assert "older bom install" in capsys.readouterr().out


def test_install_leaves_a_current_golden_alone(install, capsys):
    cli.golden_marker("bom-golden").write_text(f"{cli.GOLDEN_BUILD}\n")
    assert install() == []
    assert "ready" in capsys.readouterr().out
