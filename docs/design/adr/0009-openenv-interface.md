---
id: adrs-adr0009
title: 'ADR0009: OpenEnv interface with computer-use tool names'
description: Architecture Decision Record (ADR) for the interface a customer's harness uses
status: Complete
---

## Context

The customer's RL stack has to plug in without learning a new protocol. OpenEnv already defines `reset` and `step` over a WebSocket and plugs into training frameworks. We also looked at cua-bench as the runner, but that would be a second task framework sitting next to OpenEnv. Writing our own protocol would just be more work for the customer, with nothing gained.

## Decision

We will make the environment an OpenEnv `MCPEnvironment`. The tool names match the members of Anthropic's computer-use toolset, plus our own `submit`. One server runs one VM.

## Consequences

- A Claude harness maps each tool call straight to one step, with no translation.
- We implement 9 of the toolset's 17 members, and a model with different tool names needs a small mapping in its harness.
- One VM per server keeps each session simple. It also means 100 concurrent rollouts need about 100 servers across 50 or more hosts.
- Coding agents that only speak MCP connect a different way, through `bom mcp` (ADR0011).

## Revisited (2026-12-16)

The second consequence was too easy on us. "A small mapping in its harness" had no owner, the reference
harness was dropped without a record, and no model ever drove the environment through OpenEnv with
its own action format, so nobody saw the gap. ADR0032 closes it: 16 of the 17 members now pass
through as they are, unsupported calls are counted in `run.json`, and other formats get a tested
recipe in the manual.

