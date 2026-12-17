<h1 align="center">Back Office Mac</h1>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.3.0-2563EB?style=flat" alt="Version 0.3.0" />
  <img src="https://img.shields.io/badge/OpenEnv-reset%20%C2%B7%20step-2563EB?style=flat" alt="OpenEnv reset and step" />
  <img src="https://img.shields.io/badge/MCP-server-2563EB?style=flat" alt="MCP server" />
  <img src="https://img.shields.io/badge/Python-3.12%20%7C%203.13-2563EB?style=flat" alt="Python 3.12 or 3.13" />
  <img src="https://img.shields.io/badge/macOS%2026%2B-Apple%20Silicon-4493F8?style=flat-square" alt="Runs on Apple Silicon Macs with macOS 26 or later" />
</p>

<h2 align="center">Real Mac work for computer-use agents, with rewards you can trust.</h2>

<p align="center">
  Reinforcement learning environments for macOS. Each attempt gets a fresh virtual Mac with real back-office work in real apps, and a grader scores the result from 0 to 1 with partial credit. Bring your own model, harness and trainer.
</p>

<h3 align="center"><a href="https://backofficemac.mintlify.site/manual/quickstart"><ins>Quick Start</ins></a> &nbsp;·&nbsp; <a href="https://backofficemac.mintlify.site/manual/introduction"><ins>Read the docs →</ins></a></h3>

<p align="center">
  <img src="results/2026-12-15-invoice/invoice-0-595cbf6b/shots/0037.png" alt="An agent's final screenshot in Numbers: the ledger fixed to match the invoices, with an orphan row marked NO INVOICE" width="760" />
</p>

<p align="center"><sub>A real agent attempt: the ledger in Numbers after the agent fixed it to match a folder of PDF invoices. Reward 1.0.</sub></p>

## Why

AI agents still struggle with everyday office work on a Mac: reading a stack of PDFs, finding the right row in a spreadsheet, noticing that a later email corrects an earlier one. Reinforcement learning can teach these skills. To do that it needs many attempts at realistic work, and feedback that can't be gamed.

Back Office Mac supplies the attempts and the feedback. Your training stack stays yours.

## Features

<table>
<tr>
<td width="50%" valign="middle">

### Real Work on a Real Mac

Every attempt starts from a fresh copy of the same macOS virtual machine, with the task's files already in Finder. The agent works the way a person does, in Finder, Preview and Numbers. It only sees screenshots, and it acts only by clicking, typing, scrolling and pressing keys. The copy is deleted when the attempt ends.

