---
title: "Installation guide"
description: "Install Back Office Mac, build the macOS image, and connect your agent."
---

## What you get

Back Office Mac runs back-office tasks in real macOS virtual machines, so you can train and test computer-use agents on them. Your agent sees screenshots and sends clicks and keystrokes. When it calls `submit`, the environment grades the work and returns a reward between 0 and 1.

When you finish this guide, your Mac will have:

- **A golden macOS image** (`bom-golden`): macOS 15 with Apple Numbers installed. Every episode runs in a fresh copy that is deleted afterwards.
- **The `bom` command**, which makes tasks, runs test episodes and starts the server.
- **An OpenEnv server** at `http://127.0.0.1:8000` that your agent harness connects to.

Plan about 1 hour. Most of it is a one-time 18 GB download.

## Before you start

| Item | Requirement |
| --- | --- |
| Mac | Apple Silicon (M1 or later). Intel Macs cannot run the VMs. |
| macOS | 13 Ventura or later. Tested on macOS 15.6. |
| Free disk | 60 GB: the 24 GB base image, the golden copy, and one episode VM at a time. |
| Memory | 16 GB or more. Each VM uses 8 GB. |
| Apple ID | Needed once, to install Numbers from the App Store inside the VM. |
| Network | A fast connection for the 18 GB image download. |

You also need an administrator account on your Mac to install Homebrew.

## Step 1: Install the tools

Back Office Mac uses three tools: Homebrew to install software, Lume to run macOS VMs, and uv to run Python. Open **Terminal** and run each command.

1. Install Homebrew (skip this if `brew --version` already works):

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

2. Install Lume, version 0.6 or later. Older versions cannot read the macOS image.

```bash
brew install lume
lume --version
```

3. Install uv:

```bash
brew install uv
uv --version
```

4. Start the Lume service and leave this Terminal window open. Back Office Mac creates and deletes VMs through it.

```bash
lume serve
```

Open a new Terminal window for the remaining steps.

## Step 2: Install Back Office Mac

1. Download the code and install its Python packages. uv downloads the right Python version for you.

```bash
git clone https://github.com/JoshZastrow/backofficemac.git
cd backofficemac
uv sync
```

2. Run the test suite. It needs no VM and finishes in a few seconds. Every test should pass.

```bash
uv run pytest
```

3. Make one task to see what an agent gets. This writes invoice PDFs, a ledger and the agent's instructions into a folder.

```bash
uv run bom make invoice 0 /tmp/invoice-0
open /tmp/invoice-0
```

## Step 3: Build the macOS image

You build the golden image once. It takes about 30 minutes, mostly downloading. You install Numbers by hand, because the App Store needs your Apple ID.

1. Download macOS 15 as the base VM `bom-base`. This is an 18 GB download and uses 24 GB of disk.

```bash
lume pull macos:15 bom-base
```

2. Start the image builder:

```bash
uv run bom image
```

It copies `bom-base` to `bom-golden`, starts it, and opens its screen in a window on your Mac.

3. In the VM window, log in with user **lume** and password **lume** if asked.
4. Open **App Store**, sign in with your Apple ID, and install **Numbers**.
5. Open Numbers once, close its welcome screen, then quit Numbers (Command-Q).
6. Optional: sign out of the App Store (**Store > Sign Out**). The image does not need your Apple ID after this.
7. Go back to Terminal and press **Return**.

The builder then checks that Numbers can open and save a spreadsheet. If the VM asks whether Python may control Numbers, click **OK**. The image keeps that permission.

When you see `Numbers round trip ok. bom-golden is ready.`, the image is done. The builder shuts the VM down and keeps it for all later episodes.

## Step 4: Check that it works

Run two test episodes: one that always passes and one that always fails. Each starts a fresh VM, grades it and deletes it, in about 2 minutes.

1. The perfect answer. This writes the correct ledger straight into the VM, then submits. Expect a reward of `1.0`.

```bash
uv run bom episode invoice 0 --policy oracle
```

2. No answer. This submits without changing anything. Expect a reward of `0.0`.

```bash
uv run bom episode invoice 0 --policy noop
```

Each command prints the path to its `reward.json` and the reward. Everything an episode did is in its folder under `runs/`:

| File | What it holds |
| --- | --- |
| `events.jsonl` | Every action and result, one line each |
| `shots/` | A screenshot after each action |
| `reward.json` | The reward, the label (`success`, `partial`, `fail`, `tampered`) and each check |
| `instance/` | The task as generated, including its answer key |

## Step 5: Connect your agent

Your agent talks to Back Office Mac through an [OpenEnv](https://pypi.org/project/openenv/) server. It runs one episode at a time.

1. Start the server and leave it running:

```bash
uv run bom serve
```

2. From your harness, connect, reset to a task, and send actions as tool calls. Every action returns a new screenshot. `submit` ends the episode and returns the reward.

```python
from openenv.core.mcp_client import MCPToolClient
from openenv.core.env_server.mcp_types import CallToolAction

async with MCPToolClient(base_url="http://127.0.0.1:8000") as env:
    obs = (await env.reset(task="invoice", seed=0)).observation
    print(obs.metadata["instruction"])
    step = await env.step(CallToolAction(tool_name="left_click", arguments={"coordinate": [512, 384]}))
    # ... more actions ...
    step = await env.step(CallToolAction(tool_name="submit", arguments={}))
    print(step.reward, step.observation.metadata["grade"])
```

Send actions with `step`, as above, so that each one is logged and counted against the limits.

| Tool | Arguments |
| --- | --- |
| `screenshot` | none |
| `left_click`, `double_click`, `right_click` | `coordinate` \[x, y\] |
| `left_click_drag` | `start_coordinate`, `coordinate` |
| `scroll` | `coordinate`, `scroll_direction` (`up` or `down`), `scroll_amount` |
| `type` | `text` |
| `key` | `text`, such as `cmd+s` |
| `wait` | `duration` in seconds |
| `submit` | none: ends the episode and grades it |

The screen is 1024 × 768 pixels. An episode ends after 100 actions or 20 minutes. Change these limits in `environment.toml`.

Tasks: `invoice` (reconcile a ledger against invoice PDFs) and `fund_update` (fill in quarterly figures from email). `fund_update` also needs an AgentMail inbox, set in `environment.toml` under `[mail]`.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `lume pull` fails with "unsupported layer type" | Your Lume is too old. Run `brew upgrade lume`, delete the partial VM with `rm -rf ~/.lume/bom-base`, and pull again. |
| `bom` cannot reach Lume (connection refused on port 7777) | `lume serve` is not running. Start it in its own Terminal window. |
| A VM never comes up (timeout after 5 minutes) | Check free disk with `df -h ~` and free memory. Close other VMs and try again. |
| `Numbers is not in /Applications` | The App Store install did not finish. Run `uv run bom image` again. |
| The builder stops after you press Return | The VM asked to let Python control Numbers. Click **OK** in the VM window. |
| A reward is missing and `reward.json` says `masked` | The host failed, not the agent: the VM did not start or was lost. The episode is not scored. Run it again. |

## Cleanup

Episode VMs are deleted when an episode ends. If a run is interrupted, delete the leftovers. This keeps the golden image and any episode still running.

```bash
uv run bom cleanup
```

To remove Back Office Mac entirely, delete its VMs and folder:

```bash
lume delete bom-golden
lume delete bom-base
rm -rf backofficemac
```
