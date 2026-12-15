---
title: "Installation guide"
description: "Install Back Office Mac with one command and connect your agent."
---

## What you need

- A Mac with Apple Silicon (M1 or later), on macOS 13 or later
- 60 GB of free disk space
- An Apple ID, to install Numbers once

## Install

Open **Terminal**, paste this line, and press **Return**:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/JoshZastrow/backofficemac/main/install.sh)"
```

It takes about 30 minutes, most of it a one-time download. It may ask for your Mac password.

Partway through, a Mac window opens. In that window:

1. Open **App Store**, sign in with your Apple ID, and install **Numbers**.
2. Open Numbers once, then quit it (Command-Q).
3. Go back to Terminal and press **Return**.

If the window asks for a password, type `lume`. If it asks to let Python control Numbers, click **OK**.

You are done when Terminal says **Back Office Mac is ready.** Open a new Terminal window before you use the `bom` command.

## Check that it works

```bash
bom episode invoice 0 --policy oracle
```

This runs one task with the correct answer filled in. It takes about 2 minutes and should print a reward of `1.0`.

## Connect your agent

Start the server and leave it running:

```bash
bom serve
```

Your agent connects to `http://127.0.0.1:8000`. It gets a screenshot after every action, and `submit` ends the task and returns a reward from 0 to 1.

```python
from openenv.core.mcp_client import MCPToolClient
from openenv.core.env_server.mcp_types import CallToolAction

async with MCPToolClient(base_url="http://127.0.0.1:8000") as env:
    obs = (await env.reset(task="invoice", seed=0)).observation
    print(obs.metadata["instruction"])
    step = await env.step(CallToolAction(tool_name="left_click", arguments={"coordinate": [512, 384]}))
    # ... more actions ...
    step = await env.step(CallToolAction(tool_name="submit", arguments={}))
    print(step.reward)
```

| Action | Arguments |
| --- | --- |
| `screenshot` | none |
| `left_click`, `double_click`, `right_click` | `coordinate` [x, y] |
| `left_click_drag` | `start_coordinate`, `coordinate` |
| `scroll` | `coordinate`, `scroll_direction` (`up` or `down`), `scroll_amount` |
| `type` | `text` |
| `key` | `text`, such as `cmd+s` |
| `wait` | `duration` in seconds |
| `submit` | none: ends the task and scores it |

The screen is 1024 × 768. A task ends after 100 actions or 20 minutes. Each run is saved in a `runs/` folder: every action, a screenshot after each one, and the score.

## If something goes wrong

- **The install stopped.** Run `bom install`. It picks up where it stopped.
- **A run was interrupted.** Run `bom cleanup` to delete the leftover virtual Macs.
- **The score says `masked`.** Your Mac had a problem, not your agent. Run the task again.