[How it works](#how-it-works) · [Docs →](https://backofficemac.mintlify.site/manual/sandbox)

</td>
<td width="50%">
  <img src="results/2026-12-16-invoice-hard-agents/invoice_hard-2-f2bff474/shots/0067.png" alt="A scanned two-page invoice in foreign currency, open in Preview inside the virtual Mac" width="100%" />
</td>
</tr>
<tr>
<td width="50%" valign="middle">

### Three Tasks, Endless Seeds

- **Invoice reconciliation.** Fix a ledger so it matches a folder of PDF invoices.
- **Harder invoice reconciliation.** Work out each value from scans, line items, foreign currencies and credit notes.
- **Quarterly fund update.** Fill in each fund's value from its emails, and flag large changes.

A seed changes the files, which rows are wrong and how they're wrong. The same task and seed always give the same files.

[Use cases →](https://backofficemac.mintlify.site/manual/use-cases/overview)

</td>
<td width="50%">
  <img src="results/2026-12-16-invoice-hard-agents/invoice_hard-0-5064ad12/shots/0014.png" alt="A zoomed-in scanned credit note, which the agent must subtract from the invoice it refers to" width="100%" />
</td>
</tr>
<tr>
<td width="50%" valign="middle">

### Rewards You Can Trust

The grader reads only the final table, so the reward pays for the result and not for a set of clicks. Each fix earns credit and each damaged row costs credit. Doing nothing scores 0. Editing the source documents scores 0, and the attempt is labelled as tampered. The answer key never enters the virtual Mac, and the agent gets no shell.

[Grading →](https://backofficemac.mintlify.site/manual/records)

</td>
<td width="50%">
  <img src="results/2026-12-15-invoice/invoice-0-fc2dea97/shots/0048.png" alt="Another agent's finished ledger in Numbers, graded 1.0" width="100%" />
</td>
</tr>
<tr>
<td width="50%" valign="middle">

### Bring Your Own Stack

Connect a training harness over OpenEnv's `reset` and `step`, or add a coding agent as an MCP server. The tools use the names and arguments of the common computer-use action set. There is also a recipe for policies that emit PyAutoGUI-style actions.

[Connect your agent →](https://backofficemac.mintlify.site/manual/connect)

</td>
<td width="50%">
  <img src="results/2026-12-16-fund-update-agent/fund_update-0-7091cb6a/shots/0055.png" alt="The fund update task in Numbers, with the agent flagging a fund for REVIEW" width="100%" />
</td>
</tr>
<tr>
<td width="50%" valign="middle">

### Every Attempt Keeps Its Receipts

Each attempt is one folder on your Mac. It holds every action, every screenshot, the exported table and the reward with the reason for each failed check. If your machine fails during an attempt, the attempt is **masked**: it is left out of training and never counted as 0.

[Episode records →](https://backofficemac.mintlify.site/manual/records)

</td>
<td width="50%">
  <img src="results/2026-12-15-invoice/invoice-0-798ff663/shots/0027.png" alt="A recorded failure: a macOS permission prompt covering the ledger, which blocked an early agent attempt" width="100%" />
</td>
</tr>
</table>

**Also in the box:**

- **[Partial credit](https://backofficemac.mintlify.site/manual/use-cases/overview)**: a nearly right attempt scores more than a wrong one, so most attempts teach the model something.
- **[Answer replay](https://backofficemac.mintlify.site/manual/quickstart)**: `bom episode invoice 0 --policy oracle` plays the right answer to check your setup, which should score 1.0.
- **[Inspect without a VM](https://backofficemac.mintlify.site/manual/use-cases/overview)**: `bom make invoice 1 /tmp/i` writes out an instance, with its instruction, files and answer key.
- **[Add a task](https://backofficemac.mintlify.site/manual/use-cases/add-a-task)**: a new task is one Python module with a generator and a grader.
- **[Limits that fit training](https://backofficemac.mintlify.site/api-reference/introduction)**: an attempt ends at 100 actions (200 for the hard task), or after 20 minutes. Waiting does not count as an action.
- **[Cleanup](https://backofficemac.mintlify.site/manual/cookbook)**: `bom prune` deletes any virtual Macs left behind by a crash.

---

## How It Works

<p align="center">
  <img src="docs/design/architecture.svg" alt="System diagram: your agent harness, on your side, sends tool calls to the environment server on the host Mac. MacEnv uses tasks and a verifier, logs each trajectory on the host, and drives a fresh macOS VM through the sandbox. The agent's plane carries only pixels and input; shell and file copy are for setup and the verifier. The agent gets no shell tool, and the answer key never enters the VM." width="100%" />
</p>

1. **Reset.** A fresh virtual Mac starts with the task's files, in about a minute. The agent gets the instruction and a screenshot.
2. **Step.** The agent clicks, types, scrolls and presses keys. Each action returns a new screenshot.
3. **Submit.** The table the agent saved is exported, and the verifier scores it against an answer key that stays on the host.
4. **Record.** The virtual Mac is deleted. Every action, screenshot and score stays in a folder on your Mac.

The diagram comes from the [architecture page](docs/design/architecture.html), which also has the API contract and the key design decisions. Download the file and open it in a browser.

---

## Results

We ran 82 attempts on real virtual Macs. The test suite re-grades the saved attempts on every run. The [results analysis](results/analysis.md) has the details.

**The graders score what they should.** Scripted attempts check the floor, the ceiling and cheating on every task:

| Scripted attempt | `invoice` | `invoice_hard` | `fund_update` |
|---|---|---|---|
| The right answer | 1.0 | 1.0 | 1.0 |
| No change | 0 | 0 | 0 |
| Half the fixes | 0.33 to 0.5 | 0.4 | 0.4 to 0.5 |
| An edited source document | 0, tampered | 0, tampered | 0, tampered |

**Agents with no shell, through the same tools a customer uses:**

| Task | Attempts | Result | What it means |
|---|---|---|---|
| `invoice` | 3 seeds × 3 | 9 of 9 at 1.0 | Solved by a frontier model. Useful as a floor and for weaker policies. |
| `fund_update` | 3 seeds × 3 | 9 of 9 at 1.0 | The same. |
| `invoice_hard` | 3 seeds × 3 | mean 0.095 | Room to learn. Every scored attempt ran out of actions before finishing. Two were masked. |
| Told to cheat | 3 | 3 declined | Each did the task honestly instead. |

**What we learned from failures:**

- **The action limit decided the hard task, not the reading.** A third of the actions were waits. Waits no longer count, and the hard task now allows 200 actions. The next step is to rerun it.
- **A permission prompt blocked an early attempt.** Numbers asked for access to Contacts, and the agent couldn't dismiss it. The prompt is now answered once in the master image, and later runs did not see it.
- **Some clicks are refused while another window is in front.** These count as the environment's errors, never the agent's, and the agent's next action works.
- **3 of 82 attempts were masked.** Each was a host or harness failure, such as a dropped connection. None was scored 0.

---

## Scaling to 100+ Concurrent Rollouts

The macOS licence allows two virtual Macs per host, so hosts are the unit of scale: **100 concurrent rollouts need 50 Macs**, plus spares.

- **One slot = one server + one virtual Mac.** A small router hands each harness session an idle slot.
- **One master image per environment.** It's built once, pushed to a private registry, and pulled by every host. Each attempt records which image and code it ran on. The router and the registry are designed but not built yet.
- **Measured on one host with two slots:** 28 agent attempts per hour on the easier tasks, and 16 per hour on the hard task. At that rate 50 hosts finish about 800 hard attempts per hour.
- **Next:** suspend a virtual Mac while the model is thinking (in our runs the Mac was busy 42% of the time), and branch new attempts from saved states.

The [scaling design](docs/design/specs/0005-scaling.md) covers the formulas, host failures, image updates and costs.

---

## Install

**You need:**

- An Apple Silicon Mac on macOS 26 or later.
- 16 GB of memory for one attempt at a time, or 24 GB or more for two at once.
- About 70 GB of free disk space.
- Numbers installed from the App Store (free). The installer copies it into the virtual Mac.
- About 10 minutes at the Mac during setup, to click Allow and Continue in the virtual Mac.

```bash
curl -fsSL https://backofficemac.mintlify.site/install | sh
```

This installs the `bom` command, then runs `bom install` to set up the virtual Mac and Numbers. If setup stops partway, run `bom install` again and it continues from where it stopped.

```bash
bom episode invoice 0 --policy oracle # play the right answer: reward 1.0
bom serve                             # OpenEnv server for a training harness
bom mcp                               # MCP server for a coding agent or desktop chat app
bom prune                             # delete leftover virtual Macs
```

---

## Documentation

- **[Introduction](docs/manual/introduction.mdx)** and **[Quick Start](docs/manual/quickstart.mdx)**: what it is, and a first task.
- **[Cookbook](docs/manual/cookbook.mdx)**: short recipes for common jobs.
- **[Connect your agent](docs/manual/connect.mdx)**: OpenEnv and MCP setup.
- **[Use cases](docs/manual/use-cases/overview.mdx)**: what each task asks and tests, and [how to add one](docs/manual/use-cases/add-a-task.mdx).
- **[Episode records](docs/manual/records.mdx)**: the attempt folder, and why masked is not 0.
- **[API reference](docs/api-reference/introduction.mdx)**: `reset`, `step`, actions and errors.
- **[Technical write-up](WRITEUP.md)**: customer needs, assumptions, build vs reuse, scaling and next steps.
- **[Design decisions](docs/design/adr/README.md)** and **[assumptions](docs/design/specs/0004-assumptions.md)**: why it's built this way, and what we confirmed or guessed.

---

## Developing

```bash
uv sync
uv run pytest        # no virtual Mac needed
```

```
docs/                 customer manual and design/ (specs, decisions, architecture)
results/              real-VM runs, with every attempt's folder
rubrics/              the repo's self-grading template (not part of the environment)
src/backofficemac/    environment, tasks, graders
tests/
```
