"""Sandbox: Lume macOS VMs. The only module that imports cua_sandbox (contract C4).

    sb = await provision(golden, name)    # clone the stopped golden VM, boot it, connect to cua-spacesd
    await sweep(keep) -> [deleted names]  # delete bom-* VMs where keep(name) is False

Lifecycle goes through `lume serve` (http://localhost:7777); input, screenshots, shell and files go
through cua-spacesd in the guest (port 3211). Remote paths are relative to the guest home.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Callable

import httpx
from cua_sandbox import Sandbox

LUME = "http://localhost:7777/lume"
PREFIX = "bom-"


async def _lume(method: str, path: str, **body):
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.request(method, LUME + path, json=body or None)
    if r.status_code >= 400:
        raise RuntimeError(f"lume {method} {path}: {r.status_code} {r.text.strip()}")
    return r.json() if r.content else None


async def provision(golden: str, name: str, boot_s: float = 300) -> "MacSandbox":
    await _lume("POST", "/vms/clone", name=golden, newName=name)
    await _lume("POST", f"/vms/{name}/run", noDisplay=True)
    until, error = time.monotonic() + boot_s, ""
    while time.monotonic() < until:
        ip = (await _lume("GET", f"/vms/{name}") or {}).get("ipAddress")
        if ip:
            try:
                sb = await Sandbox.connect(
                    url=f"http://{ip}:3211", telemetry_enabled=False
                )
                home = (await sb.shell.run("echo $HOME", timeout=10)).stdout.strip()
                if home:
                    return MacSandbox(name, sb, home)
            except Exception as e:  # spacesd not up yet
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


async def sweep(keep: Callable[[str], bool]) -> list[str]:
    names = [v["name"] for v in await _lume("GET", "/vms") or []]
    gone = [n for n in names if n.startswith(PREFIX) and not keep(n)]
    for n in gone:
        await _delete(n)
    return gone


class MacSandbox:
    def __init__(self, name: str, sb, home: str) -> None:
        self.name, self._sb, self._home = name, sb, home

    def _abs(self, remote: str) -> str:
        return f"{self._home}/{remote}"

    async def screenshot(self) -> bytes:
        return await self._sb.screenshot()

    async def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None:
        m = self._sb.mouse
        if count == 2:
            await m.double_click(x, y)
        elif button == "right":
            await m.right_click(x, y)
        else:
            await m.click(x, y, button)

    async def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        await self._sb.mouse.drag(x1, y1, x2, y2)

    async def scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        await self._sb.mouse.scroll(x, y, dx, dy)

    async def type(self, text: str) -> None:
        await self._sb.keyboard.type(text)

    async def key(self, keys: list[str]) -> None:
        await self._sb.keyboard.keypress(keys)

    async def run(self, cmd: str, timeout: int = 60) -> tuple[int, str]:
        r = await self._sb.shell.run(f'cd "$HOME" && {cmd}', timeout=timeout)
        return r.returncode, r.stdout + r.stderr

    async def put(self, local: Path, remote: str) -> None:
        await self.run(f'mkdir -p "$(dirname "{self._abs(remote)}")"')
        await self._sb.files.upload(local, self._abs(remote))

    async def get(self, remote: str, local: Path) -> None:
        await self._sb.files.download(self._abs(remote), local)

    async def stop(self) -> None:
        try:
            await self._sb.disconnect()
        finally:
            await _delete(self.name)
