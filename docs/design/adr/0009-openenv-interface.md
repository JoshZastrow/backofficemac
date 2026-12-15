# OpenEnv interface with computer-use tool names

The environment is an OpenEnv `MCPEnvironment`. A harness calls `reset(task, seed)` and `step(action)` over a WebSocket. The tool names are the same as the members of Anthropic's computer-use toolset, plus our own `submit`. One server runs one VM.

**Why.** The customer's harness can use the environment with no new protocol. A Claude harness maps each tool call to one step.

**Considered options**
- Our own protocol: more work for the customer, and no gain.
- cua-bench as the runner: a second task framework next to OpenEnv.

**Trade-offs**
- We implement 9 of the toolset's 17 members.
- A model that uses other tool names needs a mapping in its harness.
- One VM for each server. 100 concurrent rollouts need about 100 servers on 50 or more hosts.

**Mitigation.** Coding agents connect through `bom mcp` (ADR 0011).
