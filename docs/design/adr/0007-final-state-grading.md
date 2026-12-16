---
id: adrs-adr0007
title: 'ADR0007: Grade the final table, with partial credit'
description: Architecture Decision Record (ADR) for how the graders score an episode
status: Complete
---

## Context

There are lots of valid ways to fix a ledger: menus, shortcuts, paste. We don't want to reward one path over another. We also need partial credit, or the policy gets no signal from half-done work. And we need edit-everything to not pay off. We considered grading the trajectory, using an LLM judge and plain pass/fail. Trajectory grading punishes valid alternative paths, an LLM judge isn't deterministic and costs money every episode, and pass/fail throws away the signal.

## Decision

We will grade once, at the end, from the Numbers table exported as CSV. Rows are matched by key, and amounts, dates and text are normalized. The score is (correct changes − wrong changes) / required changes, clipped to 0–1. A changed source file or a missing output scores 0 with the label `tampered`.

## Consequences

- The same result gets the same score, however the agent got there.
- Changing every row doesn't pay, because the wrong changes subtract.
- Good intermediate steps that don't change the final table earn nothing. That's the price of grading outcomes.
- Revisited 2026-12-15: the code labels the two cases differently. A changed or missing source file is `tampered`. A missing or unreadable output is `fail`, with the check `output readable` (`grading.py`, `judge`; `test_env.py`). Both score 0.
- A review found two gaps: the invoice grader didn't penalize rows the agent added, and two rows with the same key could both count. ADR0019 closes both.
- Revisited (2026-12-16): confirmed on real Numbers for both tasks (assumption A11, `results/analysis.md`), so the status is Complete. `invoice_hard` keeps this score and also labels each failed check with the misreading it matches.
