"""MacEnv: OpenEnv's MCPEnvironment as a thin shell over pure functions (spec: "MacEnv").

    obs = await env.reset_async(task="invoice", seed=0)   # sweep, make, provision, setup, first screenshot
    obs = await env.step_async(CallToolAction(...))       # one agent action; `submit` or a limit ends it
Effects (provision, sweep, seed_table, export_table, make) are injected so tests run without
a VM. Every sandbox call runs on the caller's event loop: a cua connection is bound to its loop.
Screenshots travel back as FastMCP Image content: over OpenEnv, observation.result.content[0]
is {"type": "image", "data": <base64 PNG>, "mime_type": "image/png"}.
"""

from __future__ import annotations

import asyncio
import contextlib
import csv
import io
import json
import shlex
import subprocess
import threading
import time
import tomllib
import uuid
from dataclasses import asdict
from hashlib import sha256
from datetime import datetime, timezone
from importlib.metadata import distribution
from pathlib import Path
from typing import Literal

from fastmcp import FastMCP
from fastmcp.utilities.types import Image
from PIL import Image as Picture, ImageOps
from openenv.core.env_server.mcp_environment import MCPEnvironment
from openenv.core.env_server.mcp_types import CallToolAction, CallToolObservation, ToolErrorType
from openenv.core.env_server.types import State

from . import numbers, sandbox
from . import tasks as task_pkg
from .episode import Episode
from .episode import state as fold
from .grading import Baseline, Submission, judge

Direction = Literal["up", "down", "left", "right"]
SCROLL = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
HELD = "text: modifier keys held (shift, ctrl, alt, super, or a chord such as ctrl+shift)."
CLICKS = {"left_click": ("left", 1), "right_click": ("right", 1), "middle_click": ("middle", 1),
          "double_click": ("left", 2), "triple_click": ("left", 3)}  # name: (button, count)
WAIT_MAX = 10  # seconds: a longer wait is cut to this, so no action holds the VM for long


def load_config(path: str = "environment.toml") -> dict:
    """./environment.toml when present, else the defaults shipped in the package."""
    p = Path(path) if Path(path).exists() else Path(__file__).with_name("environment.toml")
    return tomllib.loads(p.read_text())


def golden_marker(golden: str) -> Path:
    """Written on this Mac when a golden build passes: its build number, checked without booting it."""
    return Path.home() / "BackOfficeMac" / f"{golden}.build"


