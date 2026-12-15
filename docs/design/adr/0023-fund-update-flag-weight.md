---
id: adrs-adr0023
title: 'ADR0023: In fund_update, a blank flag is an answer'
description: Architecture Decision Record (ADR) for how fund_update scores the Flag column
status: Complete
---

## Context

fund_update has two jobs: copy each fund's Q3 value from email, then set `Flag` to `REVIEW` when Q3 moved more than 10% from Q2. The grader gave one check per Q3 and one per Flag. But Flag starts blank, and blank is right for about 60% of funds, so an agent that copied the numbers and never thought about the threshold still got most of the flag checks free. The contract review measured it over 1,000 seeds: a mean of 0.80. Flagging everything as `REVIEW` got 0.70. For RL that's a weak signal for the reasoning, the part we care about.

## Decision

We will count a wrong Flag next to a right Q3 as a wrong change, not just a missed point. That covers a missed `REVIEW` and an extra one alike. Leaving a cell blank is a claim that the fund doesn't need review, so it gets graded as one. The formula stays ADR0007's `clip((correct - wrong) / required, 0, 1)`. Only the wrong count changes, and it's one line in `fund_update.grade`.

We also considered weighting Q3 and Flag half each, but that's what the old scoring already did, so it changes nothing. Crediting flags only where `REVIEW` is due fits invoice's "required changes" style, but it still left blank flags at 0.73.

## Consequences

- Skipping the threshold work now costs `review / n` of the reward, which is 0.40 on average.
- Spraying `REVIEW` everywhere costs even more, so neither shortcut beats doing the comparison.
- Seeds where no fund needs review (93 in 1,000) still give blank flags 1.0. That's correct, because blank is the right answer there.
- A wrong flag now costs two points, the same as a wrong Q3, which also voids its flag. A flag is only judged when its Q3 is right, so nothing is charged three times.

## Verification

- `test_fund_update_blank_flags_cost_their_share` (values right, flags blank) checks `reward = 1 - review / n`. Before → after: seed 0 1.0 → 1.0 (no review due), seed 1 0.875 → 0.75, seed 2 0.875 → 0.75.
- Over 1,000 seeds, blank flags went from a mean of 0.8007 to 0.6014, and flagging everything from 0.699 to 0.399.
- These still hold: oracle 1.0, noop 0.0, partial strictly between, over-edit below 1, reformatted 1.0. ADR0019's added and duplicate rows are still 0.0 (tampered).
- `uv run pytest`: 144 passed, VM tests deselected. Core is 659 of 800 lines.
