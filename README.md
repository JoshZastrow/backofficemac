# Back Office Mac

macOS computer-use RL environments: native back-office tasks (e.g. invoice reconciliation, quarterly fund updates) running in isolated macOS VMs, exposed through an [OpenEnv](https://pypi.org/project/openenv/) `reset` / `step` / `state` interface with partial-credit graders.

See [`docs/design/specs/0001-macos-rl-environments.md`](docs/design/specs/0001-macos-rl-environments.md) for the design outline.

## Prerequisites

- Apple Silicon Mac on macOS 26 or later (the VM runs macOS 26, and a VM cannot be newer than its host)
- 16 GB of memory or more

## Install

```bash
curl -fsSL https://backofficemac.mintlify.site/install | sh
```

This installs the `bom` command, then runs `bom install`, which sets up the macOS VM and Numbers. The guide is at https://backofficemac.mintlify.site/manual/index.

## Use

```bash
bom install                           # set up, or finish a stopped install
bom episode invoice 0 --policy oracle # one task with the right answer: reward 1.0
bom serve                             # OpenEnv server for a training harness
bom mcp                               # MCP server for Claude Code, Codex, opencode, Claude Desktop
bom prune                             # delete leftover episode VMs
```

- [Connect your agent](docs/manual/connect.mdx): OpenEnv and MCP setup.
- [Episode records](docs/manual/records.mdx): the run folder, `events.jsonl`, `reward.json`, masked vs 0.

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
