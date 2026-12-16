"""Sandbox: Lume macOS VMs. The only module that talks to a VM (contract C4).

    sb = await provision(golden, name)    # clone the stopped golden VM, boot it with a fresh token, connect
    await sweep(keep) -> [deleted names]  # delete bom-* VMs where keep(name) is False

Lifecycle goes through `lume serve` (http://localhost:7777). Everything in the guest goes through
cua-spacesd, baked into ghcr.io/trycua/macos:26 (gRPC on <ip>:3211, via the cua SDK's spacesd client).
It runs in the GUI session with screen-recording and accessibility already granted, and answers only
callers with the VM's bearer token. Only MacEnv's agent tools call the input methods; `run`, `put` and
`get` are the control plane. Remote paths are relative to the guest home.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import secrets
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable

import cua
import httpx

LUME = "http://localhost:7777/lume"
PREFIX = "bom-"
PORT = 3211
KEYS = {
    "pageup": "page_up",
    "pagedown": "page_down",
    **dict.fromkeys(["super", "command", "meta"], "cmd"),
}  # agent key names cua-spacesd spells differently
MODS = {"ctrl": "KEY_CONTROL", **dict.fromkeys(["super", "cmd", "command"], "KEY_META")}


def _pt(x: int, y: int) -> dict:
    return {"x": x, "y": y}


def _mods(chord: str) -> list[str]:  # "ctrl+shift" -> cua.env.v1.Key names
    return [MODS.get(k.lower(), f"KEY_{k.upper()}") for k in chord.split("+") if k]


async def _lume(method: str, path: str, **body):
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.request(method, LUME + path, json=body or None)
    if r.status_code >= 400:
        raise RuntimeError(f"lume {method} {path}: {r.status_code} {r.text.strip()}")
    return r.json() if r.content else None


async def _connect(ip: str, token: str):
    return await cua.embedded().spacesd(f"{ip}:{PORT}", token)


async def provision(
    golden: str, name: str, boot_s: float = 300, display: bool = False, share: Path | None = None
) -> "MacSandbox":
    """The guest's start script takes the token from the shared `setup/env-token` before any it kept.
    `share`, if given, is a host folder the guest sees read-only at /Volumes/My Shared Files/<its name>."""
    token, setup = secrets.token_urlsafe(32), Path(tempfile.mkdtemp()) / "setup"
    try:
        setup.mkdir(mode=0o700)
        (setup / "env-token").touch(mode=0o600)
        (setup / "env-token").write_text(token)
        await _lume("POST", "/vms/clone", name=golden, newName=name)
        await _lume(
            "POST",
            f"/vms/{name}/run",
            noDisplay=not display,
            sharedDirectories=[
                {"hostPath": str(d), "readOnly": True} for d in (setup, share) if d
            ],
        )
        until, error = time.monotonic() + boot_s, ""
        while time.monotonic() < until:
            ip = (await _lume("GET", f"/vms/{name}") or {}).get("ipAddress")
            if ip:
                try:
                    sb = MacSandbox(name, await _connect(ip, token))
                    code, home = await sb.run("echo $HOME", timeout=10)
                    if code == 0 and home.strip():
                        sb.home = home.strip()
                        return sb
                except Exception as e:  # not up yet: refused, unauthenticated or booting
                    error = str(e)
            await asyncio.sleep(2)
        await _delete(name)
        raise RuntimeError(f"{name} did not come up in {boot_s:.0f}s: {error}")
    finally:
        shutil.rmtree(setup.parent, ignore_errors=True)


async def _delete(name: str) -> None:
    try:
        await _lume("POST", f"/vms/{name}/stop")
    except RuntimeError:
        pass  # already stopped
    await _lume("DELETE", f"/vms/{name}")


async def vms() -> list[str]:
    return [v["name"] for v in await _lume("GET", "/vms") or []]


async def up() -> bool:
    """True when the VM service answers."""
    try:
        await vms()
        return True
    except httpx.HTTPError:
        return False


async def sweep(keep: Callable[[str], bool]) -> list[str]:
    gone = [n for n in await vms() if n.startswith(PREFIX) and not keep(n)]
    for n in gone:
        await _delete(n)
    return gone


class MacSandbox:
    def __init__(self, name: str, guest) -> None:
        self.name, self.guest, self.home = name, guest, ""

    async def screenshot(self) -> bytes:
        return (await self.guest.screenshot(None)).image

    async def _pointer(self, action: str, **fields) -> None:
        """Foreground: nobody else uses the VM's screen, so a click raises its window (ADR0014)."""
        req = {"target": {"delivery": "DELIVERY_FOREGROUND"}, action: fields}
        await self.guest.pointer_json(json.dumps(req))

    async def click(self, x: int, y: int, button="left", count=1, chord: str = "") -> None:
        await self._pointer(
            "click", position=_pt(x, y), button=f"MOUSE_BUTTON_{button.upper()}", count=count,
            modifiers=_mods(chord),
        )

    async def drag(self, x1: int, y1: int, x2: int, y2: int, chord: str = "") -> None:
        await self._pointer(
            "drag", **{"from": _pt(x1, y1)}, to=_pt(x2, y2), button="MOUSE_BUTTON_LEFT",
            modifiers=_mods(chord),
        )

    async def scroll(self, x: int, y: int, dx: int, dy: int, chord: str = "") -> None:
        async with self._held(chord):  # PointerScroll has no modifiers field
            await self._pointer("scroll", position=_pt(x, y), deltaX=dx, deltaY=dy)  # +dy: down

    async def hold(self, chord: str, seconds: float) -> None:
        async with self._held(chord):
            await asyncio.sleep(seconds)

    @contextlib.asynccontextmanager
    async def _held(self, chord: str):
        """Press the chord's keys (KeyboardDown) for the block, then release them in reverse order."""
        keys, fg = _mods(chord), {"delivery": "DELIVERY_FOREGROUND"}
        for k in keys:
            await self.guest.keyboard_json(json.dumps({"target": fg, "down": {"key": {"named": k}}}))
        try:
            yield
        finally:
            for k in reversed(keys):
                await self.guest.keyboard_json(json.dumps({"target": fg, "up": {"key": {"named": k}}}))

    async def move(self, x: int, y: int, action: str = "move") -> None:
        """Move the pointer, or press ("down") or release ("up") the left button there."""
        button = {} if action == "move" else {"button": "MOUSE_BUTTON_LEFT"}
        await self._pointer(action, position=_pt(x, y), **button)

    async def cursor(self) -> tuple[int, int]:
        p = await self.guest.cursor_position()
        return round(p.x), round(p.y)

    async def type(self, text: str) -> None:
        await self.guest.type_text(text)

    async def key(self, keys: list[str], repeat: int = 1) -> None:
        keys = [KEYS.get(k.lower(), k.lower()) for k in keys]
        for _ in range(repeat):
            if len(keys) == 1:
                await self.guest.press(keys[0])
            else:
                await self.guest.hotkey(keys)

    async def run(self, cmd: str, timeout: int = 60) -> tuple[int, str]:
        p = await self.guest.sh(f'cd "$HOME" && {{ {cmd}\n}} 2>&1', timeout * 1000)
        code = (
            p.exit.code if p.exit.code is not None else 1
        )  # None: killed or timed out
        return code, p.stdout.decode(errors="replace")

    async def put(self, local: Path, remote: str) -> None:
        await self.guest.upload(remote, Path(local).read_bytes(), None)

    async def get(self, remote: str, local: Path) -> None:
        Path(local).write_bytes(await self.guest.download(remote))

    async def stop(self, keep: bool = False) -> None:
        """Delete the VM; keep=True only shuts it down (the golden image). Through the VM service
        only, never the guest connection, so MacEnv.close can call it from any thread or loop."""
        if keep:
            await _lume("POST", f"/vms/{self.name}/stop")
        else:
            await _delete(self.name)
