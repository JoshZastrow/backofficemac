---
id: adrs-adr0019
title: 'ADR0019: Added and duplicate rows cost reward'
description: Architecture Decision Record (ADR) for how the graders score rows the agent adds or repeats
status: Complete
---

## Context

The contract review found two cheap ways to a perfect score. First, the invoice grader looked only at the keys it expected, so an agent could add any rows it liked for free. Second, `by_key` let the last row with a given key win, so a wrong row and a right row with the same key got full marks. The same trick worked on fund_update, and so did a filled-in row with a blank key, on both tasks. In RL a free move gets learned, and we'd be training "spray rows and hope".

## Decision

We will treat every row that doesn't map to exactly one expected key as an extra row. `by_key` now returns the index and a list of extras. A key that appears twice drops out of the index, so neither copy counts, whatever the order. Each repeat and each filled-in row without a key is an extra; fully empty rows are ignored. Each task adds its own unexpected keys.

- invoice: each extra is a wrong change, so `score = clip((correct - wrong) / required, 0, 1)`. A duplicated key also fails its own fix or keep check.
- fund_update: its rule was already "don't add or remove rows", so any extra means `tampered` (0.0), the same as adding a fund.

The invoice instruction now says "add no other rows", so the penalty is never a surprise.

## Consequences

- Adding or repeating rows never pays. A duplicate costs at least two points on invoice: the key and the extra row.
- The legitimate edits still score. The orphan fix sets Status on an existing row, and the missing-row fix adds a row whose key is expected, so neither is an extra.
- Trade-off: a row added for a good reason, like a subtotal, is penalized too. The instruction rules it out, and we'd rather lose that case than leave the hole.
- Trade-off: a stray cell in a keyless row from a Numbers export would count as extra. Empty padding is ignored; the real export run will show if that's enough.
- Each extra is named in the checks (`added row INV-x`, `duplicate INV-x`, `row without Invoice #`; on fund_update, in the tampered check's detail), so `reward.json` says why.

## Verification

`tests/test_graders.py`, each task × seeds 0–2, before → after:

- added row with a new key: invoice 1.0 → 0.67/0.80/0.75. fund_update was already 0.0 (tampered).
- added row with a blank key: invoice 1.0 → 0.67/0.80/0.75, fund_update 1.0 → 0.0.
- conflicting duplicate, listed first: invoice 1.0 → 0.33/0.60/0.50, fund_update 1.0 → 0.0. Listing it last also scores below 1.
- The checks name the row in every case (asserted).
- A unit test covers `by_key` itself.
- Unchanged: oracle 1.0, noop 0.0, partial strictly between, over-edit below 1. The reformatted oracle, now with an empty padding row, still scores 1.0.
- `uv run pytest`: 136 passed, with the VM tests deselected. Core is 797 of 800 lines.
