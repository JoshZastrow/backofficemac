"""C4 over cua-spacesd, without a VM: each MacSandbox method sends the expected guest calls, and
provision hands the VM a fresh token through the setup share, then keeps it only in memory."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backofficemac import sandbox
from backofficemac.sandbox import MacSandbox


class FakeGuest:
    """Records every call the way the cua SDK's SpacesdClient would receive it."""

    def __init__(self, sh_code=0, sh_out=b"", files=None):
        self.calls, self.sh_code, self.sh_out, self.files = (
            [],
            sh_code,
            sh_out,
            files or {},
        )

    def __getattr__(self, name):
        async def call(*args):
            self.calls.append((name, *args))

        return call

    async def screenshot(self, options):
        self.calls.append(("screenshot", options))
        return SimpleNamespace(image=b"\x89PNG", width=1024, height=768)

    async def sh(self, line, timeout_ms):
        self.calls.append(("sh", line, timeout_ms))
        return SimpleNamespace(
            exit=SimpleNamespace(code=self.sh_code), stdout=self.sh_out
        )

    async def upload(self, path, data, options):
        self.calls.append(("upload", path, data, options))
        self.files[path] = data

    async def download(self, path):
        self.calls.append(("download", path))
        return self.files[path]


def act(coro):
    return asyncio.run(coro)


def no_wait(monkeypatch):
    """provision polls every 2 s; skip the wait (sandbox.asyncio is the global asyncio module)."""
    real = asyncio.sleep
    monkeypatch.setattr(asyncio, "sleep", lambda s, result=None: real(0, result))


FG = {"delivery": "DELIVERY_FOREGROUND"}


@pytest.mark.parametrize(
    "method, args, action",
    [
        ("click", (10, 20), {"click": {"position": {"x": 10, "y": 20}, "button": "MOUSE_BUTTON_LEFT", "count": 1, "modifiers": []}}),
        ("click", (10, 20, "left", 2), {"click": {"position": {"x": 10, "y": 20}, "button": "MOUSE_BUTTON_LEFT", "count": 2, "modifiers": []}}),
        ("click", (10, 20, "right"), {"click": {"position": {"x": 10, "y": 20}, "button": "MOUSE_BUTTON_RIGHT", "count": 1, "modifiers": []}}),
        ("click", (10, 20, "middle", 3, "super+Shift"), {"click": {"position": {"x": 10, "y": 20}, "button": "MOUSE_BUTTON_MIDDLE", "count": 3, "modifiers": ["KEY_META", "KEY_SHIFT"]}}),
        ("click", (10, 20, "left", 1, "ctrl+alt+cmd"), {"click": {"position": {"x": 10, "y": 20}, "button": "MOUSE_BUTTON_LEFT", "count": 1, "modifiers": ["KEY_CONTROL", "KEY_ALT", "KEY_META"]}}),
        ("drag", (1, 2, 3, 4), {"drag": {"from": {"x": 1, "y": 2}, "to": {"x": 3, "y": 4}, "button": "MOUSE_BUTTON_LEFT", "modifiers": []}}),
        ("drag", (1, 2, 3, 4, "shift"), {"drag": {"from": {"x": 1, "y": 2}, "to": {"x": 3, "y": 4}, "button": "MOUSE_BUTTON_LEFT", "modifiers": ["KEY_SHIFT"]}}),
        ("move", (5, 6), {"move": {"position": {"x": 5, "y": 6}}}),
        ("move", (5, 6, "down"), {"down": {"position": {"x": 5, "y": 6}, "button": "MOUSE_BUTTON_LEFT"}}),
        ("move", (5, 6, "up"), {"up": {"position": {"x": 5, "y": 6}, "button": "MOUSE_BUTTON_LEFT"}}),
        ("scroll", (500, 400, 0, 3), {"scroll": {"position": {"x": 500, "y": 400}, "deltaX": 0, "deltaY": 3}}),
        ("scroll", (500, 400, -2, 0), {"scroll": {"position": {"x": 500, "y": 400}, "deltaX": -2, "deltaY": 0}}),
    ],
)
def test_pointer_methods_send_one_foreground_pointer_request(method, args, action):
    g = FakeGuest()
    act(getattr(MacSandbox("bom-x", g), method)(*args))
    [(name, request)] = g.calls
    assert name == "pointer_json"
    assert json.loads(request) == {"target": FG, **action}


