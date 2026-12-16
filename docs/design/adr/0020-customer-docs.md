---
id: adrs-adr0020
title: 'ADR0020: Two manual pages for connecting an agent and reading its records'
description: Architecture Decision Record (ADR) for the customer docs on integration and episode records
status: Complete
---

## Context

Two kinds of people read the manual. An engineer at the lab wires the environment into their RL stack: they need the OpenEnv calls, the tool names, and exactly what lands on disk, so they can parse it and filter masked episodes out of training. Someone like a general counsel just wants to try a task in Claude Desktop or Claude Code. Until now the manual had only the install guide, with a short client snippet that would time out, because `reset` boots a VM and the client gives up after 60 seconds by default.

## Decision

We will add two pages. "Connect your agent" covers `bom serve` with a Python client, and `bom mcp` for Claude Code, Codex, opencode and Claude Desktop. "Episode records" covers the run folder, every `events.jsonl` kind, `reward.json` and why masked isn't 0. Every field and command comes from the code, not the spec, and no vendor is named.

## Consequences

- A harness author can parse the records without reading our source.
- The connect page says plainly that an agent with a shell can read the answer key, and how to take the shell away.
- The docs now mirror the code, so a change to the event kinds, `reward.json` or the CLI must update these pages too.
- opencode's current config puts servers under `mcp.servers`, while the spec's WP-7 check uses the older form. The page gives both. Neither form was run: opencode isn't installed (0006-status.md), so both come from its docs only.

## Verification

- Ran the Python snippet word for word against `bom serve`'s app, with the real `invoice` task on the fake folder sandbox: it got the instruction, a PNG and a graded `done`. The `events.jsonl` and `reward.json` examples come from that run and from grading seed 0's answer key.
- `bom mcp` started over stdio and listed `start_task` plus the ten tools.
- Checked the `claude` and `codex` flags with their `--help`, and the Codex and opencode config keys in their current docs.
- `mint validate` and `mint broken-links` pass. No vendor names appear in the new pages or the README.
- Not run: the headless Claude Code command and the snippet against a real VM. That is WP-7 check 1.
- Revisited (2026-12-16): both have run on real VMs. Headless Claude Code ran 9 Episodes (`results/2026-12-15-agent-sweep/`), and the manual's client code drove one model rollout through `bom serve` (`results/2026-12-16-openenv-client/`, ADR0032).
