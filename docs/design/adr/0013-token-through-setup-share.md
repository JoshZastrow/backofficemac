---
id: adrs-adr0013
title: 'ADR0013: Each VM gets its own token, handed over through a shared folder'
description: Architecture Decision Record (ADR) for how sandbox.py and cua-spacesd agree on a token
status: Complete
---

## Context

`cua-spacesd` (ADR0005) won't answer anything from outside the VM without a bearer token. That surprised us at first, since everything runs on one Mac. The reason is that a VM is its own machine on a small private network (Lume hands out `192.168.64.x` addresses), so to `cua-spacesd` our host is just another computer knocking on port 3211. Without a token, anything on that network could drive the desktop.

When the daemon starts, it looks for a token in this order: an environment variable, a file named `env-token` in the Lume setup share (`/Volumes/My Shared Files/setup/`), `/etc/cua/env-token`, and finally one it kept from an earlier boot. With none of those it boots in "bootstrap" mode, where the first caller can install a token with `SystemService/Init`.

We tried three ways in on a throwaway VM:

1. **Call `Init` ourselves after boot.** Whoever calls first owns the VM, so it's a race on the network. Worse, a kept token survives in the image: deleting it before a reboot didn't put the daemon back in bootstrap mode.
2. **Bake one token into the golden VM.** Every clone would share it, so one leak opens every VM, now and later.
3. **Write a fresh token into a shared folder at boot.** The setup share ranks above the kept token, and we confirmed it overrides one.

## Decision

We will make a new random token (`secrets.token_urlsafe(32)`) for every VM. `provision` writes it to `setup/env-token` in a private temp folder (folder `0700`, file `0600`), boots the clone with that folder shared read-only, connects with the token, and deletes the folder in a `finally` once the clone is up or has failed. On the host the token only lives in memory, inside the `MacSandbox` connection.

## Consequences

- No race, and no shared secret: a token opens one VM, and that VM is deleted at the end of the episode (ADR0003).
- It's all in `sandbox.py`. Nothing else knows tokens exist.
- The mock tests check that two VMs get different tokens and that the folder is gone afterwards. The VM tests check that a clone answers with its own token.
- The daemon keeps its copy in `~/.cua/spacesd/token` inside the guest, where the desktop user can read it. So an agent could find it through Terminal. That buys it nothing it doesn't already have: from inside the VM it can already reach a shell, and the answer key is never there (ADR0006). We're noting it rather than fixing it.
- We rely on the start script's lookup order, which is cua's, not ours. If an image update changes it, the VM tests fail at the first connect, which is where we'd want to find out.
