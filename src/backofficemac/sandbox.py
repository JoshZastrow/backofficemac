"""Sandbox: Lume macOS VMs. The only module that talks to a VM (contract C4).

    sb = await provision(golden, name)    # clone the stopped golden VM, boot it, connect
    await sweep(keep) -> [deleted names]  # delete bom-* VMs where keep(name) is False

Lifecycle goes through `lume serve` (http://localhost:7777). Everything in the guest goes through the
cua computer-server baked into ghcr.io/trycua/macos:15 (ws://<ip>:8000/ws, JSON {command, params}),
which runs in the GUI session with screen-recording and accessibility already granted. Only MacEnv's
agent tools call the input methods; `run`, `put` and `get` are the control plane.
Remote paths are relative to the guest home.
"""

from __future__ import annotations

import asyncio
import base64
import json
import shlex
import time
from pathlib import Path
from typing import Callable

import httpx
import websockets

LUME = "http://localhost:7777/lume"
PREFIX = "bom-"


async def _lume(method: str, path: str, **body):
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.request(method, LUME + path, json=body or None)
    if r.status_code >= 400:
        raise RuntimeError(f"lume {method} {path}: {r.status_code} {r.text.strip()}")
    return r.json() if r.content else None


async def provision(
    golden: str, name: str, boot_s: float = 300, display: bool = False
) -> "MacSandbox":
    await _lume("POST", "/vms/clone", name=golden, newName=name)
    await _lume("POST", f"/vms/{name}/run", noDisplay=not display)
    until, error = time.monotonic() + boot_s, ""
    while time.monotonic() < until:
        ip = (await _lume("GET", f"/vms/{name}") or {}).get("ipAddress")
        if ip:
            try:
                ws = await websockets.connect(f"ws://{ip}:8000/ws", max_size=2**26)
                sb = MacSandbox(name, ws)
                code, home = await sb.run("echo $HOME", timeout=10)
                if code == 0 and home.strip():
                    sb.home = home.strip()
                    return sb
            except (OSError, websockets.WebSocketException) as e:  # not up yet
                error = str(e)
        await asyncio.sleep(2)
    await _delete(name)
    raise RuntimeError(f"{name} did not come up in {boot_s:.0f}s: {error}")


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
    def __init__(self, name: str, ws) -> None:
        self.name, self.ws, self.home = name, ws, ""

    async def _call(self, command: str, timeout: float = 60, /, **params) -> dict:
        await self.ws.send(json.dumps({"command": command, "params": params}))
        r = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
        if not r.get("success"):
            raise RuntimeError(f"{command}: {r.get('error')}")
        return r

    async def screenshot(self) -> bytes:
        return base64.b64decode((await self._call("screenshot"))["image_data"])

    async def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None:
        kind = "double_click" if count == 2 else f"{button}_click"
        await self._call(kind, x=x, y=y)

    async def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        await self._call("move_cursor", x=x1, y=y1)
        await self._call("drag_to", x=x2, y=y2)

    async def scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        await self._call("move_cursor", x=x, y=y)
        if dy:  # the guest server scrolls vertically only
            await self._call("scroll_down" if dy > 0 else "scroll_up", clicks=abs(dy))

    async def type(self, text: str) -> None:
        await self._call("type_text", text=text)

    async def key(self, keys: list[str]) -> None:
        keys = [k.lower() for k in keys]
        if len(keys) == 1:
            await self._call("press_key", key=keys[0])
        else:
            await self._call("hotkey", keys=keys)

    async def run(self, cmd: str, timeout: int = 60) -> tuple[int, str]:
        wrapped = f'cd "$HOME" && {{ {cmd}\n}} 2>&1; echo "__rc=$?"'
        out = (await self._call("run_command", timeout, command=wrapped))["stdout"]
        out, _, rc = out.rpartition("__rc=")
        return int(rc.strip() or 1), out

    async def put(self, local: Path, remote: str) -> None:
        data = base64.b64encode(Path(local).read_bytes()).decode()
        q = shlex.quote(remote)
        code, out = await self.run(
            f'mkdir -p "$(dirname {q})" && echo {data} | base64 -D > {q}'
        )
        if code:
            raise RuntimeError(f"put {remote}: {out}")

    async def get(self, remote: str, local: Path) -> None:
        code, out = await self.run(f"base64 -i {shlex.quote(remote)}")
        if code:
            raise RuntimeError(f"get {remote}: {out}")
        Path(local).write_bytes(base64.b64decode(out))

    async def stop(self, keep: bool = False) -> None:
        """Delete the VM; keep=True only shuts it down (the golden image)."""
        try:
            await self.ws.close()
        finally:
            if keep:
                await _lume("POST", f"/vms/{self.name}/stop")
            else:
                await _delete(self.name)
