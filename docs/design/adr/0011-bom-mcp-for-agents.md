---
id: adrs-adr0011
title: 'ADR0011: Coding agents connect through bom mcp'
description: Architecture Decision Record (ADR) for letting Claude Desktop, Claude Code, Codex, opencode and Pi use the environment
status: WIP
---

## Context

People want to try the tasks with the agent they already have: Claude Desktop, Claude Code, Codex, opencode, Pi. All of them speak MCP. OpenEnv's server has an `/mcp` endpoint, but it doesn't work for them. It doesn't answer MCP's `initialize` handshake, so clients fail on connect. It runs tools without going through `step`, so there's no log and no grade. And it can't start a task, because OpenEnv reserves the name `reset`.

## Decision

We will ship `bom mcp`, a local MCP server the agent starts itself. It offers `start_task(task, seed)` plus the environment's own tools, and every call goes through the same `reset` and `step` as an OpenEnv rollout, so the log, the limits and the grade are identical.

## Consequences

- One small adapter covers every MCP-speaking agent.
- The tool that starts a task is `start_task`, not OpenEnv's `reset`. The model reads tool names, and `reset` invites it to "start over" mid-task, which masks the episode. OpenEnv also reserves `reset`, `step`, `state` and `close` as tool names, so a non-reserved name keeps these tools valid if OpenEnv's MCP route or harness bridge serves them later.
- An agent with a shell, like Claude Code, can read the answer keys in `~/BackOfficeMac/runs`. For a score that means something, start it with only these tools (`claude -p --tools ""`), or use Claude Desktop, which has no shell. The proper fix is to keep answer keys somewhere the agent's user account can't read.
- Verified so far: headless Claude Code with its built-in tools off started a task, clicked, saw the screenshot and got the grade, but against the fake sandbox.
- Still open: the real-VM test, and a Claude Desktop extension so nobody has to edit JSON.
- Revisited 2026-12-15: the real-VM test is done. Claude Code ran 9 Episodes through `bom mcp` on real VMs (0006-status.md, `results/analysis.md`). The extension is built and validated, but nobody has clicked Install or run a chat Episode in Claude Desktop. Codex, opencode and Pi have not run.
- Plan (2026-12-16), owner the environment engineer: (1) when OpenEnv's `/mcp` serves stdio clients, point the MCP config at it and delete `mcp.py` (0.5 day, waits on OpenEnv); (2) click Install in Claude Desktop and run one chat Episode, then set this record to Complete (0.5 day). Customer rollouts no longer depend on this record: they go through `bom serve` and the OpenEnv client (ADR0032).
