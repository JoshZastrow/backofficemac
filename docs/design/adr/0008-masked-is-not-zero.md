---
id: adrs-adr0008
title: 'ADR0008: Masked is not zero'
description: Architecture Decision Record (ADR) for how infrastructure failures are scored
status: Complete
---

## Context

Things break that have nothing to do with the agent: the host errors out, or a VM fails before the agent has even acted. If we score those as 0, we're teaching the policy that it did something wrong when it didn't. But failures the agent causes have to cost it.

## Decision

We will mask failures the agent can't cause: they aren't scored and they're left out of training. That covers host errors and anything that fails before the agent's first action. Any failure inside the VM after the agent has acted scores 0.

## Consequences

- Training data isn't polluted by infrastructure noise.
- The obvious exploit is a policy learning to cause a masked result, for example by crashing the VM.
- That's why losing the VM after the agent acted counts as `sandbox_lost`, scored 0, not masked.
- Every `reward.json` records the reason, so the mask rate is easy to watch. If it climbs, something's off.
