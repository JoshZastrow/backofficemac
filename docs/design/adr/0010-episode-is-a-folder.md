---
id: adrs-adr0010
title: 'ADR0010: An episode is a folder, and its state is a fold over its log'
description: Architecture Decision Record (ADR) for how an episode is recorded
status: Complete
---

## Context

We wanted every episode fully inspectable after the fact, without trusting counters hidden inside objects. If the step count lives in memory and disagrees with the log, which one do you believe?

## Decision

We will have each episode write `runs/<episode>/`: `events.jsonl`, the screenshots, the exported table and `reward.json`. The step count, the deadline and the end reason all come from a fold over `events.jsonl`. No object keeps its own counter.

## Consequences

- The record is complete and easy to read. You can analyze an episode offline, and tests can replay the log.
- Each step re-reads the log, so the work grows with the square of the step count. At 100 steps that's nothing next to VM and model time, but it's there.
- Replaying the log can't bring back a live Mac. It's a record, not a snapshot.
- If speed ever matters, keep the fold in memory and check it against a replay in the tests.
