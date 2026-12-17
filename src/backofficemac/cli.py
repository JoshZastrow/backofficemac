"""bom: thin dispatch over make, MacEnv, the server and the sweep.

bom make TASK SEED OUT                       # an instance folder
bom episode TASK SEED --policy oracle|noop|tamper|partial   # one Episode in-process; prints reward.json, reward
                                             # and the runner's teardown and wall seconds
bom serve [--host H] [--port P]              # the OpenEnv server, by default on 127.0.0.1:8000
bom mcp                                      # the environment as a local MCP server (Claude Desktop, Claude Code, Codex, opencode)
bom prune [--all [-f]]                       # delete leftover episode VMs; --all also the base and golden VMs
bom install                                  # Lume, its service, the base and golden VMs; rerun to resume
bom evaluate self [--trend | --why NAME | --full]  # grade this checkout against rubrics/self.md
bom report RUN_DIR... [-o FILE]              # counts, masked share and timings of the episodes under RUN_DIRs, as a readable
                                             # summary; -o FILE also saves it as JSON,
                                             # with the commit and the golden build this Mac has now
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import json
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from openenv.core.env_server.mcp_types import CallToolAction

from . import numbers, sandbox
from .env import MacEnv, golden_id, golden_marker, keeper, load_config

IMAGE_STEPS = """
A Mac window just opened, with Numbers in it. In that window:
  1. Whenever a box asks to access your screen, click Allow. It can show up a little later.
  2. In Numbers, click Continue on each welcome screen, then quit it (Command-Q).
If it asks for a password, type: lume
Then come back here and press Return."""

CHECK_STEPS = """Checking Numbers. Stay at the Mac window:
  - If it asks to allow control of Numbers, click Allow.
  - When Numbers asks to access your Contacts, click Don't Allow."""


GOLDEN_BUILD = 2  # bump when the build gains a step an existing golden lacks (2: Contacts, ADR0029)


def host_numbers() -> Path:
    """The App Store won't sign in inside a VM, so the golden VM gets the copy on this Mac."""
    for app in sorted(Path("/Applications").glob("Numbers*.app")):  # or "Numbers Creator Studio"
        return app
    raise SystemExit("Numbers is not on this Mac: install it from the App Store, then run bom install again.")


async def build_image(base: str, golden: str) -> None:
    """Clone base into golden, copy this Mac's Numbers in, wait for the human step, then prove a
    CSV -> Numbers -> CSV round trip. The shared folder garbles symlinks, so Numbers goes over as one archive."""
    app = host_numbers()
    with tempfile.TemporaryDirectory() as tmp:
        (share := Path(tmp) / "numbers").mkdir()
        print(f"Copying {app.name} into the virtual Mac (about a minute).")
        subprocess.run(["ditto", "-c", str(app), str(share / "Numbers.cpio")], check=True)
        sb, ok = await sandbox.provision(base, golden, display=True, share=share), False
        try:
            cmd = 'ditto -x "/Volumes/My Shared Files/numbers/Numbers.cpio" /Applications/Numbers.app'
            code, out = await sb.run(cmd + " && open /Applications/Numbers.app", timeout=600)
            if code:
                raise SystemExit(f"Copying Numbers failed: {out.strip()}")
            await sb.screenshot()  # macOS asks to allow screen access now, while a person is there to click Allow
            print(IMAGE_STEPS)
            await asyncio.to_thread(input)
            print(CHECK_STEPS)
            csv_ = "mkdir -p bom && printf 'a,b\\n1,2\\n' > bom/t.csv"
            await sb.run(csv_)
            with contextlib.suppress(RuntimeError):  # Numbers asks for Contacts on its first save (ADR0029)
                await numbers.seed_table(sb, "bom/t.csv", "bom/t0.numbers")
            for _ in range(150):
                if await numbers.contacts_answered(sb):
                    break
                await asyncio.sleep(2)
            else:
                raise SystemExit("Numbers never got an answer about Contacts. Run bom install again.")
            await sb.run(f"killall Numbers; sleep 2; {csv_}")  # the round trip starts clean
            await numbers.seed_table(sb, "bom/t.csv", "bom/t.numbers")
            await numbers.export_table(sb, "bom/t.numbers", "bom/t-out.csv")
            _, out = await sb.run("cat bom/t-out.csv; rm -rf bom; killall Numbers")
            if "1,2" not in out:
                raise SystemExit(f"Numbers round trip failed: {out!r}")
            golden_marker(golden).parent.mkdir(parents=True, exist_ok=True)
            golden_marker(golden).write_text(f"{GOLDEN_BUILD}\n")
            ok = True
        finally:
            await sb.stop(keep=ok)  # a golden VM exists only once it works


