---
id: adrs-adr0006
title: 'ADR0006: Two planes, pixels for the agent and a side channel for grading'
description: Architecture Decision Record (ADR) for keeping the agent away from setup, grading and answer keys
status: Complete
---

## Context

If the agent can reach the answer key, the grader or the setup scripts, the reward stops meaning anything. RL policies find shortcuts like that quickly.

## Decision

We will split the system into two planes. The agent gets screenshots and input only: click, type, key, scroll, wait and submit. Setup and grading use shell commands and file copy on a channel the agent can't call. The answer key stays on the host and never enters the VM.

## Consequences

- The agent can't read or change the answer key, the grader or the setup.
- It also doesn't get an accessibility tree, just pixels. That's a deliberate limit on the observation.
- macOS won't stop the agent from opening Terminal inside the VM. That's fine, because there's nothing useful to find: the key isn't in the VM, and the grade only looks at the final table and the hashes of protected files (ADR0007).
