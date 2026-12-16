---
id: adrs-adr0033
title: "ADR0033: The harder variant gets harder material, not a longer task"
description: Architecture Decision Record (ADR) for invoice_hard, its document generator and its verifier
status: WIP
---

## Context

A frontier agent scored 1.0 on every `invoice` and `fund_update` run. A task that every sample passes
gives a policy no learning signal: with GRPO-style training the advantage of every sample is 0. The
invoices printed each ledger value as the ledger records it, so the work was finding and copying.

Real reconciliation is hard for another reason: the documents state facts, and the ledger records a
value derived from them. We looked at how others make this gap:

- **FinQA and TAT-QA** (CC BY 4.0): each answer is a small program over a report's numbers, with a scale
  ("in thousands"). Scale and derivation errors are the classic failure.
- **Augraphy and SynthDoG** (MIT): seeded scan degradation of a rendered document, so the answer stays
  exact while the reading gets hard.
- **OSWorld `compare_table_records`** (Apache-2.0): rows matched on a key, spurious rows subtracted,
  only cells that must change in the denominator, so doing nothing scores 0.
- **TaxCalcBench** in Prime Intellect's verifiers: a tolerant tier (within $5) beside an exact tier, and
  zero-weight diagnostic rewards that are logged but not trained on.

| Option | Good | Bad |
|---|---|---|
| A. More documents and more errors | Simple | Longer, not harder; more steps and cost for the same skill |
| B. Real documents (CORD, Kleister, DocILE) | Real noise | Licences unclear or gated; no answer key for our ledger; no seeds |
| C. Generated documents whose ledger value is derived, with scans | Exact answer key, seeded, any difficulty mix | We own a generator; synthetic look |
| D. An LLM judge of the agent's reasoning | Rich feedback | Not a pure function; can be argued with |

## Decision

We will take option C as a third task, `invoice_hard`, and leave `invoice` as it is: committed episodes
re-judge by the digest of their instance, so the old task can't change.

- **The same ledger, about the same number of documents (6–9 invoices, 1–3 credit notes).** Each ledger
  cell is a program over the document's facts: sum of lines plus tax rounded to cents, times the printed
  exchange rate, minus every credit note against the invoice; the invoice date is the due date minus the
  terms. Per document, the seed picks whether the total is printed, whether only the due date is given,
  the currency, two pages or one, and a scan (rotated, blurred, grainy, no text layer).
- **Injected errors are plausible misreadings:** the pre-tax amount, the unconverted total, a credit note
  not applied, the due date, a missing row, an orphan row. Correct rows include traps: converted amounts
  and a credit note already applied.
- **The verifier stays a pure function of the exported table.** One check per injected error, wrong
  changes subtract (as in `invoice`, after OSWorld), Amount matches within $0.01 (one tolerant tier,
  since rounding order can differ by a cent).
- **Each failed check names the misreading it matches** (`pretax`, `not converted`, `credit not applied`,
  `credit applied twice`, `due date`, `unchanged`, `row missing`). This is TaxCalcBench's zero-weight
  diagnostic: it never changes the reward, and `bom report` counts it as `failed_why`.

## Consequences

- A run's failures say what the agent misread, so a training team can see which skill is missing.
- Tests pin the difficulty: under 20% of invoices print the ledger amount as recorded, over 35% are
  scans, and each error kind needs the derivation it names (`tests/test_invoice_hard.py`).
- The scans and fonts come from Pillow, so the instance digest depends on Pillow's version (pinned
  below 14). A Pillow upgrade can change the digests of committed `invoice_hard` episodes.
- The documents still look generated. Real scans (Kleister-Charity, DocILE) would test transfer, but only
  for evaluation until their licences are clear.
- **Proven, but by the step limit:** a frontier agent scored 0.095 mean over 7 runs (k = 3 on seeds 0–2,
  `results/2026-12-16-invoice-hard-agents/`), and every run ran out of its 100 steps before it wrote most
  rows. No failed check named a misreading.
- **Revisit when:** agents saturate `invoice_hard` too (then add the "in thousands" scale and line items
  that must be filtered), or a customer supplies its own documents.

## Revisited (2026-12-16): the step limit counts useful actions only

At 100 steps the reward measured speed through the user interface, not reading, so it was almost always 0:
a weak learning signal. About a third of the steps were `wait`.

These tasks grade usefulness: is the ledger right at the end? How fast an agent works the interface is a
separate problem, the harness's, and these tasks do not grade it. So the step limit should count only the
actions that can change the result.

We considered three fixes: stop counting `wait` as a step, give `invoice_hard` its own limit, or both. We do both:
- **`wait` is not a step**, for every task. The fold that counts steps skips it (`episode.py`), and
  `step_count` in OpenEnv's state does too. A wait is still cut to 10 s, and the 1200 s deadline still applies,
  so an agent that waits forever still ends, at `deadline`.
- **A step limit per task:** `[episode.max_steps_for]` in `environment.toml`, with `invoice_hard = 200`,
  because its documents need more reading actions. `invoice` and `fund_update` keep 100. 200 steps at the
  measured 3.5 s each fit the deadline.

`max_steps` on `episode_started` records each episode's limit. Episodes before this change counted `wait`; their
records keep their own `max_steps`, so a report can tell them apart by code version.

Tested without a VM: `test_a_wait_does_not_count_toward_the_step_limit`,
`test_a_task_listed_in_max_steps_for_gets_its_own_step_limit`,
`test_the_packaged_config_gives_invoice_hard_200_steps_and_the_others_100`. Not yet run with agents; until it is,
it is not known whether the reward then measures reading. The trade-off: a slow agent and a fast one now score
the same if both finish before the deadline, so speed shows only in `agent_s` and cost, not in the reward.
