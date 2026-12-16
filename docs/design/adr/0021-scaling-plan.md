---
id: adrs-adr0021
title: 'ADR0021: Scale by hosts, two slots each, behind a small router'
description: Architecture Decision Record (ADR) for how the environment reaches 100+ concurrent rollouts
status: Complete
---

## Context

The brief asks for a credible plan for 100+ concurrent rollouts. The limit we design around is Apple's. The macOS licence allows two macOS VMs per Mac, and Apple's Virtualization framework enforces it. Lume returns 409 when you try to start a third. So the plan is mostly arithmetic about hosts, plus a few traps we found on the way.

We looked at three shapes. Several servers per VM makes no sense with one desktop. One server per host with two sessions is possible, but it's a change to `env.py`. One server per VM slot is what we already run (`SUPPORTS_CONCURRENT_SESSIONS = False`, ADR0009). Full details are in `docs/design/specs/0005-scaling.md`.

## Decision

We will scale by adding Apple Silicon hosts.

- Each host runs two slots, and each slot is one OpenEnv server with one VM at a time.
- A small router hands each harness session an idle slot's address.
- The golden image is built once with a person present, checked with `pytest -m vm`, then pushed to a private registry with `lume push`. Hosts get it with `lume pull`.
- Every episode clones it and deletes the clone.
- We'll pre-clone, but we won't pre-boot. A booting VM takes one of the two slots, so a warm pool would halve concurrency to save boot time.
- A host that dies mid-episode gives no reward. The router treats that as masked and retries the same task and seed elsewhere, at most twice.

## Consequences

- 100 concurrent rollouts need 50 hosts, plus spares. There's no software way around that.
- Throughput per slot is 3600 / (boot + episode + teardown). WP-3d measured about 57 + 78 + 12 s on invoice (0007-spike.md), and two slots on one host gave 1.35× one slot.
- EC2 Mac works but bills a 24-hour minimum per host. That minimum comes from Apple's leasing terms, and those terms cover only CI.
- The bigger open risk is legal. The licence allows macOS VMs for development, testing or personal use, and RL training isn't named (assumptions A6).
- Two gaps surfaced:
  - Every clone of one golden image reads the same Mail inbox. Closed by ADR0025: the emails are files, so there's no inbox.
  - `bom serve` binds localhost with no authentication.
- Image builds need a person each time, and screen access expires fleet-wide 30 days after a build: see ADR0026, "Apps are seeded once, by hand, into the golden image".

## Verification

- **Verified:**
  - The two-VM limit, from the licence text and Lume's docs. We haven't started a third VM ourselves.
  - EC2 Mac's 24-hour minimum and one instance per host, from AWS docs.
- **Measured (WP-3d, 0007-spike.md):** boot, setup, agent, collect and teardown times, two VMs at once, mask rate. Clone disk use was measured on 2026-12-16: about 1.5 GB per running clone, and two VMs together used 7.3 GB of host memory (0005-scaling.md).
- **Not built:** the router, registry distribution, retries, image tags in `reward.json`.

Status moves to Complete when WP-3d numbers replace the estimates in `0005-scaling.md`. Done 2026-12-15: its formula table uses the measured `t_boot`, `t_ep`, `t_down` and `m`. The "Not built" items stay open.
