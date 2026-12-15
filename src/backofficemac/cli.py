"""bom: thin dispatch over make, MacEnv, the server and the sweep.

bom make TASK SEED OUT                       # an instance folder
bom episode TASK SEED --policy oracle|noop   # one Episode in-process; prints reward.json and reward
bom serve                                    # the OpenEnv server on 127.0.0.1:8000
bom cleanup                                  # delete VMs whose Episode has ended
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from pathlib import Path

from openenv.core.env_server.mcp_types import CallToolAction

from . import sandbox
from .env import MacEnv, live, load_config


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
    elif a.cmd == "cleanup":
        cfg = load_config()
        golden, runs = cfg["sandbox"]["golden"], Path(cfg["episode"]["runs"])
        print(
            *asyncio.run(sandbox.sweep(lambda vm: vm == golden or live(runs, vm))),
            sep="\n",
        )


if __name__ == "__main__":
    main()
