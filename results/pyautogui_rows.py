"""Run every row of the manual's PyAutoGUI table on a real VM, through the manual's own code.

    uv run bom serve &   # one VM
    uv run python results/pyautogui_rows.py [URL]

It takes translate() and rollout() from docs/manual/connect.mdx as printed, swaps the policy for the
table's rows in order, then submits. No model is called. The reward is 0 (the clicks fix nothing);
what it shows is that each translated call runs on a real Mac. It prints each call's result.
"""

import json
import re
import sys
from pathlib import Path

PAGE = (Path(__file__).parents[1] / "docs/manual/connect.mdx").read_text()
BLOCKS = re.findall(r"```python\n(.*?)```", PAGE, re.S)
ROWS = [
    r.strip("|").split(" | ")
    for r in PAGE.split("| PyAutoGUI call | Tool calls |")[1]
    .split("\n\n")[0]
    .strip()
    .splitlines()[1:]
]

ns = {}
exec(next(b for b in BLOCKS if "def translate" in b), ns)
script = [
    tc
    for left, right in ROWS
    if not right.startswith("none")
    for tc in ns["translate"](re.findall(r"`([^`]*)`", left)[0])
] + [("submit", {})]
loop = next(b for b in BLOCKS if "async def rollout" in b)
loop = loop.replace("raise NotImplementedError", "return SCRIPT.pop(0)")
loop = loop.replace(
    "env.reset(task=task, seed=seed)",
    'env.reset(task=task, seed=seed, policy="pyautogui-rows")',
)
loop = loop.replace(
    'rollout("invoice", 0)',
    f'rollout("invoice", 0, {(sys.argv[1:] or ["http://127.0.0.1:8000"])[0]!r})',
)
run = {"SCRIPT": script}
exec(loop, run)
errors = [
    (name, args, out) for name, args, out in run["history"][1:] if isinstance(out, str)
]
print(
    json.dumps(
        {
            "episode": run["episode_id"],
            "calls": len(run["history"]) - 1,
            "errors": errors,
        }
    )
)