def install(base: str, golden: str) -> None:
    """Every step is skipped once done, so a failed install is finished by running it again."""
    if not shutil.which("brew"):
        raise SystemExit("Homebrew is missing: install it from https://brew.sh, then run bom install again.")
    brew = lambda *a: subprocess.run(["brew", *a, "lume"], capture_output=True, text=True)
    if brew("list", "--versions").returncode:
        subprocess.run(["brew", "install", "lume"], check=True)
    elif brew("outdated", "--quiet").stdout.strip():  # older Lume cannot read the image
        subprocess.run(["brew", "upgrade", "lume"], check=True)
    if not asyncio.run(sandbox.up()):
        subprocess.run(["brew", "services", "start", "lume"], check=True)
        until = time.monotonic() + 60
        while not asyncio.run(sandbox.up()):
            if time.monotonic() > until:
                raise SystemExit("The VM service did not start: run bom install again.")
            time.sleep(2)
    if base not in asyncio.run(sandbox.vms()):
        print("Downloading macOS (about 24 GB, once).")
        subprocess.run(["lume", "pull", "macos:26", base], check=True)
    marker = golden_marker(golden)
    if golden in asyncio.run(sandbox.vms()) and (not marker.exists() or marker.read_text().strip() != str(GOLDEN_BUILD)):
        print(f"{golden} was built by an older bom install and lacks a step episodes need.")
        input("Press Return to delete and rebuild it (about 15 minutes, at the Mac window), or Ctrl-C to keep it. ")
        asyncio.run(sandbox.sweep(lambda vm: vm != golden))
    if golden not in asyncio.run(sandbox.vms()):
        asyncio.run(build_image(base, golden))
    print("Back Office Mac is ready. Start the agent server with: bom serve")


