---
id: adrs-adr0005
title: "ADR0005: Drive the VM through the image's CUA service"
description: Architecture Decision Record (ADR) for how sandbox.py talks to the VM
status: Complete
---

## Context

To take screenshots and send clicks inside macOS, a program needs screen-recording and accessibility permissions, and macOS only grants those through dialogs a person clicks. The base image ships with the CUA computer-server already running in the desktop session with both permissions granted. The CUA Python SDK wraps that service, but it adds a bigger dependency and one more layer.

## Decision

We will talk to the VM directly. Lifecycle (clone, run, stop, delete) goes over Lume's local HTTP API. Everything inside the guest (screenshots, input, shell, file copy) goes over the computer-server's WebSocket.

## Consequences

- Nobody has to click permission dialogs, and two small clients (HTTP and WebSocket) are all the code we need.
- The downside is that we depend on the service's JSON commands, which don't have a published version. An image update could break us.
- We contain that risk: only `sandbox.py` talks to the VM (contract C4), and the tests use a fake sandbox backed by a folder.
- The spike measured a 1024x768 screen, so we pass coordinates straight through with no scaling.
