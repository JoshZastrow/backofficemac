---
id: adrs-adr0004
title: 'ADR0004: The base image is macOS 26'
description: Architecture Decision Record (ADR) for the macOS version inside the VM
status: Complete
---

## Context

We started on macOS 15 because it matched the development Mac. Then we hit a wall: the App Store only offers the old macOS 15 build of Numbers to Apple IDs that already own it, so a fresh Apple ID can't install it. The base images come in 15 and 26, not 27 yet. And a VM can't run a newer macOS than its host.

## Decision

We will use the macOS 26 base image, so the customer's Mac needs macOS 26 or later.

## Consequences

- A fresh Apple ID can install Numbers, which is exactly what a new customer has.
- Anyone on an older macOS has to upgrade first, and a firm's IT department may hold upgrades back for months. That's a real adoption risk.
- The manual and the hardware check on the docs site say this before anyone starts the install.