def golden_id(golden: str) -> str:
    """"build N @ <marker mtime, UTC>": names the golden image without hashing its 32 GB disk."""
    m = golden_marker(golden)
    if not m.is_file():
        return ""
    at = datetime.fromtimestamp(m.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    return f"build {m.read_text().strip()} @ {at}"


def code_version() -> str:
    """"<version>+<commit>": the git commit of an install from git, or of this checkout (-dirty if
    it has changes)."""
    d = distribution("backofficemac")
    url = json.loads(d.read_text("direct_url.json") or "{}")
    commit = url.get("vcs_info", {}).get("commit_id", "")[:7]
    if not commit:
        git = ["git", "-C", str(Path(__file__).parent), "describe", "--always", "--dirty", "--abbrev=7"]
        commit = subprocess.run(git, capture_output=True, text=True).stdout.strip()
    return f"{d.version}+{commit}" if commit else d.version


def keeper(config: dict):
    """What a sweep keeps: the base and golden images, and the VM of a live Episode."""
    images = {config["sandbox"]["base"], config["sandbox"]["golden"]}
    runs = Path(config["episode"]["runs"]).expanduser()
    return lambda vm: vm in images or live(runs, vm)


def live(runs: Path, vm: str) -> bool:
    """A VM belongs to a live Episode: its folder exists, it has not ended, and its deadline has not
    passed (a client that died without ending its Episode leaves a VM the sweep must still take)."""
    ep = Path(runs) / vm.removeprefix("bom-")
    st = fold(Episode(ep).events())
    return ep.is_dir() and st.ended is None and time.time() < (st.deadline or float("inf"))


async def alive(sb) -> bool:
    try:
        return (await sb.run("true"))[0] == 0
    except Exception:
        return False


class MacEnv(MCPEnvironment):
    SUPPORTS_CONCURRENT_SESSIONS = False

    def __init__(
        self,
        config: dict | None = None,
        *,
        tasks: dict | None = None,
        make=None,
        provision=sandbox.provision,
        sweep=sandbox.sweep,
        seed_table=numbers.seed_table,
        export_table=numbers.export_table,
    ) -> None:
        self.config = config or load_config()
        self.tasks = task_pkg.TASKS if tasks is None else tasks
        self.make = make or (lambda *a: task_pkg.make(*a))  # looked up when called
        self.provision, self.sweep = provision, sweep
        self.seed_table, self.export_table = seed_table, export_table
        self.runs = Path(self.config["episode"]["runs"]).expanduser()
        self.ep = self.sb = self.task = self.inst = self.base = self.last_shot = self.down = None
        self.digest = ""
        super().__init__(self._tools())

    def _tools(self) -> FastMCP:
        mcp, env = FastMCP("backofficemac"), self

        @mcp.tool
        async def screenshot() -> Image:
            """Take a screenshot of the screen (1024x768)."""
            return await env._shot()

        @mcp.tool
        async def zoom(region: list[int]) -> Image:
            """Region [x0, y0, x1, y1] of the screen, enlarged. Coordinates stay full-screen pixels."""
            return await env._shot(region=region)

        def clicker(button: str, count: int):
            async def click(coordinate: list[int] | None = None, text: str = "") -> Image:
                x, y = coordinate or await env.sb.cursor()
                return await env._shot(env.sb.click(x, y, button, count, text))

            return click

        for name, (button, count) in CLICKS.items():
            what = f"{name.replace('_', ' ').capitalize()} at [x, y], or at the pointer if omitted."
            mcp.tool(clicker(button, count), name=name, description=f"{what} {HELD}")

        @mcp.tool
        async def left_click_drag(
            start_coordinate: list[int], coordinate: list[int], text: str = ""
        ) -> Image:
            """Press at start_coordinate, drag to coordinate, release. text: modifier keys held."""
            return await env._shot(env.sb.drag(*start_coordinate, *coordinate, text))

        @mcp.tool
        async def mouse_move(coordinate: list[int]) -> Image:
            """Move the pointer to [x, y] without clicking."""
            return await env._shot(env.sb.move(*coordinate))

        # The guest's driver has no separate button down/up: down notes where, up drags from there.
        @mcp.tool
        async def left_mouse_down() -> Image:
            """Press the left button at the pointer. The press is sent with the release, as a drag."""
            env.down = await env.sb.cursor()
            return await env._shot()

        @mcp.tool
        async def left_mouse_up() -> Image:
            """Release the left button at the pointer, after left_mouse_down."""
            if env.down is None:
                raise ValueError("left_mouse_up needs a left_mouse_down first")
            (x, y), env.down = env.down, None
            return await env._shot(env.sb.drag(x, y, *await env.sb.cursor()))

        @mcp.tool
        async def cursor_position() -> str:
            """The pointer's position in screenshot pixels."""
            return "X={}, Y={}".format(*await env.sb.cursor())

        @mcp.tool
        async def scroll(
            scroll_direction: Direction, scroll_amount: int, coordinate: list[int] | None = None
        ) -> Image:
            """Scroll scroll_amount wheel clicks at [x, y], or at the pointer if omitted."""
            x, y = coordinate or await env.sb.cursor()
            dx, dy = SCROLL[scroll_direction]
            return await env._shot(env.sb.scroll(x, y, dx * scroll_amount, dy * scroll_amount))

        @mcp.tool(name="type")
        async def type_(text: str) -> Image:
            """Type a string of text."""
            return await env._shot(env.sb.type(text))

        @mcp.tool
        async def key(text: str, repeat: int = 1) -> Image:
            """Press a key or chord, e.g. "Return" or "super+s" (super is Command), repeat times."""
            return await env._shot(env.sb.key(text.split("+"), repeat))

        @mcp.tool
        async def wait(duration: float) -> Image:
            """Wait duration seconds (at most 10), then take a screenshot."""
            return await env._shot(asyncio.sleep(min(duration, WAIT_MAX)))

        @mcp.tool
        async def submit() -> str:
            """Finish the episode and have it graded. Call through step, never directly."""
            raise RuntimeError("submit is handled by MacEnv.step")

        return mcp

    async def _shot(self, action=None, region=None) -> Image:
        """Run the action (a coroutine), then take the screenshot (zoom: only region, scaled up)."""
        if action is not None:
            await action
        png = await self.sb.screenshot()
        if region:
            full, out = Picture.open(io.BytesIO(png)), io.BytesIO()
            ImageOps.contain(full.crop(tuple(region)), full.size).save(out, "PNG")
            png = out.getvalue()
        self.last_shot = self.ep.shot(png)
        return Image(data=png, format="png")

    @property
    def state(self) -> State:
        if self.ep is None:
            return State()
        return State(episode_id=self.ep.id, step_count=fold(self.ep.events()).steps)

    def reset(self, seed=None, episode_id=None, **kw):
        raise NotImplementedError("use reset_async: one event loop for the sandbox")

    def _step_impl(self, action, timeout_s=None, **kw):
        raise NotImplementedError("MacEnv only takes MCP actions")

    async def reset_async(
        self, seed=None, episode_id=None, task="invoice", **kw
    ) -> CallToolObservation:
        if self.ep and fold(self.ep.events()).ended is None:
            await self._mask("reset before the episode ended")
        seed = seed or 0
        self.ep = Episode(
            self.runs / (episode_id or f"{task}-{seed}-{uuid.uuid4().hex[:8]}")
        )
        self.sb = self.inst = self.base = self.down = None
        self.digest = ""
        cfg, golden = self.config["episode"], self.config["sandbox"]["golden"]
        t0 = time.monotonic()
        try:
            await self.sweep(keeper(self.config))
            self.task, self.inst = self.tasks[task], self.ep.dir / "instance"
            self.make(task, seed, self.inst)
            self.digest = json.loads((self.inst / "meta.json").read_text())["digest"]
            t1 = time.monotonic()
            self.sb = await self.provision(golden, f"bom-{self.ep.id}")
            provision_s = time.monotonic() - t1
            await self._setup()
            guest = self.inst / "guest"  # PROTECTED holds guest paths or globs
            self.base = Baseline(
                {
                    f.relative_to(guest).as_posix(): sha256(f.read_bytes()).hexdigest()
                    for pattern in self.task.PROTECTED
                    for f in sorted(guest.glob(pattern))
                }
            )
            self.ep.event(
                "episode_started",
                task=task,
                seed=seed,
                digest=self.digest,
                vm=self.sb.name,
                golden=golden,
                build=golden_id(golden),
                version=code_version(),
                deadline=time.time() + cfg["deadline_s"],
                max_steps=cfg.get("max_steps_for", {}).get(task, cfg["max_steps"]),
                provision_s=round(provision_s, 3),
                setup_s=round(time.monotonic() - t0 - provision_s, 3),
                **({"policy": kw["policy"]} if "policy" in kw else {}),  # set by a runner
            )
            obs = await super().step_async(
                CallToolAction(tool_name="screenshot", arguments={})
            )
            if obs.error:
                raise RuntimeError(f"first screenshot: {obs.error.message}")
        except Exception as e:
            await self._mask(f"reset: {type(e).__name__}: {e}")
            raise
        obs.metadata = {
            "instruction": (self.inst / "instruction.md").read_text(),
            "episode_id": self.ep.id,
            "screen": list(Picture.open(io.BytesIO((self.ep.dir / self.last_shot).read_bytes())).size),
        }
        return obs

    async def _setup(self) -> None:
        guest = self.inst / "guest"
        for f in sorted(p for p in guest.rglob("*") if p.is_file()):
            rel = f.relative_to(guest).as_posix()
            await self.sb.put(f, rel)
            if f.suffix == ".csv":
                await self.seed_table(
                    self.sb, rel, rel.removesuffix(".csv") + ".numbers"
                )

    async def step_async(self, action, timeout_s=None, **kw):
        if not isinstance(action, CallToolAction):
            return await super().step_async(action, timeout_s=timeout_s, **kw)
        st = fold(self.ep.events()) if self.ep else None
        if st is None or st.ended:
            raise RuntimeError("no running episode: call reset first")
        if time.time() >= st.deadline:
            return await self._finish("deadline", action.tool_name)
        self.ep.event("tool_call", name=action.tool_name, args=action.arguments)
        if action.tool_name == "submit":
            return await self._finish("submitted", "submit")
        self.last_shot = None
        try:  # the deadline interrupts a long action, not only the next one
            obs = await asyncio.wait_for(super().step_async(action, timeout_s=timeout_s), st.deadline - time.time())
        except TimeoutError:
            self.ep.event("tool_result", ok=False, error="interrupted at the deadline")
            return await self._finish("deadline", action.tool_name)
        if obs.error and obs.error.error_type == ToolErrorType.TOOL_NOT_FOUND:
            names = ", ".join(self._get_server_tools(self.mcp_server))
            obs.error.message = f"unsupported action {action.tool_name!r}; supported: {names}"
        result = {"ok": obs.error is None}
        if self.last_shot:
            result["shot"] = self.last_shot
        if obs.error:
            result["error"] = obs.error.message
        self.ep.event("tool_result", **result)
        if obs.error and not await alive(self.sb):
            return await self._finish("sandbox_lost", action.tool_name)
        if action.tool_name != "wait" and st.steps + 1 >= st.max_steps:  # the last action allowed; a wait is not one
            return await self._finish("max_steps", action.tool_name)
        if time.time() >= st.deadline:  # the action ran past the deadline
            return await self._finish("deadline", action.tool_name)
        return obs

    async def _finish(self, reason: str, tool_name: str) -> CallToolObservation:
        t0 = time.monotonic()
        try:
            sub = await self._collect()
            grade = judge(self.task, self.inst, self.base, sub)
            self.ep.reward({**asdict(grade), "digest": self.digest})
            self.ep.event(  # the Submission minus its rows (out.csv), so judge can be rerun
                "ended",
                reason=reason,
                collect_s=round(time.monotonic() - t0, 3),
                submission={
                    "alive": sub.alive,
                    "hashes": sub.hashes,
                    "error": sub.error,
                },
            )
        except Exception as e:
            await self._mask(f"finish: {type(e).__name__}: {e}")
            raise
        with contextlib.suppress(Exception):
            await self.sb.stop()
        return CallToolObservation(
            tool_name=tool_name,
            done=True,
            reward=grade.reward,
            metadata={
                "reason": reason,
                "grade": asdict(grade),
                "episode_id": self.ep.id,
            },
        )

    async def _collect(self) -> Submission:
        """Guest-dependent failures become evidence (scored); host exceptions propagate (masked)."""
        sb = self.sb
        if not await alive(sb):
            return Submission(alive=False, error="the sandbox did not answer")
        paths = list(self.base.hashes)
        try:
            _, out = await sb.run(
                f"shasum -a 256 -- {' '.join(map(shlex.quote, paths))} 2>/dev/null </dev/null"
            )
        except Exception as e:
            return Submission(alive=False, error=f"hashing: {e}")
        found = {
            p: h for h, _, p in (line.partition("  ") for line in out.splitlines())
        }
        hashes = {p: found.get(p, "") for p in paths}
        local = self.ep.dir / "out.csv"
        try:
            await sb.run("mkdir -p bom")
            await self.export_table(sb, self.task.OUTPUT, "bom/out.csv")
            await sb.get("bom/out.csv", local)
            with local.open(newline="", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
        except Exception as e:
            return Submission(
                alive=True, rows=None, hashes=hashes, error=f"{type(e).__name__}: {e}"
            )
        return Submission(alive=True, rows=rows, hashes=hashes)

    async def _mask(self, reason: str) -> None:
        if fold(self.ep.events()).ended is None:
            self.ep.reward({"masked": reason, "digest": self.digest})
            self.ep.event("ended", reason="masked")
        if self.sb is not None:
            with contextlib.suppress(Exception):
                await self.sb.stop()

    def close(self) -> None:
        """OpenEnv calls this when a session ends: a WebSocket closed (in the session's worker thread),
        or after a stateless HTTP reset or step (on the server's loop). An Episode still running is
        masked and its VM deleted, on a loop of its own: sandbox.stop goes through the VM service,
        never the cua connection, which belongs to the loop that made it. Safe to call again."""
        if self.ep is not None and fold(self.ep.events()).ended is None:
            t = threading.Thread(target=asyncio.run, args=(self._mask("the client closed the session"),))
            t.start()
            t.join()
        super().close()
