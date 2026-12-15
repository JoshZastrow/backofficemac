# Follow simple Unix rules in the code

We write small modules with one job each. The rules are in `CLAUDE.md`. They let a team of agents build parts at the same time, and they let us test every reward path without a VM.

**Principles**
- An Episode is a folder. Text is the record: TOML, CSV, JSONL, JSON.
- Pure core, thin shell. Only `setup`, `act` and `collect` touch the VM.
- Two planes, never crossed (ADR 0006).
- Cattle: never repair a VM. Clone it, use it, delete it.
- Offload, do not build. We own only the interfaces.
- Small: the core is at most 800 lines. A test checks this.

**Trade-off.** A line limit can stop a needed fix. A strict rule (for example ADR 0010) can cost speed.

**Mitigation.** Task templates, the repo's own rubric grader and the MCP adapter are outside the core. Tests enforce the import rules and the line limit, so the rules stay true.
