# Coding agents connect through `bom mcp`

`bom mcp` is a local MCP server. Claude Desktop, Claude Code, Codex, opencode or Pi starts it. It has `start_task(task, seed)` and the environment's own tools. Each call goes through the same `reset` and `step` as OpenEnv, so the log, the limits and the grade are the same.

**Why not OpenEnv's own `/mcp` endpoint.** It does not answer the MCP `initialize` message. It runs tools without `step`, so there is no log and no grade. It cannot start a task, because OpenEnv reserves the name `reset`.

**Trade-off.** An agent with a shell (for example Claude Code) can read the answer keys in `~/BackOfficeMac/runs`.

**Mitigation.** For a score, start the agent with only these tools: `claude -p --tools ""`, or use Claude Desktop, which has no shell. A future fix: keep the answer keys where the agent's user account cannot read them.

**Verified.** Headless Claude Code with its built-in tools off started a task, clicked, saw the screenshot and got the grade. This test used the fake sandbox. A real VM test is still open.
