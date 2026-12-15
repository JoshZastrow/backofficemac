# Back Office Mac

macOS computer-use RL environments: native back-office tasks (e.g. invoice reconciliation, quarterly fund updates) running in isolated macOS VMs, exposed through an [OpenEnv](https://pypi.org/project/openenv/) `reset` / `step` / `state` interface with partial-credit graders.

See [`docs/design/trd.md`](docs/design/trd.md) for the design outline.

## Prerequisites

- Apple Silicon Mac (macOS 13+)
- [uv](https://docs.astral.sh/uv/)
- [Cua Lume](https://cua.ai) for macOS VMs: `curl -fsSL https://cua.ai/lume/install.sh | bash`

## Setup

```bash
uv sync
uv run pytest
```

## Layout

```
docs/                 design docs (TRD, write-up)
src/backofficemac/    environment, tasks, graders
tests/
```
