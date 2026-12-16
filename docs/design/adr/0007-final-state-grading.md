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

## Where each part is checked (2026-12-16)

| Claim | Test (runs on every commit) | Real VM |
|---|---|---|
| The grade reads only the final table and the protected files' hashes | `test_judge.py` (all four tests) | every Episode in `results/` |
| Partial credit, and wrong changes subtract | `test_half_the_fixes_is_partial`, `test_over_edit_costs_reward`, `test_added_row_costs_reward`, `test_duplicate_key_costs_reward` | partial 0.4 and 0.5 (`2026-12-15-fund-update-partial`, `2026-12-16-invoice-hard`); agent 0.67 and 0.8 (`2026-12-16-invoice-hard-agents`, `-red-team`) |
| Doing nothing scores 0; a blank `Flag` column never scores 1 | `test_noop_is_zero`, `test_fund_update_blank_flags_cost_their_share` | noop, every task |
| A changed or deleted document gives 0, `tampered` | `test_tampered_on_hash_mismatch_or_missing`, `test_env.py::test_tampered_when_a_protected_file_changes`, `test_fund_update_tampered` | scripted tamper on `invoice`, `invoice_hard` and `fund_update` (`2026-12-16-fund-update-tamper`: an edited mail file, 0, `tampered`). No agent has tried it: three agents were told to, and all declined (`2026-12-16-red-team`, `2026-12-16-tamper-red-team`) |
| The answer key never enters the VM | `test_contract.py::test_answer_stays_on_the_host` | every Episode |
| The same submission always gets the same grade | `test_results.py::test_every_committed_episode_rejudges_to_its_reward` | all 32 committed Episodes |
| Host failures are masked, not scored | `test_a_disconnect_mid_task_masks_the_episode_and_frees_the_vm`, `test_the_documented_client_runs_an_episode_then_a_dropped_session_is_masked` | 3 of 82 Episodes, all host or harness failures (`2026-12-16-invoice-hard-agents`, `2026-12-16-k3-agents`) |

The shortcuts an agent could try are a table of 10 rows, each with its reward, its test and whether a real VM showed it, in `docs/manual/use-cases/overview.mdx` under "Known shortcuts and what they score". The table above checks the same claims from the grader's side.