async def run_episode(env: MacEnv, task: str, seed: int, policy: str):
    """oracle works the control plane only: it seeds answer.json's expected rows onto OUTPUT.
    tamper does the oracle's fix, then appends a byte to the first protected file (expect `tampered`).
    partial makes the first half (rounded down, at least one) of the oracle's row changes (expect `partial`)."""
    await env.reset_async(task=task, seed=seed, policy=policy)
    if policy in ("oracle", "tamper", "partial"):
        answer = json.loads((env.inst / "answer.json").read_text())
        rows, key = answer["expected"], answer["key"]
        if policy == "partial":
            have = {r[key]: r for r in answer["initial"]}
            todo = [r for r in rows if have.get(r[key]) != r]
            rows = list((have | {r[key]: r for r in todo[: max(1, len(todo) // 2)]}).values())
        local = env.ep.dir / "oracle.csv"
        with local.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        await env.sb.run("mkdir -p bom")
        await env.sb.put(local, "bom/oracle.csv")
        await env.sb.run(f"rm -rf {env.task.OUTPUT!r}")
        await env.seed_table(env.sb, "bom/oracle.csv", env.task.OUTPUT)
    if policy == "tamper":
        await env.sb.run(f"printf x >> {next(iter(env.base.hashes))!r}")
    return await env.step_async(CallToolAction(tool_name="submit", arguments={}))


def evaluate_self(trend: bool, why: str | None, full: bool = False) -> None:
    """Grade this checkout with LLM judges against rubrics/self.md, or read back the grade log."""
    from .rubrics import ClaudeClient, SelfGrader

    grader = SelfGrader(Path.cwd())
    if trend:
        print(grader.log.trend())
    elif why:
        print(grader.log.why(why) or f"No logged reasoning for {why!r} yet.")
    else:
        try:
            grader.datapoint()  # fail fast, before any paid call, if the rubric is missing or malformed
        except (FileNotFoundError, ValueError) as e:
            raise SystemExit(str(e))
        if full:
            print(asyncio.run(grader.grade(ClaudeClient())).report())
        else:
            from .rubrics.recursive import RLM
            from .rubrics.store import load_repo

            rlm = RLM(load_repo(grader.repo))
            print(asyncio.run(grader.grade(rlm, rlm.store.overview())).report())


def view(paths: list[Path], no_open: bool, port: int | None, edit: bool) -> None:
    """Run the viewer (viewer/app.py, a marimo app) on this Mac only. --edit opens a copy as a notebook.
    Two Episode folders of the same task inputs open side by side; any other pair exits with code 2."""
    import importlib.util
    import sys

    if not importlib.util.find_spec("marimo"):
        raise SystemExit("bom view needs the viewer extra: run the install script again, or pip install 'backofficemac[view]'")
    from .viewer import compare, records

    runs = Path(load_config()["episode"]["runs"]).expanduser()
    if len(paths) > 2:
        raise SystemExit("bom view takes one folder, or two Episode folders to compare")
    path = (paths[0] if paths else runs).expanduser().resolve()
    other = paths[1].expanduser().resolve() if len(paths) == 2 else None
    if other:
        eps = [{"name": str(p), "started_at": None, "header": records.header(p)} for p in (path, other)]
        why = next((f"{p} is not an Episode folder" for p in (path, other) if not (p / "events.jsonl").is_file()),
                   None) or compare.pair(*eps)
        if why:
            print(f"bom view: cannot compare: {why}", file=sys.stderr)
            raise SystemExit(2)
    if not records.find([path]):
        raise SystemExit(f"no episode folders (with events.jsonl) at or under {path}")
    app = Path(__file__).parent / "viewer" / "app.py"
    if edit:  # your own copy to add cells to; the packaged app is never edited
        app = Path("bom_view.py").resolve()
        if not app.exists():
            shutil.copyfile(Path(__file__).parent / "viewer" / "app.py", app)
        print(f"notebook: {app}", flush=True)
    cache = Path(tempfile.mkdtemp(prefix="bom-view-"))  # inputs made again for trimmed copies
    cmd = [sys.executable, "-m", "marimo", "edit" if edit else "run", str(app), "--host", "127.0.0.1",
           *(["--port", str(port)] if port else []), *(["--headless"] if no_open else []),
           "--", "--path", str(path), *(["--compare", str(other)] if other else []), "--runs", str(runs),
           "--cache", str(cache)]
    child = subprocess.Popen(cmd)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)  # a kill stops marimo and cleans up like Ctrl-C
    try:
        with contextlib.suppress(KeyboardInterrupt):
            child.wait()
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=10)
        shutil.rmtree(cache, ignore_errors=True)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="bom")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("task")
    m.add_argument("seed", type=int)
    m.add_argument("out", type=Path)
    e = sub.add_parser("episode")
    e.add_argument("task")
    e.add_argument("seed", type=int)
    e.add_argument("--policy", choices=["oracle", "noop", "tamper", "partial"], default="noop")
    sv = sub.add_parser("serve", help="the OpenEnv server for training harnesses")
    sv.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to take harnesses on other machines (no auth)")
    sv.add_argument("--port", type=int, default=8000, help="one port per server, one server per VM slot")
    pr = sub.add_parser("prune", help="delete leftover episode VMs")
    pr.add_argument("--all", action="store_true", help="also delete the base and golden VMs (bom install rebuilds them)")
    pr.add_argument("-f", "--force", action="store_true", help="do not ask before --all")
    sub.add_parser("mcp", help="serve the environment to an MCP client over stdio")
    sub.add_parser("install")
    ev = sub.add_parser("evaluate").add_subparsers(dest="what", required=True).add_parser("self")
    ev.add_argument("--trend", action="store_true", help="every logged grading, oldest first")
    ev.add_argument("--why", metavar="CRITERION", help="the judge's latest reasoning for one criterion")
    ev.add_argument("--full", action="store_true", help="each judge reads the whole repo instead of searching it (ADR0027; ADR0030 is the default)")
    rp = sub.add_parser("report", help="summarize episode folders: results, rewards, failed checks, timings")
    rp.add_argument("dirs", nargs="+", type=Path, metavar="RUN_DIR")
    rp.add_argument("-o", "--out", type=Path, help="also save the summary as JSON (run.json)")
    vw = sub.add_parser("view", help="look at episodes in the browser (read-only, this Mac only)")
    vw.add_argument("path", nargs="*", type=Path,
                    help="an episode folder, or a folder of them (default: the runs folder); "
                         "two episode folders of one instance open side by side")
    vw.add_argument("--no-open", action="store_true", help="print the address without opening the browser")
    vw.add_argument("--port", type=int, help="default: 2718, or the next free port")
    vw.add_argument("--edit", action="store_true", help="open a copy (./bom_view.py) as a notebook to add your own cells")
    a = p.parse_args(argv)

    if a.cmd == "make":
        from . import tasks

        tasks.make(a.task, a.seed, a.out)
        print(a.out)
    elif a.cmd == "episode":

        async def go():
            env, t0 = MacEnv(), time.monotonic()
            obs = await run_episode(env, a.task, a.seed, a.policy)
            teardown = time.time() - env.ep.events()[-1]["at"]  # the VM is deleted after `ended`
            print(env.ep.dir / "reward.json", obs.reward,
                  f"teardown_s={teardown:.1f} wall_s={time.monotonic() - t0:.1f}")

        asyncio.run(go())
    elif a.cmd == "serve":
        import uvicorn

        uvicorn.run("backofficemac.server:app", host=a.host, port=a.port)
    elif a.cmd == "evaluate":
        evaluate_self(a.trend, a.why, a.full)
    elif a.cmd == "install":
        cfg = load_config()["sandbox"]
        install(cfg["base"], cfg["golden"])
    elif a.cmd == "prune":
        keep = keeper(load_config())
        if a.all:
            ask = "Delete every Back Office Mac VM, including the 24 GB macOS image? [y/N] "
            if not (a.force or input(ask).strip().lower() == "y"):
                return
            keep = lambda vm: False
        print(*asyncio.run(sandbox.sweep(keep)), sep="\n")
    elif a.cmd == "report":
        import os
        import sys

        from .report import render, report

        git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
        eps = sorted({f.parent for d in a.dirs for f in d.glob("**/events.jsonl")})
        head = {"commit": git.stdout.strip() if git.returncode == 0 else "",
                "golden": golden_id(load_config()["sandbox"]["golden"])}
        summary = {**head, **report(eps)}
        print(render(summary, color=sys.stdout.isatty() and not os.environ.get("NO_COLOR")))
        if a.out:
            a.out.write_text(json.dumps(summary, indent=2) + "\n")
            print(f"\nSaved the JSON summary to {a.out}")
    elif a.cmd == "view":
        view(a.path, a.no_open, a.port, a.edit)
    elif a.cmd == "mcp":
        from .mcp import serve

        serve()


if __name__ == "__main__":
    main()
