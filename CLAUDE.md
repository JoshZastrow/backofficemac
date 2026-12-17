# Back Office Mac

macOS computer-use RL environments behind OpenEnv. The spec is `docs/design/specs/0002-implementation-spec.md`; read it before you change code.

## Design rules

Sources: TaskMaster's runtime spec §8 (*The Art of Unix Programming* §3.1) and the global simplicity rules.

1. **An Episode is a folder.** Everything that happened is a file in `runs/<episode>/`. Episode state is a pure fold over `events.jsonl`; there are no counters on objects.
2. **Do one thing.** One job per module. Only `sandbox.py` talks to a VM.
3. **Pure core, thin shell.** `make`, `state` and `judge` are pure. `setup`, `act` and `collect` are the only effects. A reward path that needs a VM to test is a design bug.
4. **Text is the record.** TOML for config, CSV for tables, JSONL for events, JSON for rewards. Binary files are side files referenced by path.
5. **Two planes, never crossed.** The agent gets screenshots and input only. Shell and file copy belong to setup and grading. Answer keys never enter the VM.
6. **Mask only what the agent cannot cause.** Host failures are masked. Guest-state failures after the agent acted score 0.
7. **Cattle.** Never repair a VM. Fork, use, delete; the sweep cleans up leftovers.
8. **Offload, don't build.** Lume/cua, OpenEnv, FastMCP and Numbers do the heavy lifting. We own the interfaces.
9. **Small and surgical.** Core package ≤ 800 lines (tested). Stdlib first. No speculative features, no abstractions used only once. Match the existing style.

## Words

**Task** is a template (`invoice`). **Instance** is a task plus a seed. **Episode** is one run of an instance. **Run** is a set of Episodes. **Submission** is the evidence `collect` takes from the VM. **Grade** is what `judge` returns. **Masked** means not scored and excluded from training, which is never the same as 0. **Rubric** is the set of weighted criteria judge uses to turn a Submission into a Grade.

## Commands

```
uv run pytest                       # no VM needed
uv run bom make invoice 0 /tmp/i    # an instance folder
uv run bom episode invoice 0 --policy oracle|noop
uv run bom serve                    # OpenEnv server
uv run bom install                  # tools, VM service, macOS image; rerun to resume
```
