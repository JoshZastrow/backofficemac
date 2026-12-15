---
id: adrs-adr0028
title: 'ADR0028: The sweep takes the VM of an Episode past its deadline'
description: Architecture Decision Record (ADR) for when a leftover episode VM counts as live
status: Complete
---

## Context

The sweep (ADR0003, A1) deletes every `bom-*` VM except the base and golden images and the VMs of live Episodes. "Live" meant the Episode's folder exists and has no `ended` event. We assumed every Episode ends: by submit, a limit, `sandbox_lost`, or a mask when the client goes away (`bom mcp`'s `release`).

A real run proved that assumption wrong. In the second UAT run (`invoice-0-798ff663`, 2026-12-15), the agent stopped without submitting, and Claude Code exited. `bom mcp` never wrote `ended` and never deleted the VM. That Episode then counted as live forever, so `bom prune` kept its running VM. On a host with two slots, one stuck VM halves capacity until someone deletes it by hand.

## Decision

An Episode whose deadline has passed is not live, whether or not it ended. `live()` in `env.py` now also checks `time.time() < deadline`. An Episode still starting up has no deadline yet, so it stays live.

We didn't make `bom mcp` mask on exit instead. We don't yet know how the client stopped the server (a signal or closed pipes), and a client can always die in a way no handler sees. The deadline bounds every such case, and the rule is two lines.

## Consequences

- A dead client's VM is freed at most `deadline_s` (1200 s) after its Episode started, by the next `bom prune` or the next reset's sweep.
- The orphaned Episode still has no `ended` event and no `reward.json`. `bom report` counts it as `running none`, which is honest: nobody graded it.
- Masking on client exit: now found and fixed. `bom mcp` already released the Episode when the client closed stdin, but SIGTERM killed it before `release()` ran, and the stdin reader thread kept a cancelled server alive. On SIGTERM or SIGHUP it now masks the Episode from the event loop, then exits (`test_sigterm_still_releases_the_episode`). The deadline rule stays as the backstop for a client killed with SIGKILL.

## Verification

- `test_sweep_takes_the_vm_of_an_unended_episode_past_its_deadline` (no VM).
- Real VM: before the change, `bom prune` kept `bom-invoice-0-798ff663`. After its deadline, `bom prune` deleted it and kept `bom-base` and `bom-golden` (`results/analysis.md`).
