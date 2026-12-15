"""bom: thin dispatch over make, MacEnv, the server and the sweep.

bom make TASK SEED OUT                       # an instance folder
bom episode TASK SEED --policy oracle|noop   # one Episode in-process; prints reward.json and reward
bom serve                                    # the OpenEnv server on 127.0.0.1:8000
bom cleanup                                  # delete VMs whose Episode has ended
bom image [BASE]                             # build the golden VM (one manual App Store step)
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from pathlib import Path

from openenv.core.env_server.mcp_types import CallToolAction

from . import numbers, sandbox
from .env import MacEnv, live, load_config

IMAGE_STEPS = """The golden VM {golden} is open in a VNC window (user lume, password lume).
  1. Open App Store, sign in with an Apple ID, install Numbers.
  2. Open Numbers once and close its welcome screen, then quit it.
  3. Optional: sign out of the App Store (Store > Sign Out).
Press Enter here when Numbers is installed."""


async def build_image(base: str, golden: str) -> None:
    """Clone base into golden, wait for the human step, then prove a CSV -> Numbers -> CSV round trip."""
    sb = await sandbox.provision(base, golden, display=True)
    try:
        print(IMAGE_STEPS.format(golden=golden))
        await asyncio.to_thread(input)
        code, out = await sb.run("test -d /Applications/Numbers.app")
        if code:
            raise SystemExit("Numbers is not in /Applications; run bom image again")
        print("Checking Numbers. If the VM asks to let Python control Numbers, click OK.")
        await sb.run("mkdir -p bom && printf 'a,b\\n1,2\\n' > bom/t.csv")
        await numbers.seed_table(sb, "bom/t.csv", "bom/t.numbers")
        await numbers.export_table(sb, "bom/t.numbers", "bom/t-out.csv")
        _, out = await sb.run("cat bom/t-out.csv; rm -rf bom; killall Numbers")
        if "1,2" not in out:
            raise SystemExit(f"Numbers round trip failed: {out!r}")
        print(f"Numbers round trip ok. {golden} is ready.")
    finally:
        await sb.stop(keep=True)


async def run_episode(env: MacEnv, task: str, seed: int, policy: str):
    """oracle works the control plane only: it seeds answer.json's expected rows onto OUTPUT."""
    await env.reset_async(task=task, seed=seed)
    if policy == "oracle":
        rows = json.loads((env.inst / "answer.json").read_text())["expected"]
        local = env.ep.dir / "oracle.csv"
        with local.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        await env.sb.run("mkdir -p bom")
        await env.sb.put(local, "bom/oracle.csv")
        await env.sb.run(f"rm -rf {env.task.OUTPUT!r}")
        await env.seed_table(env.sb, "bom/oracle.csv", env.task.OUTPUT)
    return await env.step_async(CallToolAction(tool_name="submit", arguments={}))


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
    e.add_argument("--policy", choices=["oracle", "noop"], default="noop")
    sub.add_parser("serve")
    sub.add_parser("cleanup")
    sub.add_parser("image").add_argument("base", nargs="?", default="bom-base")
    a = p.parse_args(argv)

    if a.cmd == "make":
        from . import tasks

        tasks.make(a.task, a.seed, a.out)
        print(a.out)
    elif a.cmd == "episode":

        async def go():
            env = MacEnv()
            obs = await run_episode(env, a.task, a.seed, a.policy)
            print(env.ep.dir / "reward.json", obs.reward)

        asyncio.run(go())
    elif a.cmd == "serve":
        import uvicorn

        uvicorn.run("backofficemac.server:app", host="127.0.0.1", port=8000)
    elif a.cmd == "image":
        asyncio.run(build_image(a.base, load_config()["sandbox"]["golden"]))
    elif a.cmd == "cleanup":
        cfg = load_config()
        golden, runs = cfg["sandbox"]["golden"], Path(cfg["episode"]["runs"])
        print(
            *asyncio.run(sandbox.sweep(lambda vm: vm == golden or live(runs, vm))),
            sep="\n",
        )


if __name__ == "__main__":
    main()