@pytest.mark.parametrize(
    "method, args, expected",
    [
        ("type", ("Q3 total",), [("type_text", "Q3 total")]),
        ("key", (["Return"],), [("press", "return")]),
        ("key", (["PageDown"],), [("press", "page_down")]),
        ("key", (["cmd", "S"],), [("hotkey", ["cmd", "s"])]),
        ("key", (["super", "s"],), [("hotkey", ["cmd", "s"])]),
        ("key", (["Tab"], 3), [("press", "tab")] * 3),
    ],
)
def test_keyboard_methods_send_the_expected_guest_calls(method, args, expected):
    g = FakeGuest()
    act(getattr(MacSandbox("bom-x", g), method)(*args))
    assert g.calls == expected


def keys(calls):
    return [next((a, r[a]["key"]["named"]) for a in ("down", "up") if a in r)
            for r in (json.loads(c[1]) for c in calls if c[0] == "keyboard_json")]


def test_scroll_with_modifiers_holds_them_around_the_scroll():
    g = FakeGuest()
    act(MacSandbox("bom-x", g).scroll(5, 6, 0, 1, "ctrl+shift"))
    assert [c[0] for c in g.calls] == ["keyboard_json"] * 2 + ["pointer_json"] + ["keyboard_json"] * 2
    assert keys(g.calls) == [("down", "KEY_CONTROL"), ("down", "KEY_SHIFT"),
                             ("up", "KEY_SHIFT"), ("up", "KEY_CONTROL")]
    assert json.loads(g.calls[0][1])["target"] == FG


def test_hold_presses_then_releases_even_when_interrupted(monkeypatch):
    g = FakeGuest()
    no_wait(monkeypatch)
    act(MacSandbox("bom-x", g).hold("super", 2))
    assert keys(g.calls) == [("down", "KEY_META"), ("up", "KEY_META")]

    async def cancelled(s):
        raise asyncio.CancelledError

    g = FakeGuest()
    monkeypatch.setattr(asyncio, "sleep", cancelled)
    with pytest.raises(asyncio.CancelledError):
        act(MacSandbox("bom-x", g).hold("shift", 2))
    assert keys(g.calls) == [("down", "KEY_SHIFT"), ("up", "KEY_SHIFT")]


def test_cursor_returns_whole_pixels():
    g = FakeGuest()

    async def cursor_position():
        return SimpleNamespace(x=511.6, y=384.0)

    g.cursor_position = cursor_position
    assert act(MacSandbox("bom-x", g).cursor()) == (512, 384)


def test_screenshot_returns_the_png_bytes():
    g = FakeGuest()
    assert act(MacSandbox("bom-x", g).screenshot()) == b"\x89PNG"
    assert g.calls == [("screenshot", None)]


def test_run_starts_in_home_merges_stderr_and_returns_code_and_text():
    g = FakeGuest(sh_code=3, sh_out=b"out\nerr\n")
    code, out = act(MacSandbox("bom-x", g).run("ls x", timeout=7))
    assert (code, out) == (3, "out\nerr\n")
    assert g.calls == [("sh", 'cd "$HOME" && { ls x\n} 2>&1', 7000)]


def test_run_without_an_exit_code_is_a_failure():
    g = FakeGuest()
    g.sh = lambda line, ms: asyncio.sleep(
        0, SimpleNamespace(exit=SimpleNamespace(code=None), stdout=b"")
    )
    assert act(MacSandbox("bom-x", g).run("sleep 999"))[0] == 1


def test_put_and_get_round_trip_through_upload_and_download(tmp_path: Path):
    g, src, dst = FakeGuest(), tmp_path / "a.csv", tmp_path / "b.csv"
    src.write_bytes(b"a,b\n1,2\n")
    sb = MacSandbox("bom-x", g)
    act(sb.put(src, "Documents/Ledger.csv"))
    act(sb.get("Documents/Ledger.csv", dst))
    assert dst.read_bytes() == b"a,b\n1,2\n"
    assert g.calls == [
        ("upload", "Documents/Ledger.csv", b"a,b\n1,2\n", None),
        ("download", "Documents/Ledger.csv"),
    ]


