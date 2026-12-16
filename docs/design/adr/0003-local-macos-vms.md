---
id: adrs-adr0003
title: 'ADR0003: Local macOS VMs, one golden VM, one clone per episode'
description: Architecture Decision Record (ADR) for how episodes get a clean Mac
status: Complete
---

## Context

Every episode needs a clean Mac, and nothing can leak from one episode into the next. Containers can't run macOS. Cloud Macs exist, but EC2 Mac bills a 24-hour minimum per host. Tart was the other local option, but its licence terms and the lack of a built-in screen and input service put us off. On top of that, Apple's licence allows two macOS VMs per host, and Numbers comes from the App Store, which needs a person to sign in once.

## Decision

We will run Lume VMs on the customer's own Apple Silicon Mac. A person installs Numbers once into a golden VM. Every episode clones the golden VM and deletes the clone afterwards.

## Consequences

- Isolation is easy to reason about: every episode starts from the same image and leaves nothing behind.
- We scale by adding hosts, not VMs. Two per host is a hard ceiling.
- The App Store won't sign in inside a VM, so Numbers is installed on the customer's Mac and copied into the golden VM (ADR0017). A person still has to be there once, to click through the prompts. The base image is a 24 GB download.
- `bom install` skips anything already done, so an interrupted install picks up where it left off.
- A sweep before each episode deletes leftover episode VMs, but never the base or golden VM. An early version did delete the base. That's fixed, and a test guards it now.
- `bom prune` clears leftovers, and `bom prune --all` wipes everything after asking first.
- Open when written (closed in the Revisited note below): the golden VM hasn't been rebuilt since the macOS 26 switch, and the planned `backofficemac` account isn't built yet.
- Revisited (2026-12-16): the golden VM was rebuilt on macOS 26 (golden build 2, 2026-12-15, ADR0029), and every Episode since ran on a clone of it. The account is ADR0012's open item. Status is Complete.
