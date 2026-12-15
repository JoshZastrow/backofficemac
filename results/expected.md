# Expected results (pre-registered)

Written on 2026-12-15 at commit df3cf87, before any episode ran on a real VM. Nothing below may be
changed after a real run; a result that differs is reported as a deviation, not fixed here.
`bom report` computes every number these lines are checked against (`run.json`).

## Policies

- **oracle** (`bom episode TASK SEED --policy oracle`): reward 1.0, label `success`, every check
  passing, end reason `submitted`, not masked.
- **noop** (`--policy noop`): reward 0.0, label `fail`, end reason `submitted`, not masked. The
  named checks fail: for `invoice`, every `fix <kind> <invoice #>` check; for `fund_update`, every
  `Q3 <fund>` check.
- **tamper** (an invoice PDF changed before submit): reward 0.0, label `tampered`, with a failed
  `unchanged Documents/Invoices/<file>.pdf` check, not masked.
- **agent** (a model through `bom mcp`): no expectation on the reward. Exactly one `ended` event,
  every `tool_call` name in the tool list, `instance/` unchanged, and as many MCP calls in the
  client's transcript as `tool_call` events.

## Run rules

- Any oracle episode below 1.0 is flakiness in the environment, not in a policy, and goes in the
  analysis with its failed checks.
- Masked episodes are not scored. Target: `masked_share` under 1% after one retry on a fresh clone.
  Three masks in a row with the same reason stop the run.
