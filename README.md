# Back Office Mac

macOS computer-use RL environments: native back-office tasks (e.g. invoice reconciliation, quarterly fund updates) running in isolated macOS VMs, exposed through an [OpenEnv](https://pypi.org/project/openenv/) `reset` / `step` / `state` interface with partial-credit graders.

See [`docs/design/trd.md`](docs/design/trd.md) for the design outline.

## Prerequisites

- Apple Silicon Mac on macOS 26 or later (the VM runs macOS 26, and a VM cannot be newer than its host)
- 16 GB of memory or more

## Install

```bash
curl -fsSL https://backofficemac.mintlify.site/install | sh
```

This installs the `bom` command, then runs `bom install`, which sets up the macOS VM and Numbers. The guide is at https://backofficemac.mintlify.site/manual/index.

## Develop

```bash
uv sync
uv run pytest
```

## Layout

```
docs/                 customer manual (Mintlify) and design/ (TRD, spec)
rubrics/              template for the repo's own rubric grader
src/backofficemac/    environment, tasks, graders
tests/
```
