---
id: adrs-adr0012
title: 'ADR0012: Customers see one product'
description: Architecture Decision Record (ADR) for how the product presents itself to customers
status: WIP
---

## Context

A first-time customer, say a firm's general counsel trying this out, shouldn't need to learn our supply chain to run a task. The first real test of the product is how short the install is. We also thought about publishing to PyPI and about a separate `bom doctor` health check.

## Decision

We will present one product. You install it with one command and use one command, `bom`. Anything a customer reads (the manual, the README, CLI output) doesn't name the vendors underneath. The VM account will be `backofficemac`, not the base image's `lume`.

## Consequences

- Setup is short, and the docs stay readable for non-engineers.
- We install from GitHub (`uv tool install git+…`) instead of PyPI for now, so every install gets the latest `main` and we don't have to manage version numbers while the interface is still moving.
- We dropped `bom doctor`, because `bom install` already runs the same checks and you can run it again any time.
- The trade-off is that a customer can't easily see what's underneath, which makes faults harder for them to diagnose. Engineers still get the full picture: the implementation spec's Providers table names every vendor, and the manual's troubleshooting section names the commands that fix a broken install.
- Still open: the `backofficemac` account switch in the golden build.
- Revisited (2026-12-16): `install.sh` now installs a release tag (`BOM_REF`, default `v0.2.0`), not the latest `main`, and each Episode records the code version it ran (`version` on `episode_started`).
- Plan (2026-12-16), owner the environment engineer: add the `backofficemac` account in the golden build, move auto-login and the input service to it, delete `lume`, reboot once, rebuild the golden and rerun the 8 VM tests (1 day). The customer cost meanwhile: the VM account is named `lume`, and the quickstart has the customer type its password, `lume`, once during install. Complete when the VM tests pass on the new golden.