class FakeLume:
    """Lume's HTTP API: the VM gets an address on the second poll."""

    def __init__(self):
        self.calls, self.polls, self.shared_token = [], 0, None

    async def __call__(self, method, path, **body):
        self.calls.append((method, path, body))
        if path.endswith("/run"):
            share = Path(body["sharedDirectories"][0]["hostPath"])
            self.shared_token = (
                share / "env-token"
            ).read_text()  # what the guest reads at boot
        if method == "GET":
            self.polls += 1
            return {"ipAddress": "192.168.64.9" if self.polls > 1 else None}


def test_provision_boots_the_clone_with_a_fresh_token_and_connects_with_it(monkeypatch):
    lume, guest, connected = FakeLume(), FakeGuest(sh_out=b"/Users/lume\n"), []

    async def connect(ip, token):
        connected.append((ip, token))
        return guest

    monkeypatch.setattr(sandbox, "_lume", lume)
    monkeypatch.setattr(sandbox, "_connect", connect)
    no_wait(monkeypatch)
    sb = act(sandbox.provision("bom-golden", "bom-ep1"))

    assert lume.calls[0] == (
        "POST",
        "/vms/clone",
        {"name": "bom-golden", "newName": "bom-ep1"},
    )
    method, path, run = lume.calls[1]
    assert (method, path, run["noDisplay"]) == ("POST", "/vms/bom-ep1/run", True)
    share = Path(run["sharedDirectories"][0]["hostPath"])
    assert share.name == "setup" and run["sharedDirectories"][0]["readOnly"] is True
    assert (
        connected == [("192.168.64.9", lume.shared_token)]
        and len(lume.shared_token) >= 32
    )
    assert not share.parent.exists(), "the token file outlives the boot"
    assert (sb.name, sb.home) == ("bom-ep1", "/Users/lume")


def test_provision_shares_an_extra_folder_read_only_and_leaves_it_alone(monkeypatch, tmp_path):
    lume = FakeLume()
    monkeypatch.setattr(sandbox, "_lume", lume)
    monkeypatch.setattr(sandbox, "_connect", lambda ip, token: asyncio.sleep(0, FakeGuest(sh_out=b"/Users/lume\n")))
    no_wait(monkeypatch)
    (tmp_path / "numbers").mkdir()
    act(sandbox.provision("bom-base", "bom-golden", share=tmp_path / "numbers"))
    shares = lume.calls[1][2]["sharedDirectories"]
    assert [Path(d["hostPath"]).name for d in shares] == ["setup", "numbers"]
    assert all(d["readOnly"] for d in shares)
    assert (tmp_path / "numbers").exists(), "the caller owns the extra folder"


def test_two_vms_get_different_tokens(monkeypatch):
    tokens = []

    async def connect(ip, token):
        tokens.append(token)
        return FakeGuest(sh_out=b"/Users/lume\n")

    monkeypatch.setattr(sandbox, "_connect", connect)
    no_wait(monkeypatch)
    for name in ("bom-a", "bom-b"):
        monkeypatch.setattr(sandbox, "_lume", FakeLume())
        act(sandbox.provision("bom-golden", name))
    assert tokens[0] != tokens[1]


def test_provision_deletes_the_clone_when_the_guest_never_answers(monkeypatch):
    lume = FakeLume()

    async def refuse(ip, token):
        raise ConnectionRefusedError("port 3211")

    monkeypatch.setattr(sandbox, "_lume", lume)
    monkeypatch.setattr(sandbox, "_connect", refuse)
    no_wait(monkeypatch)
    with pytest.raises(RuntimeError, match="did not come up.*port 3211"):
        act(sandbox.provision("bom-golden", "bom-ep1", boot_s=0.05))
    assert ("POST", "/vms/bom-ep1/stop", {}) in lume.calls
    assert ("DELETE", "/vms/bom-ep1", {}) in lume.calls


@pytest.mark.parametrize(
    "keep, expected",
    [
        (True, [("POST", "/vms/bom-x/stop", {})]),
        (False, [("POST", "/vms/bom-x/stop", {}), ("DELETE", "/vms/bom-x", {})]),
    ],
)
def test_stop_shuts_down_the_golden_and_deletes_a_clone(monkeypatch, keep, expected):
    lume = FakeLume()
    monkeypatch.setattr(sandbox, "_lume", lume)
    act(MacSandbox("bom-x", FakeGuest()).stop(keep=keep))
    assert lume.calls == expected
