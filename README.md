# Back Office Mac

macOS computer-use RL environments: native back-office tasks (e.g. invoice reconciliation, quarterly fund updates) running in isolated macOS VMs, exposed through an [OpenEnv](https://pypi.org/project/openenv/) `reset` / `step` / `state` interface with partial-credit graders.

See [`docs/design/specs/0001-macos-rl-environments.md`](docs/design/specs/0001-macos-rl-environments.md) for the design outline.

## Prerequisites

- Apple Silicon Mac on macOS 26 or later (the VM runs macOS 26, and a VM cannot be newer than its host)
- 16 GB of memory for one episode at a time; 24 GB or more for two at once (two VMs used 7.3 GB of host memory together, measured)
- About 70 GB of free disk: the macOS image (29 GB) and the golden VM (30 GB) as measured, room for the download, and about 1.5 GB per running episode
- An Apple ID signed in to the App Store on this Mac, and Numbers installed from it (free). The VM has no account: the installer copies your Numbers into it
- About 10 minutes at the Mac during `bom install`, to click Allow and Continue in the VM (macOS asks a person, not a script)

## Install

```bash
curl -fsSL https://backofficemac.mintlify.site/install | sh
```

This installs the `bom` command, then runs `bom install`, which sets up the macOS VM and Numbers. The guide is at https://backofficemac.mintlify.site/manual/quickstart.

## Use

```bash
bom install                           # set up, or finish a stopped install
bom episode invoice 0 --policy oracle # one task with the right answer: reward 1.0
bom serve                             # OpenEnv server for a training harness
bom mcp                               # MCP server for Claude Code, Codex, opencode, Claude Desktop
bom prune                             # delete leftover episode VMs
```

## Read more

Manual:
- [Introduction](docs/manual/introduction.mdx): what Back Office Mac is and why it matters.
- [Quick Start](docs/manual/quickstart.mdx): hardware, install and a first task.
- [Cookbook](docs/manual/cookbook.mdx): short recipes for common jobs.
- [Connect your agent](docs/manual/connect.mdx): OpenEnv and MCP setup.
- [Episode records](docs/manual/records.mdx): the run folder, `events.jsonl`, `reward.json`, masked vs 0.
- [Use Cases](docs/manual/use-cases/overview.mdx): what each task asks and tests, how seeds change it, and [how to add a task](docs/manual/use-cases/add-a-task.mdx).
- [API Reference](docs/api-reference/introduction.mdx): `reset`, `step`, actions and errors.
- [Customize the virtual Mac](docs/manual/sandbox.mdx): what's in the template.

Results and design:
- [Results analysis](results/analysis.md): real-VM runs, rewards and failure modes.
- [Assumptions](docs/design/specs/0004-assumptions.md): what we confirmed and what we guessed.
- [Decisions](docs/design/adr/README.md): the ADR index.

## Develop

```bash
uv sync
uv run pytest
```

## Layout

```
docs/                 customer manual (Mintlify) and design/ (TRD, spec)
rubrics/              the repo's self-grading template (not part of the environment)
src/backofficemac/    environment, tasks, graders
tests/
```
